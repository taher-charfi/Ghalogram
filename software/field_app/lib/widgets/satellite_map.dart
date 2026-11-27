import 'dart:io' show Platform;

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../api.dart';
import '../theme.dart';
import 'ui.dart';

/// Esri World Imagery, the same tiles as the web pages and the server's row detection.
const imageryUrl = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
const imageryCredit = 'Imagerie Esri, Maxar, Earthstar Geographics';

final _inTests = !kIsWeb && Platform.environment.containsKey('FLUTTER_TEST');

/// Satellite tiles. On the phone they are cached, so an orchard looked at once (at the office, on Wi-Fi)
/// still shows in the field with a weak signal. Widget tests have no cache folder: caching is off there.
TileLayer imageryLayer() => TileLayer(
      urlTemplate: imageryUrl,
      userAgentPackageName: 'tn.ghalogram.field',
      maxNativeZoom: 19,
      maxZoom: 20.5,
      tileProvider: _inTests
          ? NetworkTileProvider(cachingProvider: const DisabledMapCachingProvider(), silenceExceptions: true)
          : NetworkTileProvider(),
    );

/// Small credit for the imagery, bottom left (the built-in attribution row is too wide on a phone).
Widget imageryCredits() => Align(
      alignment: Alignment.bottomLeft,
      child: Container(
        margin: const EdgeInsets.all(4),
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
        decoration: BoxDecoration(color: Colors.black.withValues(alpha: .45), borderRadius: BorderRadius.circular(6)),
        child: const Text('© Esri, Maxar', style: TextStyle(fontSize: 9, color: Colors.white)),
      ),
    );

LatLng _ll(Map p) => LatLng((p['lat'] as num).toDouble(), (p['lon'] as num).toDouble());

/// Outline of the orchard: the verified layout first, then the polygon on file.
List<LatLng> orchardOutline(Orchard o) =>
    [for (final p in ((o.layout?['outline'] as List?) ?? o.polygon ?? const [])) _ll(p as Map)];

/// The real orchard seen from the satellite, with the outline, every tree of the grid and the drawn route
/// (orange sections, numbered like on the plan). Used small on the preparation screen and full screen.
class SatelliteOrchard extends StatefulWidget {
  const SatelliteOrchard({super.key, required this.plan, this.route = const [], this.interactive = false, this.onTap});
  final Orchard plan;
  final List route;
  final bool interactive;
  final VoidCallback? onTap;

  @override
  State<SatelliteOrchard> createState() => _SatelliteOrchardState();
}

class _SatelliteOrchardState extends State<SatelliteOrchard> {
  final _map = MapController();

  List<LatLng> get _outline => orchardOutline(widget.plan);
  List<LatLng> get _trees => [for (final t in widget.plan.treePositions) _ll(t)];

  List<LatLng> get _bounds {
    final pts = [..._outline];
    if (pts.length < 3) pts.addAll(_trees);
    if (pts.isEmpty && widget.plan.lat != null) pts.add(LatLng(widget.plan.lat!, widget.plan.lon!));
    return pts;
  }

