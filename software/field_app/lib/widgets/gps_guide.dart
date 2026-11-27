import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../api.dart';
import '../field/gps.dart';
import '../theme.dart';
import 'satellite_map.dart';
import 'ui.dart';

/// GPS guide of the walk: the satellite image of the orchard, the drawn sections (the current one highlighted,
/// walked ones green), the trees already counted (with their count), and the phone's position. Above the map,
/// where to go: distance and direction to the start of the section while it has not started, to its end while
/// walking, and whether the operator is on the section line.
///
/// Phone GPS is ±3–6 m at best: enough to find the section and its alley, not to pick a tree. The trees
/// themselves are told apart by the trunk clicks.

LatLng _ll(Map p) => LatLng((p['lat'] as num).toDouble(), (p['lon'] as num).toDouble());

const _dirs = ['le nord', 'le nord-est', 'l\'est', 'le sud-est', 'le sud', 'le sud-ouest', 'l\'ouest', 'le nord-ouest'];

String directionWord(double bearing) => _dirs[(((bearing % 360) + 22.5) ~/ 45) % 8];

/// Distance (m) from p to the segment a-b, on a local flat projection.
double distanceToSegment(LatLng p, LatLng a, LatLng b) {
  final k = math.cos(a.latitude * math.pi / 180) * 111320.0;
  Offset xy(LatLng q) => Offset((q.longitude - a.longitude) * k, (q.latitude - a.latitude) * 110540.0);
  final pp = xy(p), bb = xy(b);
  final l2 = bb.dx * bb.dx + bb.dy * bb.dy;
  final t = l2 == 0 ? 0.0 : ((pp.dx * bb.dx + pp.dy * bb.dy) / l2).clamp(0.0, 1.0);
  return (pp - Offset(bb.dx * t, bb.dy * t)).distance;
}

class GpsGuide extends StatefulWidget {
  const GpsGuide({super.key, required this.plan, required this.route, required this.section, required this.started,
      required this.gps, this.doneSections = const {}, this.trees = const [], this.height = 380});
  final Orchard plan;
  final List route;
  final Map section;               // the section to walk now
  final bool started;              // walking in it (target = its end) or not yet (target = its start)
  final GpsService? gps;
  final Set<int> doneSections;
  final List<Map<String, dynamic>> trees; // tree_observed messages
  final double height;

  @override
  State<GpsGuide> createState() => _GpsGuideState();
}

class _GpsGuideState extends State<GpsGuide> {
  final _map = MapController();
  bool _follow = true;
  bool _ready = false;

  LatLng? get _me {
    final p = widget.gps?.last;
    return p == null ? null : LatLng(p.latitude, p.longitude);
  }

  void _fitSection() {
    final pts = [_ll(widget.section['start'] as Map), _ll(widget.section['end'] as Map), ?_me];
    _map.fitCamera(CameraFit.coordinates(coordinates: pts, padding: const EdgeInsets.all(48), maxZoom: 20));
  }

  @override
  void didUpdateWidget(GpsGuide old) {
    super.didUpdateWidget(old);
    final me = _me;
    if (_ready && _follow && me != null) {
      _map.move(me, math.max(_map.camera.zoom, 18.5));
    }
  }

