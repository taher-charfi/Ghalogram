import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';
import 'package:permission_handler/permission_handler.dart';

import '../app_state.dart';
import '../theme.dart';
import '../wand/ble_wand.dart';
import '../wand/wand_link.dart';
import '../widgets/live_view.dart';
import '../widgets/ui.dart';
import '../widgets/wand_panel.dart';

Future<void> openWandScreen(BuildContext context) =>
    Navigator.push(context, MaterialPageRoute(builder: (_) => const WandScreen()));

/// Pair the phone with a wand, see its state, reconnect or forget it.
class WandScreen extends StatefulWidget {
  const WandScreen({super.key, this.embedded = false});
  final bool embedded;
  @override
  State<WandScreen> createState() => _WandScreenState();
}

class _WandScreenState extends State<WandScreen> {
  final _scanner = bleSupported ? WandScanner() : null;
  StreamSubscription<List<WandCandidate>>? _scan;
  StreamSubscription<BleStatus>? _statusSub;
  BleStatus _ble = BleStatus.unknown;
  List<WandCandidate> _found = [];
  bool _scanning = false;
  String? _pairing, _error;

  @override
  void initState() {
    super.initState();
    _askPermissions();
  }

  /// Android 12+ grants Bluetooth only at run time ("Nearby devices"); older versions need the location
  /// permission to scan. flutter_reactive_ble does not ask: without this the status stays "unauthorized".
  Future<void> _askPermissions({bool openSettingsIfBlocked = false}) async {
    if (_scanner == null) return;
    if (defaultTargetPlatform == TargetPlatform.android) {
      final r = await [Permission.bluetoothScan, Permission.bluetoothConnect, Permission.locationWhenInUse].request();
      if (openSettingsIfBlocked && r.values.any((s) => s.isPermanentlyDenied)) await openAppSettings();
    }
    _listenStatus();
  }

  /// (Re)subscribes to the Bluetooth status, so a permission just granted is seen at once.
  void _listenStatus() {
    _statusSub?.cancel();
    _statusSub = _scanner?.status.listen((s) {
      if (!mounted) return;
      setState(() => _ble = s);
      if (s == BleStatus.ready && !_scanning && !widget.embedded && AppScope.of(context).wand?.connected != true) _startScan();
    });
  }

  void _startScan() {
    _scan?.cancel();
    setState(() {
      _scanning = true;
      _found = [];
      _error = null;
    });
    _scan = _scanner!.scan().listen((l) => setState(() => _found = l),
        onError: (Object e) => setState(() {
              _error = 'Recherche impossible : $e';
              _scanning = false;
            }));
    Timer(const Duration(seconds: 20), _stopScan);
  }

  void _stopScan() {
    _scan?.cancel();
    _scan = null;
    if (mounted) setState(() => _scanning = false);
  }

  Future<void> _pair(WandCandidate w) async {
    _stopScan();
    setState(() {
      _pairing = w.id;
      _error = null;
    });
    try {
      await AppScope.of(context).pairWand(w);
      if (mounted && !widget.embedded) Navigator.pop(context);
    } catch (e) {
      setState(() => _error = 'Connexion à ${w.name} impossible. Rapprochez-vous et vérifiez qu\'elle est allumée.');
    } finally {
      if (mounted) setState(() => _pairing = null);
    }
  }