  void _fit() {
    final b = _bounds;
    if (b.length >= 2) {
      _map.fitCamera(CameraFit.coordinates(coordinates: b, padding: const EdgeInsets.all(28), maxZoom: 19.5));
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final b = _bounds;
    final center = b.isEmpty ? const LatLng(36.66, 10.59) : b.first;
    final outline = _outline;
    final trees = _trees;
    final many = trees.length > 1500; // keep the small map smooth on big orchards

    return FlutterMap(
      mapController: _map,
      options: MapOptions(
        initialCenter: center,
        initialZoom: 18,
        maxZoom: 20.5,
        interactionOptions: InteractionOptions(
            flags: widget.interactive ? InteractiveFlag.all & ~InteractiveFlag.rotate : InteractiveFlag.none),
        onTap: widget.onTap == null ? null : (_, _) => widget.onTap!(),
        onMapReady: _fit,
      ),
      children: [
        imageryLayer(),
        if (outline.length >= 3)
          PolygonLayer(polygons: [
            Polygon(points: outline, color: c.lime.withValues(alpha: .10), borderColor: c.orange, borderStrokeWidth: 2.5),
          ]),
        if (trees.isNotEmpty && !many)
          CircleLayer(circles: [
            for (final t in trees)
              CircleMarker(point: t, radius: 1.1, useRadiusInMeter: true,
                  color: Colors.white.withValues(alpha: .75), borderColor: c.forest, borderStrokeWidth: 1),
          ]),
        if (widget.route.isNotEmpty) ...[
          PolylineLayer(polylines: [
            for (final s in widget.route)
              Polyline(points: [_ll(s['start'] as Map), _ll(s['end'] as Map)], color: c.orange, strokeWidth: 5,
                  borderColor: Colors.white, borderStrokeWidth: 1.5),
          ]),
          MarkerLayer(markers: [
            for (final (k, s) in widget.route.indexed)
              Marker(
                point: _ll(s['start'] as Map), width: 24, height: 24,
                child: Container(
                  alignment: Alignment.center,
                  decoration: BoxDecoration(color: c.orange, shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 2)),
                  child: Text('${k + 1}', // walking order, as on the walk screen
                      style: const TextStyle(fontFamily: font, fontSize: 11, fontWeight: FontWeight.w700, color: Colors.white)),
                ),
              ),
          ]),
        ],
        if (widget.interactive)
          Positioned(
            right: 12, bottom: 34,
            child: FloatingActionButton.small(heroTag: null, onPressed: _fit, child: const Icon(Icons.center_focus_strong_rounded)),
          ),
        imageryCredits(),
      ],
    );
  }
}

/// Full screen satellite view of the orchard, with the way to the layout check.
class SatelliteScreen extends StatelessWidget {
  const SatelliteScreen({super.key, required this.plan, this.route = const [], this.onCheckLayout});
  final Orchard plan;
  final List route;
  final VoidCallback? onCheckLayout;

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Scaffold(
      body: Stack(children: [
        Positioned.fill(child: SatelliteOrchard(plan: plan, route: route, interactive: true)),
        Positioned(
          left: 12, right: 12, top: MediaQuery.of(context).padding.top + 8,
          child: Row(children: [
            IconButton.filled(
                style: IconButton.styleFrom(backgroundColor: Colors.black54),
                onPressed: () => Navigator.pop(context), icon: const Icon(Icons.arrow_back_rounded, color: Colors.white)),
            const SizedBox(width: 8),
            Expanded(
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                decoration: BoxDecoration(color: Colors.black.withValues(alpha: .6), borderRadius: BorderRadius.circular(16)),
                child: Text(
                  '${plan.name} Â· ${plan.treePositions.length} arbres'
                  '${route.isEmpty ? '' : ' Â· ${route.length} tronÃ§ons'}',
                  style: body(context, size: 13.5, color: Colors.white), maxLines: 1, overflow: TextOverflow.ellipsis),
              ),
            ),
          ]),
        ),
        if (onCheckLayout != null)
          Positioned(
            left: 20, right: 20, bottom: MediaQuery.of(context).padding.bottom + 18,
            child: PillAction(plan.layoutVerified ? 'Revoir le cadrage du verger' : 'VÃ©rifier le cadrage du verger',
                icon: Icons.crop_free_rounded, orange: true, onPressed: () {
                  Navigator.pop(context);
                  onCheckLayout!();
                }),
          ),
        Positioned(
          left: 12, bottom: MediaQuery.of(context).padding.bottom + (onCheckLayout != null ? 84 : 18),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(color: Colors.black.withValues(alpha: .55), borderRadius: BorderRadius.circular(12)),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              Icon(Icons.circle, size: 10, color: Colors.white.withValues(alpha: .85)),
              Text(' arbre   ', style: caption(context, color: Colors.white)),
              Container(width: 16, height: 4, color: c.orange),
              Text(' tronÃ§on Ã  parcourir', style: caption(context, color: Colors.white)),
            ]),
          ),
        ),
      ]),
    );
  }
}