  /// (headline, detail, on the line)
  (String, String, bool) _guide() {
    final me = _me;
    final a = _ll(widget.section['start'] as Map), b = _ll(widget.section['end'] as Map);
    if (me == null) {
      final st = widget.gps?.state;
      return (
        st == GpsState.denied || st == GpsState.off ? 'GPS désactivé' : 'Recherche du GPS…',
        'Suivez le tronçon orange sur la carte.',
        false
      );
    }
    const d = Distance();
    final target = widget.started ? b : a;
    final dist = d.as(LengthUnit.Meter, me, target);
    final onLine = distanceToSegment(me, a, b) <= math.max(4.0, (widget.gps?.accuracy ?? 4) * 0.8);
    final dir = directionWord(d.bearing(me, target));
    final acc = widget.gps?.accuracy;
    final accText = acc == null ? '' : ' · GPS ±${acc.toStringAsFixed(0)} m';
    if (!widget.started) {
      return dist <= 5
          ? ('Vous êtes au départ du tronçon', 'Appui long sur le bouton pour commencer$accText', true)
          : ('Départ du tronçon : ${dist.toStringAsFixed(0)} m', 'Allez vers $dir$accText', onLine);
    }
    return onLine
        ? ('Sur le tronçon · fin dans ${dist.toStringAsFixed(0)} m', 'Continuez vers $dir$accText', true)
        : ('Écart au tronçon', 'Revenez sur la ligne orange · fin vers $dir$accText', false);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final me = _me;
    final sid = widget.section['section_id'];
    final (title, detail, ok) = _guide();
    final treePts = [
      for (final t in widget.trees)
        if (t['gps'] is Map && (t['gps'] as Map)['lat'] != null) (_ll(t['gps'] as Map), (t['walk_count'] as num?)?.toInt() ?? 0)
    ];
    final acc = widget.gps?.accuracy;

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Notice(detail, tone: ok ? Tone.ok : Tone.warn, title: title, icon: ok ? Icons.near_me_rounded : Icons.explore_rounded),
      const SizedBox(height: 10),
      ClipRRect(
        borderRadius: BorderRadius.circular(22),
        child: SizedBox(
          height: widget.height,
          child: FlutterMap(
            mapController: _map,
            options: MapOptions(
              initialCenter: me ?? _ll(widget.section['start'] as Map),
              initialZoom: 19,
              maxZoom: 20.5,
              interactionOptions: const InteractionOptions(flags: InteractiveFlag.all & ~InteractiveFlag.rotate),
              onMapReady: () {
                _ready = true;
                _fitSection();
              },
              onPositionChanged: (_, hasGesture) {
                if (hasGesture && _follow) setState(() => _follow = false);
              },
            ),
            children: [
              imageryLayer(),
              CircleLayer(circles: [
                for (final (p, _) in treePts)
                  CircleMarker(point: p, radius: 1.2, useRadiusInMeter: true, color: c.lime, borderColor: Colors.white, borderStrokeWidth: 1),
              ]),
              PolylineLayer(polylines: [
                for (final s in widget.route)
                  Polyline(
                    points: [_ll(s['start'] as Map), _ll(s['end'] as Map)],
                    color: s['section_id'] == sid
                        ? c.orange
                        : widget.doneSections.contains(s['section_id'])
                            ? c.lime
                            : Colors.white.withValues(alpha: .7),
                    strokeWidth: s['section_id'] == sid ? 7 : 4,
                    borderColor: Colors.black.withValues(alpha: .35),
                    borderStrokeWidth: 1,
                  ),
              ]),
              MarkerLayer(markers: [
                for (final (k, s) in widget.route.indexed)
                  Marker(
                    point: _ll(s['start'] as Map), width: 26, height: 26,
                    child: Container(
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                          color: s['section_id'] == sid ? c.orange : c.forest,
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 2)),
                      child: Text('${k + 1}',
                          style: const TextStyle(fontFamily: font, fontSize: 11, fontWeight: FontWeight.w700, color: Colors.white)),
                    ),
                  ),
                for (final (p, n) in treePts.skip(math.max(0, treePts.length - 8)))   // numbers on the last 8 only
                  Marker(
                    point: p, width: 34, height: 20,
                    child: Container(
                      alignment: Alignment.center,
                      decoration: BoxDecoration(color: c.green, borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: Colors.white, width: 1.5)),
                      child: Text('$n', style: const TextStyle(fontFamily: font, fontSize: 10.5, fontWeight: FontWeight.w700, color: Colors.white)),
                    ),
                  ),
              ]),
              if (me != null) ...[
                if (acc != null)
                  CircleLayer(circles: [
                    CircleMarker(point: me, radius: acc, useRadiusInMeter: true,
                        color: const Color(0xFF2F80ED).withValues(alpha: .15), borderColor: const Color(0xFF2F80ED), borderStrokeWidth: 1),
                  ]),
                MarkerLayer(markers: [
                  Marker(
                    point: me, width: 22, height: 22,
                    child: Container(decoration: BoxDecoration(
                        color: const Color(0xFF2F80ED), shape: BoxShape.circle,
                        border: Border.all(color: Colors.white, width: 3),
                        boxShadow: const [BoxShadow(blurRadius: 6, color: Colors.black38)])),
                  ),
                ]),
              ],
              Positioned(
                right: 10, bottom: 28,
                child: Column(children: [
                  _MapButton(
                    icon: Icons.my_location_rounded,
                    tooltip: 'Suivre ma position',
                    active: _follow,
                    onTap: me == null
                        ? null
                        : () {
                            setState(() => _follow = true);
                            _map.move(me, math.max(_map.camera.zoom, 18.5));
                          },
                  ),
                  const SizedBox(height: 8),
                  _MapButton(
                    icon: Icons.route_rounded,
                    tooltip: 'Voir le tronçon',
                    onTap: () {
                      setState(() => _follow = false);
                      _fitSection();
                    },
                  ),
                ]),
              ),
              imageryCredits(),
            ],
          ),
        ),
      ),
    ]);
  }
}

class _MapButton extends StatelessWidget {
  const _MapButton({required this.icon, required this.tooltip, this.onTap, this.active = false});
  final IconData icon;
  final String tooltip;
  final VoidCallback? onTap;
  final bool active;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Tooltip(
      message: tooltip,
      child: Material(
        color: active ? c.green : Colors.white,
        shape: const CircleBorder(),
        elevation: 3,
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: onTap,
          child: SizedBox(width: 42, height: 42, child: Icon(icon, size: 22, color: active ? Colors.white : c.green)),
        ),
      ),
    );
  }
}