  @override
  void dispose() {
    _scan?.cancel();
    _statusSub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    final c = context.c;
    final w = app.wand;
    final top = MediaQuery.of(context).padding.top;
    final content = ListView(padding: EdgeInsets.zero, children: [
      GreenHero(
        padding: EdgeInsets.fromLTRB(20, top + (widget.embedded ? 18 : 4), 20, 26),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (!widget.embedded)
            IconButton(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.arrow_back_rounded, color: Colors.white)),
          Center(child: _Radar(active: app.source == MeasureSource.wand && (_scanning || w?.state == WandState.connecting),
              connected: app.source == MeasureSource.camera || w?.connected == true,
              icon: app.source == MeasureSource.camera ? Icons.photo_camera_rounded : null)),
          const SizedBox(height: 14),
          Center(child: Text(app.source == MeasureSource.camera ? 'Photo par arbre' : w?.connected == true ? 'Canne prête' : 'Canne de mesure',
              style: headline(context, 24, color: Colors.white))),
          const SizedBox(height: 4),
          Center(
            child: Text(
              app.source == MeasureSource.camera
                  ? 'Photographiez chaque arbre du parcours : le serveur compte les fruits et renvoie la photo analysée.'
                  : w?.connected == true
                  ? '${w!.name} est connectée à ce téléphone.'
                  : 'Allumez la canne : sa bague LED clignote. Gardez le téléphone à moins de 2 m.',
              textAlign: TextAlign.center,
              style: body(context, color: Colors.white.withValues(alpha: .78)),
            ),
          ),
        ]),
      ),
      Padding(
        padding: EdgeInsets.fromLTRB(20, 18, 20, widget.embedded ? 120 : 30),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const SectionTitle('Mode de mesure', padding: EdgeInsets.fromLTRB(4, 4, 4, 12)),
          _SourceCard(MeasureSource.camera, Icons.photo_camera_rounded, 'Photo par arbre',
              'Une photo de chaque arbre avec la caméra ; le serveur analyse et renvoie les fruits comptés.'),
          const SizedBox(height: 10),
          _SourceCard(MeasureSource.wand, Icons.sensors_rounded, 'Canne Bluetooth',
              'La canne compte en marchant et balaie les arrêts tirés.'),
          if (app.source == MeasureSource.wand) const SectionTitle('Canne'),
          if (app.source == MeasureSource.camera)
            const SizedBox()
          else if (!bleSupported)
            const Notice('Le Bluetooth n\'est pas disponible sur cette plateforme. Installez l\'application Android ou iOS.',
                tone: Tone.neutral, icon: Icons.bluetooth_disabled_rounded)
          else ...[
            if (w != null) ...[
              const WandPanel(onLight: true),
              const SizedBox(height: 12),
              SoftCard(padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 6), child: _spec(context, w)),
              const SizedBox(height: 14),
              if (w.connected) ...[
                FilledButton.icon(onPressed: () => openLiveView(context, w),
                    icon: const Icon(Icons.videocam_rounded), label: const Text('Vue caméra en direct')),
                const SizedBox(height: 10),
              ],
              Row(children: [
                if (!w.connected) ...[
                  Expanded(child: FilledButton.icon(onPressed: () => app.connectWand().catchError((_) {}),
                      icon: const Icon(Icons.bluetooth_searching_rounded), label: const Text('Reconnecter'))),
                  const SizedBox(width: 10),
                ],
                Expanded(
                  child: OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(foregroundColor: c.bad),
                    onPressed: () => app.forgetWand(),
                    icon: const Icon(Icons.link_off_rounded),
                    label: const Text('Oublier'),
                  ),
                ),
              ]),
            ],
            if (w == null || !w.connected) ...[
              SectionTitle(w == null ? 'Cannes à proximité' : 'Autre canne',
                  trailing: _scanning
                      ? Chip2('Recherche…', tone: Tone.orange, dot: true)
                      : TextButton.icon(onPressed: _ble == BleStatus.ready ? _startScan : null,
                          icon: const Icon(Icons.radar_rounded, size: 18), label: const Text('Rechercher'))),
              if (_ble != BleStatus.ready && _ble != BleStatus.unknown) ...[
                Notice(_bleText(_ble),
                    action: _ble == BleStatus.unauthorized
                        ? TextButton(
                            onPressed: () => _askPermissions(openSettingsIfBlocked: true),
                            child: const Text('Autoriser'))
                        : null),
                const SizedBox(height: 10),
              ],
              if (_error != null) ...[Notice(_error!, tone: Tone.bad), const SizedBox(height: 10)],
              for (final f in _found) Padding(padding: const EdgeInsets.only(bottom: 10), child: _candidate(context, f)),
              if (_found.isEmpty && _scanning)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 20),
                  child: Text('Aucune canne détectée pour l\'instant…', textAlign: TextAlign.center, style: body(context)),
                ),
            ],
          ],
        ]),
      ),
    ]);
    return widget.embedded ? content : Scaffold(body: content);
  }

  Widget _spec(BuildContext context, WandLink w) {
    final s = w.lastStatus;
    final temp = (s?['temp_c'] as num?)?.toStringAsFixed(0);
    final models = w.modelVersions.entries.map((e) => '${e.key} ${e.value}').join(' · ');
    Widget row(IconData i, String k, String v) => Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Row(children: [
            Icon(i, size: 20, color: context.c.green),
            const SizedBox(width: 12),
            Text(k, style: body(context)),
            const SizedBox(width: 12),
            Expanded(child: Text(v, textAlign: TextAlign.end, style: headline(context, 14))),
          ]),
        );
    return Column(children: [
      row(Icons.qr_code_rounded, 'N° de série', w.serial),
      if (w.firmware.isNotEmpty) row(Icons.memory_rounded, 'Logiciel', 'v${w.firmware}'),
      if (models.isNotEmpty) row(Icons.auto_awesome_rounded, 'Modèles IA', models),
      if (temp != null) row(Icons.thermostat_rounded, 'Température', '$temp °C'),
      if (w.connected && wandStepText(s) != null) row(Icons.directions_walk_rounded, 'Étape', wandStepText(s)!),
      row(Icons.network_cell_rounded, 'Signal', w.rssi == null ? '—' : '${signalLabel(w.rssi)} · ${w.rssi} dBm'),
    ]);
  }

  Widget _candidate(BuildContext context, WandCandidate f) {
    final c = context.c;
    final bars = f.rssi > -60 ? 4 : f.rssi > -70 ? 3 : f.rssi > -80 ? 2 : 1;
    return SoftCard(
      onTap: _pairing == null ? () => _pair(f) : null,
      padding: const EdgeInsets.all(14),
      child: Row(children: [
        const IconBubble(Icons.sensors_rounded, size: 46),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(f.name, style: headline(context, 16)),
            Row(children: [
              for (var i = 0; i < 4; i++)
                Container(width: 4, height: 5.0 + i * 3, margin: const EdgeInsets.only(right: 2, top: 4),
                    decoration: BoxDecoration(color: i < bars ? c.green : c.line, borderRadius: BorderRadius.circular(2))),
              const SizedBox(width: 6),
              Text('${f.rssi} dBm', style: caption(context)),
            ]),
          ]),
        ),
        _pairing == f.id
            ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.4))
            : Chip2('Associer', tone: Tone.ok, icon: Icons.link_rounded),
      ]),
    );
  }

  String _bleText(BleStatus s) => switch (s) {
        BleStatus.poweredOff => 'Le Bluetooth est éteint. Activez-le dans les réglages du téléphone.',
        BleStatus.unauthorized => 'L\'application n\'a pas l\'autorisation d\'utiliser le Bluetooth. '
            'Touchez « Autoriser » (Appareils à proximité et Position).',
        BleStatus.locationServicesDisabled => 'Activez la localisation : Android l\'exige pour trouver la canne.',
        BleStatus.unsupported => 'Ce téléphone ne prend pas en charge le Bluetooth basse consommation.',
        _ => 'Bluetooth indisponible.',
      };
}

