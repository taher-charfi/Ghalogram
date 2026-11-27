import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../field/gps.dart';
import '../session/recorder.dart';
import '../theme.dart';
import '../api.dart';
import '../app_state.dart';
import '../wand/camera_wand.dart';
import '../wand/wand_link.dart';
import '../widgets/camera_capture.dart';
import '../widgets/gps_guide.dart';
import '../widgets/live_view.dart';
import '../session/route_planner.dart';
import '../widgets/orchard_map.dart';
import '../widgets/section_guide.dart';
import '../widgets/sweep_widgets.dart';
import '../widgets/ui.dart';
import 'result_screen.dart';

const warningText = {
  'too_fast': 'Ralentissez : vous marchez trop vite pour un comptage net.',
  'blur': 'Image floue : tenez la tête de la canne plus stable.',
  'low_light': 'Lumière faible : la canne allume son anneau LED.',
  'radar_off': 'Radar indisponible : la caméra et le ventilateur continuent.',
  'storage_low': 'Mémoire de la canne presque pleine.',
  'overheat': 'La canne chauffe : faites une courte pause à l\'ombre.',
  'tree_skipped': 'Arbre oublié ? Vous avez marché plus d\'un écart sans cliquer.',
};

/// The measurement: guided walk, and the sweep view when the wand draws a stop.
class WalkScreen extends StatefulWidget {
  const WalkScreen({super.key, required this.recorder, this.resumed = false});
  final SessionRecorder recorder;

  /// Reopened after the server refused the session: continue it instead of starting a new one.
  final bool resumed;
  @override
  State<WalkScreen> createState() => _WalkScreenState();
}

class _WalkScreenState extends State<WalkScreen> {
  SessionRecorder get rec => widget.recorder;
  StreamSubscription<String>? _warnSub, _noticeSub;
  StreamSubscription<WandState>? _linkSub;
  String? _toast;
  bool _toastInfo = false; // information (reserves activated) rather than a warning
  bool _cameraView = false; // wand: live camera instead of the GPS guide
  Timer? _toastTimer, _clock;
  bool _finishing = false;
  int? _lastStop;
  List<PhotoShot> get _shots => cam?.shots ?? const [];
  PhotoShot? _sweepShot;

  CameraWand? get cam => rec.wand is CameraWand ? rec.wand as CameraWand : null;

  Future<void> _captureTree(Uint8List jpeg) async {
    setState(() {});
    try {
      final shot = await cam!.captureTree(jpeg);
      setState(() {});
      if (shot.stopDrawn) _sweepShot = null;
    } on ApiException catch (e) {
      _showToast(_photoError(e));
    } on StateError catch (e) {
      _showToast(e.message);
    }
    if (mounted) setState(() {});
  }

  Future<void> _captureSweep(Uint8List jpeg) async {
    setState(() {});
    try {
      final shot = await cam!.captureSweep(jpeg);
      setState(() => _sweepShot = shot);
    } on ApiException catch (e) {
      _showToast(_photoError(e));
    }
    if (mounted) setState(() {});
  }

  @override
  void initState() {
    super.initState();
    rec.addListener(_changed);
    rec.gps?.acquire();
    _warnSub = rec.warnings.listen((w) => _showToast(warningText[w] ?? w));
    _noticeSub = rec.notices.listen((n) => _showToast(n, info: true));
    _linkSub = rec.wand.states.listen((_) => setState(() {}));
    _clock = Timer.periodic(const Duration(seconds: 1), (_) => setState(() {}));
    widget.resumed ? rec.resume() : rec.start();
  }

  void _changed() {
    final s = rec.sweep;
    if (s != null && s.stopId != _lastStop) {
      _lastStop = s.stopId;
      HapticFeedback.heavyImpact();
    }
    setState(() {});
  }

