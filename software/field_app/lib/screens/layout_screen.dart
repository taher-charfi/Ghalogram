import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../api.dart';
import '../app_state.dart';
import '../theme.dart';
import '../widgets/satellite_map.dart';
import '../widgets/ui.dart';

/// "Vérifier le verger": with the grower, on site, before the measurement (docs/demande-et-verger §6).
///
///   1 Contour   the grower shows the limits; the operator corrects the corners on the satellite map
///               (tap a corner to select it, tap the map to move it) or records a corner at the phone's position
///   2 Rangs     row direction and spacings proposed by the server, adjusted until the dots sit on the trunks
///   3 Arbres    tap the empty spots (dead or missing trees), confirm the count, save
///
/// The grid itself is computed by the server (app/geo/grid.py) so the app, the web pages and the report use
/// the same numbering. Saving returns the new plan; the preparation screen redraws the route from it.
class LayoutScreen extends StatefulWidget {
  const LayoutScreen({super.key, required this.plan});
  final Orchard plan;
  @override
  State<LayoutScreen> createState() => _LayoutScreenState();
}

enum _Step { outline, rows, trees }

class _LayoutScreenState extends State<LayoutScreen> {
  // read without listening: the GPS updates AppScope every second and must not rebuild (or re-init) this screen
  AppState get _app => AppScope.read(context);
  final _map = MapController();
  _Step _step = _Step.outline;

  // 1 outline
  final List<LatLng> _pts = [];
  int? _selected;

  // 2 rows (same fields as backend RowsIn)
  double _bearing = 90, _rowSp = 6, _treeSp = 4, _along = 0, _across = 0;
  bool _hinted = false;
  String? _hintSource;

  // 3 trees
  final Set<String> _removed = {};
  final _confirmed = TextEditingController();

  GridPreview? _grid;
  Timer? _debounce;
  bool _busy = false;
  String? _error;

  Orchard get o => widget.plan;
  int? get _declaredTrees => (o.declared['trees'] as num?)?.toInt();

  @override
  void initState() {
    super.initState();
    final lay = o.layout;
    for (final p in (lay?['outline'] as List?) ?? o.polygon ?? const []) {
      _pts.add(LatLng((p['lat'] as num).toDouble(), (p['lon'] as num).toDouble()));
    }
    final rows = lay?['rows'] as Map?;
    if (rows != null) {
      _bearing = (rows['bearing_deg'] as num).toDouble();
      _rowSp = (rows['row_spacing_m'] as num).toDouble();
      _treeSp = (rows['tree_spacing_m'] as num).toDouble();
      _along = (rows['offset_along_m'] as num?)?.toDouble() ?? 0;
      _across = (rows['offset_across_m'] as num?)?.toDouble() ?? 0;
      _hinted = true;
      _hintSource = 'saved';
    }
    _removed.addAll(((lay?['removed'] as List?) ?? const []).cast<String>());
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _confirmed.dispose();
    super.dispose();
  }

  // ---------------------------------------------------------------- geometry (live feedback; the server re-checks)
  List<Offset> get _xy {
    final lat0 = _pts.map((p) => p.latitude).reduce((a, b) => a + b) / _pts.length;
    final k = 111320.0, kx = k * math.cos(lat0 * math.pi / 180);
    return [for (final p in _pts) Offset(p.longitude * kx, p.latitude * k)];
  }

  double get _areaHa {
    if (_pts.length < 3) return 0;
    final q = _xy;
    var s = 0.0;
    for (var i = 0; i < q.length; i++) {
      final a = q[i], b = q[(i + 1) % q.length];
      s += a.dx * b.dy - b.dx * a.dy;
    }
    return s.abs() / 2 / 10000;
  }

  bool get _crossing {
    if (_pts.length < 4) return false;
    final q = _xy, n = q.length;
    double cr(Offset o, Offset a, Offset b) => (a.dx - o.dx) * (b.dy - o.dy) - (a.dy - o.dy) * (b.dx - o.dx);
    for (var i = 0; i < n; i++) {
      for (var j = i + 1; j < n; j++) {
        if (j == i + 1 || (i == 0 && j == n - 1)) continue;
        final p1 = q[i], p2 = q[(i + 1) % n], p3 = q[j], p4 = q[(j + 1) % n];
        if (cr(p3, p4, p1) * cr(p3, p4, p2) < 0 && cr(p1, p2, p3) * cr(p1, p2, p4) < 0) return true;
      }
    }
    return false;
  }