/// Pulsing rings around the wand icon while searching or connecting.
class _Radar extends StatefulWidget {
  const _Radar({required this.active, required this.connected, this.icon});
  final bool active, connected;
  final IconData? icon;
  @override
  State<_Radar> createState() => _RadarState();
}

class _RadarState extends State<_Radar> with SingleTickerProviderStateMixin {
  late final _a = AnimationController(vsync: this, duration: const Duration(milliseconds: 2200))..repeat();
  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return SizedBox(
      width: 150, height: 150,
      child: AnimatedBuilder(
        animation: _a,
        builder: (_, _) => CustomPaint(
          painter: _RadarPainter(widget.active ? _a.value : 0, c.lime),
          child: Center(
            child: Container(
              width: 74, height: 74,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                gradient: widget.connected ? LinearGradient(colors: [c.lime, c.leaf]) : null,
                color: widget.connected ? null : Colors.white.withValues(alpha: .16),
                border: Border.all(color: Colors.white.withValues(alpha: .4), width: 2),
              ),
              child: Icon(widget.icon ?? (widget.connected ? Icons.check_rounded : Icons.sensors_rounded), color: Colors.white, size: 34),
            ),
          ),
        ),
      ),
    );
  }
}

class _RadarPainter extends CustomPainter {
  _RadarPainter(this.t, this.color);
  final double t;
  final Color color;
  @override
  void paint(Canvas canvas, Size s) {
    final ctr = s.center(Offset.zero);
    for (var k = 0; k < 3; k++) {
      final p = (t + k / 3) % 1;
      final r = 38 + p * (s.width / 2 - 38);
      canvas.drawCircle(ctr, r, Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2
        ..color = color.withValues(alpha: t == 0 ? .18 / (k + 1) : (1 - p) * .6));
    }
    if (t == 0) return;
    canvas.drawArc(Rect.fromCircle(center: ctr, radius: s.width / 2 - 4), t * math.pi * 2, .8, true,
        Paint()..shader = SweepGradient(colors: [color.withValues(alpha: 0), color.withValues(alpha: .25)],
            transform: GradientRotation(t * math.pi * 2)).createShader(Rect.fromCircle(center: ctr, radius: s.width / 2)));
  }

  @override
  bool shouldRepaint(_RadarPainter o) => o.t != t;
}


class _SourceCard extends StatelessWidget {
  const _SourceCard(this.source, this.icon, this.title, this.text);
  final MeasureSource source;
  final IconData icon;
  final String title, text;
  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    final c = context.c;
    final on = app.source == source;
    return Pressable(
      onTap: () => app.setSource(source),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 220),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: c.surface,
          borderRadius: BorderRadius.circular(24),
          border: Border.all(color: on ? c.green : Colors.transparent, width: 2),
          boxShadow: c.soft,
        ),
        child: Row(children: [
          IconBubble(icon, tone: on ? Tone.ok : Tone.neutral, size: 46),
          const SizedBox(width: 14),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: headline(context, 15.5)),
              const SizedBox(height: 2),
              Text(text, style: caption(context, size: 12.5)),
            ]),
          ),
          const SizedBox(width: 8),
          Icon(on ? Icons.radio_button_checked_rounded : Icons.radio_button_off_rounded, color: on ? c.green : c.ink3),
        ]),
      ),
    );
  }
}