  String _photoError(ApiException e) => switch (e.status) {
        0 => 'Serveur injoignable : la photo n\'a pas été analysée. Vérifiez la connexion, puis reprenez la photo.',
        404 => 'Ce serveur (${AppScope.of(context).server}) ne connaît pas encore l\'analyse des photos : '
            'il faut le redémarrer avec la dernière version.',
        401 => 'Session expirée : reconnectez-vous.',
        _ => 'Analyse impossible : ${e.message}',
      };

  void _showToast(String t, {bool info = false}) {
    setState(() {
      _toast = t;
      _toastInfo = info;
    });
    _toastTimer?.cancel();
    _toastTimer = Timer(const Duration(seconds: 4), () => mounted ? setState(() => _toast = null) : null);
  }

  Future<void> _finish() async {
    if (rec.stopsDone < SessionRecorder.minStops) {
      final leave = await showDialog<bool>(
        context: context,
        builder: (_) => AlertDialog(
          icon: Icon(Icons.ads_click_rounded, color: context.c.orange, size: 34),
          title: const Text('Pas encore assez d\'arrêts'),
          content: Text('${rec.stopsDone} arrêt${rec.stopsDone > 1 ? 's' : ''} tiré${rec.stopsDone > 1 ? 's' : ''} sur '
              '${SessionRecorder.minStops} minimum. Sans ces mesures de près, le serveur ne peut pas calculer la récolte : '
              'continuez le parcours, le tirage choisira d\'autres arbres.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Abandonner la mesure')),
            FilledButton(style: FilledButton.styleFrom(minimumSize: const Size(130, 46)),
                onPressed: () => Navigator.pop(context, false), child: const Text('Continuer')),
          ],
        ),
      );
      if (leave == true && mounted) await _abandon();
      return;
    }
    if (!rec.walkFinished) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (_) => AlertDialog(
          title: const Text('Terminer maintenant ?'),
          content: Text('Le parcours n\'est pas fini (${rec.treesWalked} arbres sur ~${rec.treesExpected}). '
              'Une mesure incomplète peut être refusée ou recevoir une note basse.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Continuer')),
            FilledButton(style: FilledButton.styleFrom(minimumSize: const Size(110, 46)),
                onPressed: () => Navigator.pop(context, true), child: const Text('Terminer')),
          ],
        ),
      );
      if (ok != true) return;
    }
    setState(() => _finishing = true);
    await rec.finish();
    if (!mounted) return;
    Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => ResultScreen(recorder: rec)));
  }

  /// Leave without sending: the visit stays open and can be measured again from the start.
  Future<void> _abandon() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Abandonner la mesure ?'),
        content: const Text('Rien n\'est envoyé. La visite reste ouverte : vous pourrez la recommencer depuis la liste des visites.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
          FilledButton(style: FilledButton.styleFrom(minimumSize: const Size(120, 46), backgroundColor: context.c.bad),
              onPressed: () => Navigator.pop(context, true), child: const Text('Abandonner')),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    await rec.finish();
    if (mounted) Navigator.pop(context);
  }

  Future<void> _skip() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Passer cet arrêt ?'),
        content: const Text('Seulement si la partie est inaccessible ou dangereuse (échelle, ruche, branche cassée). '
            'L\'arrêt est noté comme passé dans le rapport.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
          FilledButton(style: FilledButton.styleFrom(minimumSize: const Size(110, 46)),
              onPressed: () => Navigator.pop(context, true), child: const Text('Passer')),
        ],
      ),
    );
    if (ok == true) await rec.skipStop();
  }

  @override
  void dispose() {
    rec.removeListener(_changed);
    rec.gps?.release();
    _warnSub?.cancel();
    _noticeSub?.cancel();
    _linkSub?.cancel();
    _toastTimer?.cancel();
    _clock?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final sweep = rec.sweep;
    return PopScope(
      canPop: false,
      child: Scaffold(
        body: Stack(children: [
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 350),
            switchInCurve: Curves.easeOutCubic,
            transitionBuilder: (child, a) => FadeTransition(
                opacity: a, child: SlideTransition(position: Tween(begin: const Offset(0, .04), end: Offset.zero).animate(a), child: child)),
            child: sweep == null ? _walkView(context) : _sweepView(context, sweep),
          ),
          if (_toast != null)
            Positioned(left: 16, right: 16, bottom: 12,
                child: Reveal(child: DecoratedBox(
                    decoration: BoxDecoration(borderRadius: BorderRadius.circular(20), boxShadow: context.c.soft),
                    child: _toastInfo
                        ? Notice(_toast!, tone: Tone.ok, title: 'Parcours', icon: Icons.add_road_rounded)
                        : Notice(_toast!, tone: Tone.warn, title: cam != null ? 'Photo' : 'Canne',
                            icon: cam != null ? Icons.photo_camera_rounded : Icons.sensors_rounded)))),
        ]),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
            child: sweep != null
                ? sweep.result != null
                    ? SizedBox(height: 62, child: Center(child: Chip2('Reprise de la marche…', tone: Tone.ok, icon: Icons.directions_walk_rounded)))
                    : OutlinedButton.icon(onPressed: _skip, icon: const Icon(Icons.block_rounded), label: const Text('Arrêt inaccessible'))
                : Row(children: [
                    Pressable(
                      onTap: () => rec.setPaused(!rec.paused),
                      child: Container(
                        width: 62, height: 62,
                        decoration: BoxDecoration(color: context.c.surface, shape: BoxShape.circle, boxShadow: context.c.soft),
                        child: Icon(rec.paused ? Icons.play_arrow_rounded : Icons.pause_rounded, color: context.c.forest, size: 30),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: PillAction(rec.walkFinished ? 'Terminer et envoyer' : 'Terminer la mesure',
                          icon: rec.walkFinished ? Icons.cloud_upload_rounded : Icons.stop_rounded, orange: rec.walkFinished,
                          busy: _finishing, onPressed: _finish),
                    ),
                  ]),
          ),
        ),
      ),
    );
  }

  List<Widget> _statusChips(BuildContext context) {
    final w = rec.wand;
    final gps = rec.gps;
    final batt = rec.battery?.round();
    if (cam != null) {
      return [
        const Chip2('Photo', tone: Tone.glass, icon: Icons.photo_camera_rounded),
        Chip2(gps?.accuracy == null ? 'Plan' : '±${gps!.accuracy!.toStringAsFixed(0)} m', tone: Tone.glass,
            icon: gps?.state == GpsState.good ? Icons.gps_fixed_rounded : Icons.map_rounded),
        Chip2('${_shots.length} photos', tone: Tone.glass, icon: Icons.collections_rounded),
        Chip2(clock(rec.elapsed), tone: Tone.glass, icon: rec.paused ? Icons.pause_circle_rounded : Icons.timer_rounded),
      ];
    }
    return [
      Chip2(w.connected ? 'OK' : w.state == WandState.connecting ? '…' : 'Perdue',
          tone: w.connected ? Tone.glass : Tone.bad, icon: Icons.sensors_rounded, solid: !w.connected),
      Chip2(batt == null ? '—' : '$batt %', tone: batt != null && batt < 25 ? Tone.bad : Tone.glass, icon: Icons.battery_5_bar_rounded,
          solid: batt != null && batt < 25),
      Chip2(gps?.accuracy == null ? '—' : '±${gps!.accuracy!.toStringAsFixed(0)} m', tone: Tone.glass,
          icon: gps?.state == GpsState.good ? Icons.gps_fixed_rounded : Icons.gps_not_fixed_rounded),
      Chip2(clock(rec.elapsed), tone: Tone.glass, icon: rec.paused ? Icons.pause_circle_rounded : Icons.timer_rounded),
    ];
  }

  // ------------------------------------------------------------------ walk
  Widget _walkView(BuildContext context) {
    final c = context.c;
    final est = rec.preview();
    final counts = <int, int>{for (final e in rec.treeToPlanIndex.entries) e.value: rec.trees[e.key]!['walk_count'] as int};
    final swept = {for (final t in rec.sweptTrees) if (rec.treeToPlanIndex[t] != null) rec.treeToPlanIndex[t]!};
    final act = rec.activeRoute;
    final sec = cam?.currentSection ?? rec.guideSection ?? (act.isNotEmpty ? act.first : rec.route.first);
    final secIdx = rec.activeIndex(sec['section_id'] as int);
    final done = {for (final r in act) if (rec.sectionClosed(r['section_id'] as int)) r['section_id'] as int};
    final step = cam == null ? rec.wandStep : null;
    final over = rec.walkFinished || (cam?.routeDone ?? false) || step == 'done';
    final oneSided = sec['side'] != null;

    return ListView(key: const ValueKey('walk'), padding: EdgeInsets.zero, children: [
      GreenHero(
        padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 14, 20, 24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Wrap(spacing: 6, runSpacing: 6, children: _statusChips(context)),
          if (!rec.wand.connected) ...[
            const SizedBox(height: 12),
            Notice('Rapprochez le téléphone de la canne : reconnexion automatique, aucune donnée n\'est perdue.',
                tone: Tone.bad, icon: Icons.bluetooth_disabled_rounded),
          ],
          const SizedBox(height: 18),
          Text('Tronçon ${secIdx + 1} sur ${act.length} · Zone ${sec['zone_id']}${isReserve(sec) ? ' · ajouté' : ''}',
              style: caption(context, color: c.lime, size: 13)),
          const SizedBox(height: 4),
          Text(rec.paused
              ? 'Mesure en pause'
              : over
                  ? 'Parcours terminé'
                  : cam != null
                      ? 'Arbre ${cam!.next.index + 1} sur ${cam!.next.of}'
                      : step != null
                          ? (step == 'walking' && rec.treesInSection != null
                              ? 'Arbre ${rec.treesInSection! + 1} sur ${sec['trees_expected']}'
                              : stepLabel[step] ?? step)
                          : oneSided
                              ? 'Marchez dans l\'allée ${sectionLabels(rec.plan, sec).alley}'
                              : 'Marchez dans l\'allée ${(sec['row_id'] as int) + 1}',
              style: headline(context, 26, color: Colors.white)),
          if (!over) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(color: Colors.white.withValues(alpha: .14), borderRadius: BorderRadius.circular(14)),
              child: Text('Tronçon ${secIdx + 1} · ${sectionGuideText(rec.plan, sec)}',
                  style: headline(context, 14, color: Colors.white, weight: FontWeight.w500)),
            ),
          ],
          const SizedBox(height: 8),
          Text(over
              ? 'Terminez pour envoyer la session au serveur.'
              : cam != null
                  ? 'Arbre T${cam!.next.idx + 1} du rang R${cam!.next.row + 1}, ${cam!.next.side == 'left' ? 'à votre gauche' : 'à votre droite'}. '
                      'Cadrez tout l\'arbre, puis déclenchez.'
                  : step != null
                      ? stepInstruction[step] ?? ''
                      : 'Pas réguliers, canne tournée vers les arbres. Elle vibre quand elle choisit un arrêt.',
              style: body(context, color: Colors.white.withValues(alpha: .78))),
          const SizedBox(height: 16),
          Row(children: [
            for (var i = 0; i < act.length; i++) ...[
              if (i > 0) const SizedBox(width: 5),
              Expanded(child: _segment(context, i)),
            ],
          ]),
        ]),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (cam != null && !cam!.routeDone) ...[
            CameraCapture(
              label: 'Arbre T${cam!.next.idx + 1} · rang R${cam!.next.row + 1} · tronçon ${cam!.next.section + 1}',
              busy: cam!.busy, enabled: !rec.paused, onCapture: _captureTree),
            const SizedBox(height: 14),
          ],
          if (_shots.isNotEmpty) ...[
            _LastShot(_shots.first),
            const SizedBox(height: 10),
            if (_shots.length > 1) _ShotStrip(_shots.skip(1).take(12).toList()),
            const SizedBox(height: 14),
          ],
          if (cam == null) ...[
            // wand: choose between the GPS guide and the live camera of the wand
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: false, icon: Icon(Icons.map_rounded), label: Text('Carte GPS')),
                ButtonSegment(value: true, icon: Icon(Icons.videocam_rounded), label: Text('Caméra')),
              ],
              selected: {_cameraView},
              showSelectedIcon: false,
              onSelectionChanged: (v) => setState(() => _cameraView = v.first),
            ),
            const SizedBox(height: 12),
            SoftCard(
              padding: const EdgeInsets.all(10),
              child: _cameraView
                  ? LiveCameraPanel(wand: rec.wand, trees: rec.trees.values.toList())
                  : GpsGuide(plan: rec.plan, route: act, section: sec, gps: rec.gps, doneSections: done,
                      started: step != null && step != 'wait_section', trees: rec.trees.values.toList()),
            ),
            const SizedBox(height: 14),
            if (!over) ...[
              SoftCard(padding: const EdgeInsets.fromLTRB(16, 14, 16, 8), child: ButtonGuide(step: step)),
              const SizedBox(height: 14),
            ],
          ],
          SoftCard(
            padding: const EdgeInsets.all(8),
            child: OrchardMap(plan: rec.plan, route: act, counts: counts, swept: swept,
                current: rec.currentTree == null ? null : rec.treeToPlanIndex[rec.currentTree],
                currentSection: sec['section_id'] as int, doneSections: done),
          ),
          const SizedBox(height: 14),
          Row(children: [
            Expanded(child: StatTile(icon: Icons.park_rounded, value: '${rec.treesWalked}', of: '/${rec.treesExpected}', label: 'Arbres')),
            const SizedBox(width: 10),
            Expanded(child: StatTile(icon: Icons.spa_rounded, value: thousands(rec.fruitsSeen), label: 'Fruits vus', tone: Tone.orange)),
            const SizedBox(width: 10),
            Expanded(child: StatTile(icon: Icons.ads_click_rounded, value: '${rec.stopsDone}', of: '/${rec.maxStops}', label: 'Arrêts')),
          ]),
          const SizedBox(height: 14),
          SoftCard(
            padding: const EdgeInsets.fromLTRB(18, 16, 18, 14),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Text('Aperçu de la récolte', style: headline(context, 15)),
                const Spacer(),
                Chip2(est == null ? 'Calibrage' : 'Aperçu', tone: est == null ? Tone.neutral : Tone.orange, dot: true),
              ]),
              const SizedBox(height: 12),
              if (est == null) ...[
                Text('— t', style: figure(context, 40, color: c.ink3)),
                const SizedBox(height: 12),
                ClipRRect(borderRadius: BorderRadius.circular(9),
                    child: LinearProgressIndicator(value: rec.stopsDone / 4, minHeight: 8, color: c.orange)),
                const SizedBox(height: 8),
                Text('L\'aperçu apparaît après 4 arrêts (${rec.stopsDone}/4).', style: caption(context, size: 12.5)),
              ] else ...[
                Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
                  CountUp(est.kg / 1000, format: (v) => dec(v, 1), style: figure(context, 44)),
                  const SizedBox(width: 6),
                  Text('tonnes', style: headline(context, 17, color: c.ink3, weight: FontWeight.w500)),
                ]),
                const SizedBox(height: 10),
                RangeBar(kg: est.kg, low: est.low, high: est.high, min: est.kg * .5, max: est.kg * 1.5),
                Text('Le chiffre final est recalculé et scellé par le serveur.', style: caption(context, size: 12)),
              ],
            ]),
          ),
        ]),
      ),
    ]);
  }

  Widget _segment(BuildContext context, int i) {
    final c = context.c;
    final r = rec.activeRoute[i];
    final sid = r['section_id'] as int;
    final f = rec.sectionClosed(sid) ? 1.0 : ((rec.treesBySection[sid] ?? 0) / (r['trees_expected'] as int)).clamp(0.0, 1.0);
    final now = sid == (rec.guideSection?['section_id'] ?? -1);
    return Container(
      height: 8,
      decoration: BoxDecoration(color: Colors.white.withValues(alpha: .18), borderRadius: BorderRadius.circular(8)),
      alignment: Alignment.centerLeft,
      child: FractionallySizedBox(
        widthFactor: f,
        child: Container(decoration: BoxDecoration(
            gradient: now ? LinearGradient(colors: [c.orange, const Color(0xFFFFB054)]) : LinearGradient(colors: [c.lime, c.lime]),
            borderRadius: BorderRadius.circular(8))),
      ),
    );
  }

  // ------------------------------------------------------------------ sweep
  Widget _sweepView(BuildContext context, ActiveSweep s) {
    final c = context.c;
    final done = s.result != null;
    final row = rec.trees[s.treeId]?['row_id'];
    return ListView(key: ValueKey('sweep-${s.stopId}'), padding: EdgeInsets.zero, children: [
      ClipRRect(
        borderRadius: const BorderRadius.vertical(bottom: Radius.circular(36)),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 400),
          decoration: BoxDecoration(
            gradient: done
                ? c.hero
                : LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [c.orangeDeep, c.orange, const Color(0xFFFFB054)]),
          ),
          padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 14, 20, 26),
          child: Stack(children: [
            Positioned.fill(child: CustomPaint(painter: OrchardPattern(Colors.white, opacity: .1))),
            Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Wrap(spacing: 6, runSpacing: 6, children: _statusChips(context)),
              const SizedBox(height: 18),
              Row(children: [
                Chip2(done ? 'Partie couverte' : 'Arrêt ${s.stopId + 1} · tiré au hasard', tone: Tone.glass,
                    icon: done ? Icons.check_circle_rounded : Icons.shuffle_rounded),
              ]),
              const SizedBox(height: 10),
              Text(done
                  ? '${s.found} fruits trouvés'
                  : cam != null
                      ? 'Photo de près :\n${faceLabel[s.face]}, ${levelLabel[s.level]}'
                      : 'Balayez ${faceLabel[s.face]},\n${levelLabel[s.level]} de l\'arbre',
                  style: headline(context, 28, color: Colors.white)),
              const SizedBox(height: 6),
              Text(done
                  ? 'Bravo ! Reprenez la marche.'
                  : cam != null
                      ? 'Arbre ${s.treeId}${row != null ? ' · rang ${(row as int) + 1}' : ''} · approchez-vous à 30–50 cm de cette partie.'
                      : 'Arbre ${s.treeId}${row != null ? ' · rang R${(row as int) + 1}' : ''} · tête de la canne à 30–50 cm des feuilles. '
                          '${rec.wandStep == 'sweeping' ? 'Balayez, puis un clic pour finir.' : 'Un clic pour commencer le balayage, un clic pour finir.'}',
                  style: body(context, color: Colors.white.withValues(alpha: .88))),
            ]),
          ]),
        ),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (cam != null && !done) ...[
            CameraCapture(label: 'De près · ${faceLabel[s.face]} · ${levelLabel[s.level]}', busy: cam!.busy,
                accent: c.orange, onCapture: _captureSweep),
            const SizedBox(height: 14),
          ],
          if (cam != null && done && _sweepShot != null) ...[
            _LastShot(_sweepShot!),
            const SizedBox(height: 14),
          ],
          if (cam == null || done) SoftCard(
            padding: const EdgeInsets.fromLTRB(16, 18, 16, 14),
            child: Column(children: [
              Row(children: [
                Ring(
                  value: s.coverage, size: 132, stroke: 13,
                  gradient: done ? LinearGradient(colors: [c.lime, c.leaf, c.green]) : null,
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    if (done) Icon(Icons.check_rounded, color: c.green, size: 30),
                    if (!done) CountUp(s.coverage * 100, format: (v) => '${v.round()}%', style: figure(context, 30)),
                    Text(done ? 'Couvert' : 'couvert', style: caption(context)),
                  ]),
                ),
                const SizedBox(width: 18),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('Fruits trouvés', style: caption(context, size: 12.5)),
                    CountUp(s.found.toDouble(), format: (v) => thousands(v), style: figure(context, 36, color: c.orangeDeep)),
                    const SizedBox(height: 12),
                    Chip2(s.radarOpen == 0 ? 'Radar : RAS' : 'Radar : ${s.radarOpen} à voir',
                        tone: s.radarOpen == 0 ? Tone.ok : Tone.orange, icon: Icons.radar_rounded),
                  ]),
                ),
              ]),
            ]),
          ),
          const SizedBox(height: 14),
          SoftCard(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Partie à balayer', style: headline(context, 15)),
              const SizedBox(height: 10),
              TreeParts(face: s.face, level: s.level, coverage: s.coverage),
            ]),
          ),
          const SizedBox(height: 12),
          Center(
            child: Text('Probabilité du tirage : ${dec(s.piTree, 3)} × 1/6 · u = ${dec(s.drawU, 4)}',
                style: caption(context, size: 11.5)),
          ),
        ]),
      ),
    ]);
  }
}


