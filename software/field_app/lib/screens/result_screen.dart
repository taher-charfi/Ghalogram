import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api.dart';
import '../app_state.dart';
import '../session/recorder.dart';
import '../theme.dart';
import '../widgets/ui.dart';
import 'walk_screen.dart';

/// Uploads the session and shows the sealed report.
class ResultScreen extends StatefulWidget {
  const ResultScreen({super.key, required this.recorder});
  final SessionRecorder recorder;
  @override
  State<ResultScreen> createState() => _ResultScreenState();
}

class _ResultScreenState extends State<ResultScreen> {
  ReportCreated? _report;
  ApiException? _error;
  bool _busy = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_report == null && _error == null && !_busy) _upload();
  }

  Future<void> _upload() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final r = await AppScope.of(context).api.uploadSession(widget.recorder.bundle());
      setState(() => _report = r);
    } on ApiException catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final rec = widget.recorder;
    final r = _report;
    final c = context.c;
    return PopScope(
      canPop: r != null || _error != null,
      child: Scaffold(
        body: ListView(padding: EdgeInsets.zero, children: [
          GreenHero(
            padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 20, 20, 28),
            child: AnimatedSwitcher(
              duration: const Duration(milliseconds: 500),
              child: r == null ? _pending(context) : _sealedHero(context, r),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 18, 20, 28),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Row(children: [
                Expanded(child: StatTile(icon: Icons.park_rounded, value: '${rec.trees.length}', label: 'Arbres')),
                const SizedBox(width: 10),
                Expanded(child: StatTile(icon: Icons.ads_click_rounded, value: '${rec.stopsDone}', label: 'Arrêts', tone: Tone.orange)),
                const SizedBox(width: 10),
                Expanded(child: StatTile(icon: Icons.timer_rounded, value: clock(rec.elapsed), label: 'Durée')),
              ]),
              const SizedBox(height: 16),
              if (_error != null) ..._failed(context, _error!),
              if (r != null) ...[
                Reveal(
                  child: SoftCard(
                    padding: const EdgeInsets.all(18),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Row(children: [
                        const IconBubble(Icons.qr_code_2_rounded, size: 40),
                        const SizedBox(width: 12),
                        Expanded(child: Text('Code de vérification', style: headline(context, 16))),
                      ]),
                      const SizedBox(height: 14),
                      _CodeBoxes(r.verifyCode),
                      const SizedBox(height: 12),
                      Text('L\'acheteur vérifie ce code sur ${Uri.tryParse(r.shareUrl)?.authority ?? 'ghalogram.tn'}/v. '
                          'Toute modification du rapport est détectée.', style: body(context, size: 13)),
                    ]),
                  ),
                ),
                const SizedBox(height: 16),
                PillAction('Copier le lien du rapport', icon: Icons.link_rounded, orange: true, onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: r.shareUrl));
                  if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Lien copié : envoyez-le au client')));
                }),
                const SizedBox(height: 12),
                OutlinedButton.icon(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.home_rounded),
                    label: const Text('Retour aux visites')),
              ],
              if (_busy && r == null) Center(child: Text('Cela prend quelques secondes.', style: caption(context, color: c.ink3))),
            ]),
          ),
        ]),
      ),
    );
  }

  Widget _pending(BuildContext context) => Column(key: const ValueKey('pending'), children: [
        Ring(
          value: _busy ? .7 : 0, size: 110, stroke: 10,
          gradient: LinearGradient(colors: [context.c.lime, Colors.white]),
          track: Colors.white.withValues(alpha: .15),
          child: _busy ? const _Spinner() : Icon(_refused ? Icons.playlist_add_rounded : Icons.cloud_off_rounded, color: Colors.white, size: 36),
        ),
        const SizedBox(height: 16),
        Text(_busy ? 'Scellement du rapport…' : _refused ? 'Mesure à compléter' : 'Envoi interrompu',
            style: headline(context, 22, color: Colors.white)),
        const SizedBox(height: 6),
        Text(_busy
            ? 'Le serveur refait tous les calculs à partir des mesures, contrôle la qualité puis signe le rapport.'
            : _refused
                ? 'Le serveur n\'a pas pu calculer la récolte avec ces mesures. Reprenez la mesure pour la compléter.'
                : 'La session est gardée sur ce téléphone. Réessayez dès que la connexion revient.',
            textAlign: TextAlign.center, style: body(context, color: Colors.white.withValues(alpha: .8))),
      ]);

  Widget _sealedHero(BuildContext context, ReportCreated r) {
    final c = context.c;
    final gradeTone = r.grade == 'A' ? Tone.ok : r.grade == 'B' ? Tone.warn : Tone.bad;
    return Column(key: const ValueKey('sealed'), crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Stack(clipBehavior: Clip.none, children: [
          const GhLogo(size: 30, badge: true),
          Positioned(right: -4, bottom: -4, child: Container(
            width: 22, height: 22,
            decoration: BoxDecoration(color: c.orange, shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 2)),
            child: const Icon(Icons.check_rounded, size: 14, color: Colors.white),
          )),
        ]),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Rapport scellé', style: headline(context, 20, color: Colors.white)),
            Text('${r.code} · ${widget.recorder.plan.name}', maxLines: 1, overflow: TextOverflow.ellipsis,
                style: caption(context, color: Colors.white70, size: 12.5)),
          ]),
        ),
      ]),
      const SizedBox(height: 22),
      Row(children: [
        Expanded(child: Text('Fruits sur les arbres', style: caption(context, color: c.lime, size: 13))),
        Chip2('Qualité ${r.grade}', tone: gradeTone, solid: true, icon: Icons.workspace_premium_rounded),
      ]),
      Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
        CountUp(r.kg / 1000, format: (v) => dec(v, 1), style: figure(context, 64, color: Colors.white)),
        const SizedBox(width: 8),
        Text('tonnes', style: headline(context, 22, color: Colors.white70, weight: FontWeight.w500)),
      ]),
      const SizedBox(height: 4),
      Text('Entre ${tonnes(r.kgLow)} et ${tonnes(r.kgHigh)} t, avec 90 % de confiance', style: body(context, color: Colors.white.withValues(alpha: .85))),
      const SizedBox(height: 14),
      Glass(padding: const EdgeInsets.fromLTRB(14, 10, 14, 4), child: RangeBar(kg: r.kg, low: r.kgLow, high: r.kgHigh, onDark: true)),
    ]);
  }

  /// The server answered and refused the measurement (a retry of the same data would be refused again).
  bool get _refused => _error != null && _error!.status >= 400 && _error!.status < 500 && _error!.status != 401;

  /// Server reasons, said for the operator.
  static String explain(String err) {
    final stops = RegExp(r'only (\d+) random stops measured').firstMatch(err);
    if (stops != null) {
      return 'Seulement ${stops.group(1)} arrêt${stops.group(1) == '1' ? '' : 's'} tiré${stops.group(1) == '1' ? '' : 's'} mesuré${stops.group(1) == '1' ? '' : 's'} : '
          'il en faut au moins 3. Continuez le parcours, le tirage choisira d\'autres arbres.';
    }
    if (err.contains('no tree was counted')) return 'Aucun arbre n\'a été mesuré.';
    if (err.contains('no fruit diameters')) return 'Les mesures de près ne contiennent aucun fruit.';
    if (err.contains('consent')) return 'L\'accord du propriétaire n\'est pas enregistré pour cette visite.';
    if (err.contains('another operator')) return 'Cette visite est attribuée à un autre opérateur.';
    if (err.contains('no planned visit')) return 'Aucune visite planifiée pour ce verger ne vous est attribuée.';
    if (err.contains('photo')) return 'Une photo de la session n\'a pas été retrouvée sur le serveur. Reprenez la photo concernée.';
    return err;
  }

  void _resume() => Navigator.pushReplacement(context,
      MaterialPageRoute(builder: (_) => WalkScreen(recorder: widget.recorder, resumed: true)));

  List<Widget> _failed(BuildContext context, ApiException e) => [
        Notice(
          _refused
              ? (e.errors.isEmpty ? e.message : e.errors.take(4).map(explain).join('\n'))
              : e.status == 401
                  ? 'Session de connexion expirée : reconnectez-vous puis renvoyez.'
                  : 'Le serveur est injoignable ou indisponible. Vos mesures sont gardées : réessayez dans un instant.',
          title: _refused ? 'Le serveur a refusé la mesure' : 'Envoi impossible',
          tone: _refused ? Tone.warn : Tone.bad,
        ),
        const SizedBox(height: 16),
        if (_refused) ...[
          PillAction('Reprendre la mesure', icon: Icons.play_arrow_rounded, orange: true, onPressed: _resume),
          const SizedBox(height: 12),
          OutlinedButton.icon(onPressed: () => Navigator.pop(context), icon: const Icon(Icons.close_rounded),
              label: const Text('Abandonner et revenir aux visites')),
        ] else ...[
          PillAction('Réessayer l\'envoi', icon: Icons.refresh_rounded, onPressed: _upload),
          const SizedBox(height: 12),
          OutlinedButton.icon(onPressed: _resume, icon: const Icon(Icons.edit_rounded), label: const Text('Revenir à la mesure')),
        ],
        const SizedBox(height: 10),
        Text('Les photos et mesures déjà prises sont gardées tant que l\'application reste ouverte.',
            textAlign: TextAlign.center, style: caption(context, size: 12)),
      ];
}

class _Spinner extends StatelessWidget {
  const _Spinner();
  @override
  Widget build(BuildContext context) => const SizedBox(width: 34, height: 34, child: CircularProgressIndicator(strokeWidth: 3, color: Colors.white));
}

/// GH-27NS-YVQ5 in rounded boxes, easy to read aloud over the phone.
class _CodeBoxes extends StatelessWidget {
  const _CodeBoxes(this.code);
  final String code;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return SelectionArea(
      child: Wrap(spacing: 3, runSpacing: 6, children: [
        for (final ch in code.split(''))
          ch == '-'
              ? SizedBox(width: 10, height: 42, child: Center(child: Container(width: 8, height: 3,
                  decoration: BoxDecoration(color: c.ink3, borderRadius: BorderRadius.circular(2)))))
              : Container(
                  width: 24, height: 42,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(color: c.limeSoft, borderRadius: BorderRadius.circular(10)),
                  child: Text(ch, style: headline(context, 18, color: c.forest)),
                ),
      ]),
    );
  }
}