  /// A new corner goes where it lengthens the outline the least (so a forgotten corner can be added later).
  void _addCorner(LatLng p) {
    if (_pts.length < 3) {
      _pts.add(p);
      return;
    }
    final d = Distance(roundResult: false);
    var best = 0, cost = double.infinity;
    for (var i = 0; i < _pts.length; i++) {
      final a = _pts[i], b = _pts[(i + 1) % _pts.length];
      final c = d.as(LengthUnit.Meter, a, p) + d.as(LengthUnit.Meter, p, b) - d.as(LengthUnit.Meter, a, b);
      if (c < cost) {
        cost = c;
        best = i + 1;
      }
    }
    _pts.insert(best, p);
  }

  void _tapMap(LatLng p) {
    HapticFeedback.selectionClick();
    setState(() {
      _error = null;
      if (_step == _Step.outline) {
        if (_selected != null) {
          _pts[_selected!] = p;
          _selected = null;
        } else {
          _addCorner(p);
        }
        _grid = null;
      } else if (_step == _Step.trees && _grid != null) {
        // nearest grid point within 60 % of the smaller spacing
        final d = Distance(roundResult: false);
        String? hit;
        var best = math.min(_rowSp, _treeSp) * .6;
        for (final t in _grid!.trees) {
          final m = d.as(LengthUnit.Meter, p, LatLng((t['lat'] as num).toDouble(), (t['lon'] as num).toDouble()));
          if (m < best) {
            best = m;
            hit = t['id'] as String;
          }
        }
        if (hit != null) _removed.contains(hit) ? _removed.remove(hit) : _removed.add(hit);
      }
    });
  }

  void _cornerHere() {
    final f = _app.gps.fix();
    if (f == null) {
      setState(() => _error = 'Pas de position GPS : attendez quelques secondes à découvert.');
      return;
    }
    setState(() {
      _addCorner(LatLng(f['lat'], f['lon']));
      _grid = null;
      _error = (f['acc_m'] as num) > 6 ? 'Position imprécise (± ${(f['acc_m'] as num).round()} m) : vérifiez le coin sur l\'image.' : null;
    });
  }

  // ---------------------------------------------------------------- server
  List<Map<String, double>> get _outlineJson => [for (final p in _pts) {'lat': p.latitude, 'lon': p.longitude}];

  Map<String, dynamic> _body({bool withRemoved = false}) => {
        'outline': _outlineJson,
        'rows': {'bearing_deg': _bearing % 180, 'row_spacing_m': _rowSp, 'tree_spacing_m': _treeSp,
            'offset_along_m': _along, 'offset_across_m': _across},
        if (withRemoved) 'removed': _removed.toList(),
      };

  Future<void> _toRows() async {
    if (_pts.length < 3) return setState(() => _error = 'Il faut au moins 3 coins.');
    if (_crossing) return setState(() => _error = 'Deux côtés se croisent : déplacez un coin.');
    setState(() {
      _busy = true;
      _error = null;
      _selected = null;
    });
    try {
      if (!_hinted) {
        final h = await _app.api.rowHint(o.code, _outlineJson);
        _bearing = (h['bearing_deg'] as num).toDouble();
        _rowSp = (h['row_spacing_m'] as num).toDouble();
        _treeSp = (h['tree_spacing_m'] as num).toDouble();
        _along = (h['offset_along_m'] as num?)?.toDouble() ?? 0;
        _across = (h['offset_across_m'] as num?)?.toDouble() ?? 0;
        _hintSource = h['source'] as String?;
        _hinted = true;
      }
      _step = _Step.rows;
      await _preview();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _changed() {
    setState(() {});
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 350), _preview);
  }