/// The photo just analysed by the server, with the detections drawn.
class _LastShot extends StatelessWidget {
  const _LastShot(this.shot);
  final PhotoShot shot;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Reveal(
      key: ValueKey(shot),
      child: SoftCard(
        padding: const EdgeInsets.all(8),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(20),
            child: AspectRatio(aspectRatio: 4 / 3, child: Image.memory(shot.annotated, fit: BoxFit.cover, gaplessPlayback: true)),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(8, 10, 8, 4),
            child: Row(children: [
              IconBubble(shot.kind == 'tree' ? Icons.park_rounded : Icons.center_focus_strong_rounded,
                  tone: shot.kind == 'tree' ? Tone.ok : Tone.orange, size: 38),
              const SizedBox(width: 10),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(shot.kind == 'tree' ? 'Arbre ${shot.treeId} analysé' : 'Partie de l\'arbre ${shot.treeId} analysée',
                      style: headline(context, 14.5)),
                  Text(shot.kind == 'tree' ? 'fruits visibles sur la photo' : 'fruits comptés de près', style: caption(context, size: 12)),
                ]),
              ),
              CountUp(shot.count.toDouble(), format: (v) => thousands(v),
                  style: figure(context, 26, color: shot.kind == 'tree' ? c.green : c.orangeDeep)),
            ]),
          ),
          if (shot.stopDrawn)
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 6, 4, 4),
              child: Notice('Cet arbre est tiré au hasard : une photo de près est demandée.', tone: Tone.warn, icon: Icons.shuffle_rounded),
            ),
        ]),
      ),
    );
  }
}

/// Earlier photos of the session, as small thumbnails with their count.
class _ShotStrip extends StatelessWidget {
  const _ShotStrip(this.shots);
  final List<PhotoShot> shots;
  @override
  Widget build(BuildContext context) => SizedBox(
        height: 76,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          itemCount: shots.length,
          separatorBuilder: (_, _) => const SizedBox(width: 8),
          itemBuilder: (context, i) {
            final s = shots[i];
            return ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: SizedBox(
                width: 76,
                child: Stack(fit: StackFit.expand, children: [
                  Image.memory(s.annotated, fit: BoxFit.cover, gaplessPlayback: true),
                  Positioned(left: 4, bottom: 4, child: Chip2('${s.count}', tone: s.kind == 'tree' ? Tone.ok : Tone.orange, solid: true)),
                ]),
              ),
            );
          },
        ),
      );
}
