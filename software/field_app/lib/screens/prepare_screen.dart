import 'package:flutter/material.dart';

import '../api.dart';
import '../app_state.dart';
import '../field/gps.dart';
import '../session/recorder.dart';
import '../session/route_planner.dart';
import '../theme.dart';
import '../widgets/orchard_map.dart';
import '../widgets/satellite_map.dart';
import '../widgets/ui.dart';
import '../wand/camera_wand.dart';
import '../widgets/wand_panel.dart';
import 'layout_screen.dart';
import 'walk_screen.dart';

class PrepareScreen extends StatefulWidget {
  const PrepareScreen({super.key, required this.visit});
  final Visit visit;
  @override
  State<PrepareScreen> createState() => _PrepareScreenState();
}

class _PrepareScreenState extends State<PrepareScreen> {
  Orchard? _plan;
  PlannedSession? _session;
  String? _error;
  bool _starting = false;
  /// Satellite image of the real orchard by default; the drawn plan stays one tap away.
  bool _satellite = true;
  late final AppState _app;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_plan == null && _error == null) {
      _app = AppScope.of(context);
      _app.gps.acquire();
      _app.gps.addListener(_changed);
      _load();
    }
  }

  void _changed() => mounted ? setState(() {}) : null;

  @override
  void dispose() {
    _app.gps.removeListener(_changed);
    _app.gps.release();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final plan = await _app.api.plan(widget.visit.orchard.code);
      setState(() {
        _plan = plan;
        _session = planSession(plan);
      });
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    }
  }

  /// With the grower: check the outline and the tree grid, then redraw the route on the saved plan.
  Future<void> _verifyLayout() async {
    final plan = await Navigator.push<Orchard>(context, MaterialPageRoute(builder: (_) => LayoutScreen(plan: _plan!)));
    if (plan == null || !mounted) return;
    setState(() {
      _plan = plan;
      _session = planSession(plan);
      _error = null;
    });
  }

  bool get _hasCoordinates =>
      _plan != null && (orchardOutline(_plan!).length >= 3 || _plan!.treePositions.isNotEmpty || _plan!.lat != null);

  void _openSatellite() => Navigator.push(context, MaterialPageRoute(
      builder: (_) => SatelliteScreen(plan: _plan!, route: _session!.coreRoute, onCheckLayout: _verifyLayout)));

  Future<void> _start() async {
    setState(() => _starting = true);
    try {
      await _app.api.startVisit(widget.visit.id);
      final wand = _app.source == MeasureSource.camera ? CameraWand(api: _app.api, plan: _plan!, gps: _app.gps) : _app.wand!;
      final rec = SessionRecorder(visit: widget.visit, plan: _plan!, wand: wand, operatorId: _app.user!['id'],
          planned: _session!, gps: _app.gps);
      if (!mounted) return;
      await Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => WalkScreen(recorder: rec)));
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final o = widget.visit.orchard;
    final w = _app.wand;
    final batt = (w?.lastStatus?['battery_pct'] as num?)?.round();
    final gps = _app.gps;

    final camera = _app.source == MeasureSource.camera;
    final checks = <(IconData, String, String, Tone)>[
      if (camera)
        (Icons.photo_camera_rounded, 'Mode de mesure', 'Photo par arbre · analyse serveur', Tone.ok)
      else ...[
        (Icons.sensors_rounded, 'Canne', w == null ? 'Non associée' : w.connected ? 'Connectée · ${w.name}' : 'Hors ligne',
            w?.connected == true ? Tone.ok : Tone.bad),
        (Icons.battery_5_bar_rounded, 'Batterie de la canne', batt == null ? 'En attente' : '$batt %',
            batt == null ? Tone.neutral : batt >= 30 ? Tone.ok : Tone.bad),
      ],
      (Icons.gps_fixed_rounded, 'Position GPS', switch (gps.state) {
        GpsState.good || GpsState.weak => 'Précision ± ${gps.accuracy!.toStringAsFixed(0)} m',
        GpsState.searching => 'Recherche…',
        GpsState.denied => camera ? 'Refusée · positions du plan utilisées' : 'Autorisation refusée',
        GpsState.off => camera ? 'Désactivée · positions du plan utilisées' : 'Désactivée',
      }, gps.state == GpsState.good ? Tone.ok : (gps.state == GpsState.weak || camera) ? Tone.warn : Tone.bad),
      (Icons.handshake_rounded, 'Accord du propriétaire', widget.visit.consent ? 'Enregistré' : 'Manquant',
          widget.visit.consent ? Tone.ok : Tone.bad),
      if (_plan != null)
        (Icons.grid_on_rounded, 'Plan du verger', switch (_plan!.layoutStatus) {
          'verified' => 'Vérifié sur place · ${_plan!.treePositions.length} arbres',
          'declared' => 'Contour du client, à vérifier',
          _ => _plan!.treePositions.isEmpty ? "À tracer avec l'agriculteur" : 'Plan satellite, non vérifié',
        }, _plan!.layoutVerified ? Tone.ok : _plan!.treePositions.isEmpty ? Tone.bad : Tone.warn),
    ];
    final hasGrid = _plan != null && _plan!.treePositions.isNotEmpty;
    final ready = widget.visit.consent && hasGrid &&
        (camera || (w?.connected == true && (batt == null || batt >= 30) && gps.ready));
    final okCount = checks.where((x) => x.$4 == Tone.ok).length;

    return Scaffold(
      body: _error != null && _plan == null
          ? SafeArea(child: Padding(padding: const EdgeInsets.all(20), child: Notice(_error!, title: 'Plan indisponible', tone: Tone.bad)))
          : ListView(padding: EdgeInsets.zero, children: [
              GreenHero(
                padding: EdgeInsets.fromLTRB(12, MediaQuery.of(context).padding.top + 4, 20, 24),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(children: [
                    IconButton(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.arrow_back_rounded, color: Colors.white)),
                    const Spacer(),
                    Chip2(o.code, tone: Tone.glass, icon: Icons.qr_code_2_rounded),
                  ]),
                  Padding(
                    padding: const EdgeInsets.only(left: 8),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      const SizedBox(height: 6),
                      Text(o.name, style: headline(context, 27, color: Colors.white)),
                      const SizedBox(height: 4),
                      Row(children: [
                        Icon(Icons.place_rounded, size: 16, color: c.lime),
                        const SizedBox(width: 4),
                        Flexible(child: Text([if (o.village.isNotEmpty) o.village, o.variety].join(' · '),
                            style: body(context, color: Colors.white.withValues(alpha: .8)))),
                      ]),
                      const SizedBox(height: 18),
                      Row(children: [
                        Expanded(child: GlassStat('Arbres', '${(_plan ?? o).trees}', icon: Icons.park_rounded)),
                        const SizedBox(width: 8),
                        Expanded(child: GlassStat('Surface', (_plan ?? o).areaHa == null ? '—' : '${dec((_plan ?? o).areaHa!, 2)} ha', icon: Icons.crop_free_rounded)),
                        const SizedBox(width: 8),
                        Expanded(child: GlassStat('Tronçons', _session == null ? '—' : '${_session!.coreRoute.length}', icon: Icons.route_rounded)),
                      ]),
                    ]),
                  ),
                ]),
              ),
              if (_plan == null)
                const Padding(padding: EdgeInsets.all(48), child: Center(child: CircularProgressIndicator()))
              else
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    if (widget.visit.contact != null) _contactCard(context, widget.visit.contact!),
                    if (!_plan!.layoutVerified) ...[
                      const SizedBox(height: 14),
                      _layoutCard(context),
                    ],
                    SectionTitle('Parcours du jour', trailing: Chip2('~${_session!.treesExpected} arbres', tone: Tone.orange, icon: Icons.directions_walk_rounded)),
                    if (_hasCoordinates)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: SegmentedButton<bool>(
                          segments: const [
                            ButtonSegment(value: true, icon: Icon(Icons.satellite_alt_rounded), label: Text('Satellite')),
                            ButtonSegment(value: false, icon: Icon(Icons.grid_on_rounded), label: Text('Plan')),
                          ],
                          selected: {_satellite},
                          onSelectionChanged: (v) => setState(() => _satellite = v.first),
                        ),
                      ),
                    Reveal(
                      child: SoftCard(
                        padding: const EdgeInsets.all(8),
                        child: _satellite && _hasCoordinates
                            ? AspectRatio(
                                aspectRatio: 1.1,
                                child: ClipRRect(
                                  borderRadius: BorderRadius.circular(20),
                                  child: Stack(children: [
                                    Positioned.fill(child: SatelliteOrchard(plan: _plan!, route: _session!.coreRoute, onTap: _openSatellite)),
                                    Positioned(
                                      right: 10, top: 10,
                                      child: IconButton.filled(
                                        style: IconButton.styleFrom(backgroundColor: Colors.black54),
                                        tooltip: 'Plein écran',
                                        onPressed: _openSatellite,
                                        icon: const Icon(Icons.open_in_full_rounded, color: Colors.white, size: 20)),
                                    ),
                                  ]),
                                ),
                              )
                            : OrchardMap(plan: _plan!, route: _session!.coreRoute),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Wrap(spacing: 8, runSpacing: 8, children: [
                      for (final z in _plan!.zones)
                        Chip2(zoneLabel(z as Map), tone: Tone.ok),
                    ]),
                    if (_plan!.layoutVerified) ...[
                      const SizedBox(height: 12),
                      OutlinedButton.icon(
                        onPressed: _verifyLayout,
                        style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
                        icon: const Icon(Icons.crop_free_rounded),
                        label: Text('Revoir le cadrage du verger (version ${_plan!.layoutRevision})'),
                      ),
                    ],
                    SectionTitle('Avant de démarrer', trailing: Chip2('$okCount/${checks.length}', tone: ready ? Tone.ok : Tone.warn)),
                    SoftCard(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                      child: Column(children: [
                        for (var i = 0; i < checks.length; i++) ...[
                          if (i > 0) Divider(indent: 56, color: c.line),
                          _check(context, checks[i]),
                        ],
                      ]),
                    ),
                    if (gps.state == GpsState.denied || gps.state == GpsState.off) ...[
                      const SizedBox(height: 12),
                      Notice('La position est enregistrée chaque seconde pendant la marche.', title: 'Activez la localisation',
                          action: TextButton(onPressed: gps.openSettings, child: const Text('Activer'))),
                    ],
                    if (!camera && (w == null || !w.connected)) ...[const SizedBox(height: 12), const WandPanel(onLight: true)],
                    const SizedBox(height: 14),
                    Notice(camera
                        ? 'Les tronçons sont tirés au hasard (tirage n° ${_session!.seed}). Photographiez chaque arbre dans l\'ordre ; '
                            'quand le tirage choisit un arbre, l\'application demande une photo de près d\'une partie précise.'
                        : 'Les tronçons sont tirés au hasard (tirage n° ${_session!.seed}). Pendant la marche, c\'est la canne qui '
                            'choisit où s\'arrêter : vous ne choisissez jamais les arbres.', tone: Tone.ok, icon: Icons.shuffle_rounded),
                    if (_error != null) ...[const SizedBox(height: 12), Notice(_error!, tone: Tone.bad)],
                  ]),
                ),
            ]),
      bottomNavigationBar: _plan == null
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 6, 20, 12),
                child: ready
                    ? SlideToConfirm(label: 'Glisser pour démarrer', onConfirm: _start, busy: _starting)
                    : PillAction('Vérifications en attente', icon: Icons.lock_rounded),
              ),
            ),
    );
  }

  Widget _contactCard(BuildContext context, Contact k) {
    final c = context.c;
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: SoftCard(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            const IconBubble(Icons.person_rounded, size: 40),
            const SizedBox(width: 12),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(k.name, style: headline(context, 15)),
              SelectableText(k.phone, style: body(context, color: c.ink2)),
            ])),
            if (k.ref != null) Chip2(k.ref!, tone: Tone.neutral),
          ]),
          if (k.owner != null) ...[const SizedBox(height: 8), Text('Propriétaire : ${k.owner}', style: caption(context, size: 13))],
          if (k.accessNote.isNotEmpty) ...[
            const SizedBox(height: 8),
            Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(Icons.signpost_rounded, size: 18, color: c.orange),
              const SizedBox(width: 6),
              Expanded(child: Text(k.accessNote, style: body(context, size: 13.5))),
            ]),
          ],
          if (k.notes.isNotEmpty) ...[const SizedBox(height: 6), Text('« ${k.notes} »', style: caption(context, size: 13))],
          if (!k.someonePresent) ...[const SizedBox(height: 8), const Notice('Personne ne sera sur place : appelez avant de partir.')],
        ]),
      ),
    );
  }

  Widget _layoutCard(BuildContext context) {
    final p = _plan!;
    final none = p.treePositions.isEmpty;
    return Notice(
      none
          ? "Avec l'agriculteur, tracez les limites et réglez la grille des arbres : le parcours en dépend."
          : p.layoutStatus == 'declared'
              ? 'Le client a tracé les limites sur internet. Faites-les confirmer et réglez la grille des arbres.'
              : "Plan préparé depuis le bureau. Vérifiez les limites et la grille avec l'agriculteur.",
      title: 'Vérifier le verger',
      tone: none ? Tone.bad : Tone.warn,
      icon: Icons.crop_free_rounded,
      action: TextButton(onPressed: _verifyLayout, child: const Text('Vérifier')),
    );
  }

  Widget _check(BuildContext context, (IconData, String, String, Tone) item) {
    final (icon, k, v, tone) = item;
    final (fg, _) = toneColors(context, tone);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Row(children: [
        IconBubble(icon, tone: tone, size: 42),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(k, style: headline(context, 14.5)),
            Text(v, maxLines: 1, overflow: TextOverflow.ellipsis, style: caption(context, color: tone == Tone.ok ? null : fg, size: 12.5)),
          ]),
        ),
        AnimatedSwitcher(
          duration: const Duration(milliseconds: 250),
          child: Icon(tone == Tone.ok ? Icons.check_circle_rounded : tone == Tone.neutral ? Icons.more_horiz_rounded : Icons.cancel_rounded,
              key: ValueKey(tone), color: fg, size: 24),
        ),
      ]),
    );
  }
}