  Future<void> _preview() async {
    try {
      final g = await _app.api.previewLayout(o.code, _body());
      if (!mounted) return;
      setState(() {
        _grid = g;
        _error = null;
        _removed.retainAll(g.trees.map((t) => t['id']));
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _save() async {
    final confirmed = int.tryParse(_confirmed.text.trim());
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final plan = await _app.api.saveLayout(o.code, {
        ..._body(withRemoved: true),
        if (confirmed != null && confirmed > 0) 'confirmed_trees': confirmed,
      });
      if (mounted) Navigator.pop(context, plan);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Empty places suggested by the server from the image (crowns), not yet marked; ids of the current grid only.
  List<String> get _suggested {
    final g = _grid;
    if (g == null) return const [];
    final ids = {for (final t in g.trees) t['id']};
    return [for (final id in g.suggestedRemoved) if (ids.contains(id) && !_removed.contains(id)) id];
  }

  /// The operator confirms before the suggestion is applied: the image can be wrong (young tree, shadow).
  Future<void> _markSuggested() async {
    final ids = _suggested;
    if (ids.isEmpty) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: Text('Marquer ${ids.length} place${ids.length > 1 ? 's' : ''} vide${ids.length > 1 ? 's' : ''} ?'),
        content: const Text('Les points orange sont des places où l\'image ne montre pas d\'arbre. Vérifiez avec '
            'l\'agriculteur : vous pourrez toucher un point pour annuler.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
          FilledButton(style: FilledButton.styleFrom(minimumSize: const Size(120, 46)),
              onPressed: () => Navigator.pop(context, true), child: const Text('Les marquer vides')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    HapticFeedback.selectionClick();
    setState(() => _removed.addAll(ids));
  }

  // ---------------------------------------------------------------- UI
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final center = _pts.isNotEmpty ? _pts.first : LatLng(o.lat ?? 36.66, o.lon ?? 10.59);
    final trees = _grid?.trees ?? const [];
    final kept = trees.length - _removed.length;
    final suggested = _step == _Step.trees ? _suggested.toSet() : const <String>{};

    return Scaffold(
      body: Column(children: [
        GreenHero(
          radius: 28,
          padding: EdgeInsets.fromLTRB(8, MediaQuery.of(context).padding.top + 2, 16, 14),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              IconButton(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.close_rounded, color: Colors.white)),
              Expanded(child: Text('Vérifier le verger', style: headline(context, 20, color: Colors.white))),
              Chip2(o.code, tone: Tone.glass),
            ]),
            const SizedBox(height: 8),
            Row(children: [
              for (final (s, label) in [(_Step.outline, '1 · Contour'), (_Step.rows, '2 · Rangs'), (_Step.trees, '3 · Arbres')]) ...[
                Expanded(child: _StepPill(label, active: _step == s, done: _step.index > s.index)),
                if (s != _Step.trees) const SizedBox(width: 6),
              ],
            ]),
          ]),
        ),
        Expanded(
          child: Stack(children: [
            FlutterMap(
              mapController: _map,
              options: MapOptions(
                initialCenter: center,
                initialZoom: 18,
                maxZoom: 20.5,
                onTap: (_, p) => _tapMap(p),
                onMapReady: () {
                  if (_pts.length >= 2) {
                    _map.fitCamera(CameraFit.coordinates(coordinates: _pts, padding: const EdgeInsets.all(40), maxZoom: 19.5));
                  }
                },
              ),
              children: [
                imageryLayer(),
                if (_pts.length >= 3)
                  PolygonLayer(polygons: [
                    Polygon(points: _pts, color: c.lime.withValues(alpha: _step == _Step.outline ? .22 : .08),
                        borderColor: _crossing ? c.bad : c.orange, borderStrokeWidth: 3),
                  ])
                else if (_pts.length == 2)
                  PolylineLayer(polylines: [Polyline(points: _pts, color: c.orange, strokeWidth: 3)]),
                if (_step != _Step.outline && trees.isNotEmpty)
                  CircleLayer(circles: [
                    for (final t in trees)
                      CircleMarker(
                        point: LatLng((t['lat'] as num).toDouble(), (t['lon'] as num).toDouble()),
                        radius: math.min(_rowSp, _treeSp) * .28, useRadiusInMeter: true,
                        color: _removed.contains(t['id'])
                            ? c.bad.withValues(alpha: .9)
                            : suggested.contains(t['id'])
                                ? c.orange.withValues(alpha: .55)
                                : Colors.white.withValues(alpha: .85),
                        borderColor: _removed.contains(t['id'])
                            ? Colors.white
                            : suggested.contains(t['id'])
                                ? c.orangeDeep
                                : c.forest,
                        borderStrokeWidth: suggested.contains(t['id']) ? 2.5 : 1.5,
                      ),
                  ]),
                if (_step == _Step.outline)
                  MarkerLayer(markers: [
                    for (var i = 0; i < _pts.length; i++)
                      Marker(
                        point: _pts[i], width: 36, height: 36,
                        child: GestureDetector(
                          onTap: () => setState(() => _selected = _selected == i ? null : i),
                          child: _Corner(i + 1, selected: _selected == i),
                        ),
                      ),
                  ]),
                imageryCredits(),
              ],
            ),
            Positioned(left: 12, right: 12, top: 12, child: _hintCard(context)),
          ]),
        ),
        _panel(context, kept),
      ]),
    );
  }

  Widget _hintCard(BuildContext context) {
    final text = switch (_step) {
      _Step.outline => _selected != null
          ? 'Coin ${_selected! + 1} sélectionné : touchez la carte à sa vraie place.'
          : _pts.length < 3
              ? 'Marchez avec l\'agriculteur jusqu\'à chaque coin, ou touchez les coins sur l\'image.'
              : 'Touchez un coin pour le déplacer. Toucher ailleurs ajoute un coin.',
      _Step.rows => 'Réglez jusqu\'à ce que les points blancs tombent sur les troncs.',
      _Step.trees => 'Touchez un point où il n\'y a pas d\'arbre (mort, arraché, puits). Touchez encore pour annuler.',
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(color: Colors.black.withValues(alpha: .62), borderRadius: BorderRadius.circular(16)),
      child: Text(text, style: body(context, size: 13, color: Colors.white)),
    );
  }

  Widget _panel(BuildContext context, int kept) {
    final c = context.c;
    return Container(
      constraints: BoxConstraints(maxHeight: MediaQuery.of(context).size.height * .46),
      decoration: BoxDecoration(color: c.surface, borderRadius: const BorderRadius.vertical(top: Radius.circular(26)),
          boxShadow: [BoxShadow(color: c.shadow, blurRadius: 20, offset: const Offset(0, -4))]),
      child: SafeArea(
        top: false,
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(18, 14, 18, 12),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
            ...(switch (_step) {
              _Step.outline => _outlineControls(context),
              _Step.rows => _rowControls(context),
              _Step.trees => _treeControls(context, kept),
            }),
            if (_error != null) ...[const SizedBox(height: 10), Notice(_error!, tone: Tone.bad)],
            const SizedBox(height: 12),
            Row(children: [
              if (_step != _Step.outline) ...[
                IconButton.filledTonal(
                  onPressed: _busy ? null : () => setState(() => _step = _Step.values[_step.index - 1]),
                  icon: const Icon(Icons.arrow_back_rounded)),
                const SizedBox(width: 10),
              ],
              Expanded(
                child: switch (_step) {
                  _Step.outline => PillAction('Contour validé', busy: _busy, onPressed: _pts.length >= 3 && !_crossing ? _toRows : null),
                  _Step.rows => PillAction('Grille validée', onPressed: _grid != null && _grid!.gridCount > 0
                      ? () => setState(() {
                            _step = _Step.trees;
                            if (_confirmed.text.isEmpty) _confirmed.text = '${_grid!.gridCount - _removed.length}';
                          })
                      : null),
                  _Step.trees => PillAction('Enregistrer le plan', icon: Icons.check_rounded, orange: true, busy: _busy, onPressed: _save),
                },
              ),
            ]),
          ]),
        ),
      ),
    );
  }

  List<Widget> _outlineControls(BuildContext context) => [
        Row(children: [
          Expanded(child: _Figure('Surface', _pts.length >= 3 ? '${dec(_areaHa, 2)} ha' : '—')),
          Expanded(child: _Figure('Coins', '${_pts.length}')),
          Expanded(child: _Figure('Déclaré', o.areaHa == null ? '—' : '${dec(o.areaHa!, 2)} ha')),
        ]),
        if (_crossing) ...[const SizedBox(height: 8), const Notice('Deux côtés se croisent : déplacez un coin.', tone: Tone.bad)],
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          FilledButton.tonalIcon(onPressed: _cornerHere, icon: const Icon(Icons.my_location_rounded), label: const Text('Coin à ma position')),
          if (_selected != null)
            OutlinedButton.icon(
                onPressed: () => setState(() {
                      _pts.removeAt(_selected!);
                      _selected = null;
                      _grid = null;
                    }),
                icon: const Icon(Icons.delete_outline_rounded),
                label: Text('Supprimer le coin ${_selected! + 1}'))
          else if (_pts.isNotEmpty)
            OutlinedButton.icon(
                onPressed: () => setState(() {
                      _pts.removeLast();
                      _grid = null;
                    }),
                icon: const Icon(Icons.undo_rounded),
                label: const Text('Retirer le dernier coin')),
        ]),
        if (o.layoutStatus == 'declared') ...[
          const SizedBox(height: 10),
          const Notice('Contour tracé par le client sur internet : faites-le confirmer sur place.', tone: Tone.warn, icon: Icons.person_pin_circle_rounded),
        ],
      ];

  List<Widget> _rowControls(BuildContext context) {
    final g = _grid;
    final declared = _declaredTrees;
    return [
      Row(children: [
        Expanded(child: _Figure('Grille', g == null ? '…' : '${g.gridCount}')),
        Expanded(child: _Figure('Rangs', g == null ? '…' : '${g.rows}')),
        Expanded(child: _Figure('Déclarés', declared == null ? '—' : '$declared')),
        Expanded(child: _Figure('Surface', g == null ? '…' : '${dec(g.areaHa, 2)} ha')),
      ]),
      if (_hintSource == 'imagery') ...[
        const SizedBox(height: 8),
        const Notice('Sens et écarts lus sur l\'image satellite : vérifiez-les dans le verger.', tone: Tone.ok, icon: Icons.satellite_alt_rounded),
      ] else if (_hintSource == 'outline') ...[
        const SizedBox(height: 8),
        const Notice('Image peu lisible : sens pris sur le grand côté, écarts habituels 6 × 4 m. Mesurez-les au pas.', icon: Icons.straighten_rounded),
      ],
      for (final w in g?.warnings ?? const <String>[]) ...[const SizedBox(height: 8), Notice(w)],
      const SizedBox(height: 6),
      _SliderRow('Sens des rangs', '${_bearing.round()}°', _bearing, 0, 179, (v) { _bearing = v; _changed(); }, step: 1),
      _Stepper('Écart entre rangs', _rowSp, (v) { _rowSp = v; _across = _across.clamp(-v / 2, v / 2); _changed(); }),
      _Stepper('Écart entre arbres', _treeSp, (v) { _treeSp = v; _along = _along.clamp(-v / 2, v / 2); _changed(); }),
      _SliderRow('Décaler le long des rangs', '${dec(_along, 1)} m', _along, -_treeSp / 2, _treeSp / 2, (v) { _along = v; _changed(); }),
      _SliderRow('Décaler en travers', '${dec(_across, 1)} m', _across, -_rowSp / 2, _rowSp / 2, (v) { _across = v; _changed(); }),
    ];
  }

  List<Widget> _treeControls(BuildContext context, int kept) {
    final g = _grid;
    final sug = _suggested;
    final zones = g == null ? const [] : g.zones;
    return [
        Row(children: [
          Expanded(child: _Figure('Arbres', '$kept')),
          Expanded(child: _Figure('Places vides', '${_removed.length}')),
          Expanded(child: _Figure('Déclarés', _declaredTrees == null ? '—' : '$_declaredTrees')),
        ]),
        if (sug.isNotEmpty) ...[
          const SizedBox(height: 10),
          Notice('Points orange sur la carte. Vérifiez-les avec l\'agriculteur avant de les marquer.',
              title: '${sug.length} place${sug.length > 1 ? 's' : ''} vide${sug.length > 1 ? 's' : ''} '
                  'détectée${sug.length > 1 ? 's' : ''} sur l\'image',
              tone: Tone.warn, icon: Icons.satellite_alt_rounded,
              action: TextButton(onPressed: _markSuggested, child: const Text('Les marquer vides'))),
        ],
        if (g?.meanCrownM != null) ...[
          const SizedBox(height: 6),
          Text('Couronne moyenne lue sur l\'image : ${dec(g!.meanCrownM!, 1)} m', style: caption(context)),
        ],
        if (zones.isNotEmpty) ...[
          const SizedBox(height: 10),
          Wrap(spacing: 6, runSpacing: 6, children: [
            for (final z in zones) Chip2(zoneLabel(z as Map, method: g!.zonesMethod), tone: Tone.ok),
          ]),
        ],
        const SizedBox(height: 12),
        TextField(
          controller: _confirmed,
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          decoration: const InputDecoration(labelText: 'Nombre d\'arbres confirmé avec l\'agriculteur',
              helperText: 'C\'est ce nombre qui sert à extrapoler la récolte.', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        TextButton.icon(
            onPressed: () => setState(() => _confirmed.text = '$kept'),
            icon: const Icon(Icons.sync_rounded), label: Text('Reprendre le compte de la grille ($kept)')),
      ];
  }
}

// ---------------------------------------------------------------- small widgets
class _StepPill extends StatelessWidget {
  const _StepPill(this.label, {required this.active, required this.done});
  final String label;
  final bool active, done;
  @override
  Widget build(BuildContext context) => AnimatedContainer(
        duration: const Duration(milliseconds: 200),
        padding: const EdgeInsets.symmetric(vertical: 7),
        decoration: BoxDecoration(
            color: active ? Colors.white : Colors.white.withValues(alpha: done ? .28 : .12), borderRadius: BorderRadius.circular(99)),
        child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
          if (done) const Padding(padding: EdgeInsets.only(right: 4), child: Icon(Icons.check_rounded, size: 14, color: Colors.white)),
          Text(label, style: TextStyle(fontFamily: font, fontSize: 12.5, fontWeight: FontWeight.w600,
              color: active ? context.c.forest : Colors.white)),
        ]),
      );
}

class _Corner extends StatelessWidget {
  const _Corner(this.n, {required this.selected});
  final int n;
  final bool selected;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return AnimatedContainer(
      duration: const Duration(milliseconds: 150),
      decoration: BoxDecoration(
        color: selected ? c.orange : Colors.white, shape: BoxShape.circle,
        border: Border.all(color: selected ? Colors.white : c.orange, width: 3),
        boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 6)],
      ),
      alignment: Alignment.center,
      child: Text('$n', style: TextStyle(fontFamily: font, fontWeight: FontWeight.w700, fontSize: 13,
          color: selected ? Colors.white : c.forest)),
    );
  }
}

class _Figure extends StatelessWidget {
  const _Figure(this.label, this.value);
  final String label, value;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(value, style: figure(context, 20)),
        Text(label, style: caption(context)),
      ]);
}

class _SliderRow extends StatelessWidget {
  const _SliderRow(this.label, this.value, this.v, this.min, this.max, this.onChanged, {this.step});
  final String label, value;
  final double v, min, max;
  final double? step;
  final ValueChanged<double> onChanged;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Row(children: [Expanded(child: Text(label, style: headline(context, 13.5))), Text(value, style: figure(context, 14))]),
        ),
        Slider(value: v.clamp(min, max), min: min, max: max,
            divisions: step == null ? 20 : ((max - min) / step!).round(), onChanged: onChanged),
      ]);
}

class _Stepper extends StatelessWidget {
  const _Stepper(this.label, this.v, this.onChanged);
  final String label;
  final double v;
  final ValueChanged<double> onChanged;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(children: [
          Expanded(child: Text(label, style: headline(context, 13.5))),
          IconButton.filledTonal(onPressed: v > 1.5 ? () => onChanged(v - .5) : null, icon: const Icon(Icons.remove_rounded)),
          SizedBox(width: 64, child: Text('${dec(v, 1)} m', textAlign: TextAlign.center, style: figure(context, 16))),
          IconButton.filledTonal(onPressed: v < 15 ? () => onChanged(v + .5) : null, icon: const Icon(Icons.add_rounded)),
        ]),
      );
}
