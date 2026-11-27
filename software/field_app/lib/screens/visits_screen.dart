import 'package:flutter/material.dart';

import '../api.dart';
import '../app_state.dart';
import '../theme.dart';
import '../widgets/orchard_map.dart';
import '../widgets/ui.dart';
import '../widgets/wand_panel.dart';
import 'prepare_screen.dart';

/// Home tab: greeting, the wand, and the orchards to measure.
class VisitsScreen extends StatefulWidget {
  const VisitsScreen({super.key});
  @override
  State<VisitsScreen> createState() => _VisitsScreenState();
}

class _VisitsScreenState extends State<VisitsScreen> {
  Future<List<Visit>>? _visits;
  int _filter = 0; // 0 all, 1 today, 2 upcoming

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _visits ??= AppScope.of(context).api.visits();
  }

  Future<void> _refresh() async {
    final f = AppScope.of(context).api.visits();
    setState(() => _visits = f);
    await f.catchError((_) => <Visit>[]);
  }

  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    final c = context.c;
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    return RefreshIndicator(
      color: c.green,
      onRefresh: _refresh,
      child: FutureBuilder<List<Visit>>(
        future: _visits,
        builder: (context, snap) {
          final visits = snap.data ?? const <Visit>[];
          final due = visits.where((v) => !v.scheduledFor.isAfter(today)).toList();
          final later = visits.where((v) => v.scheduledFor.isAfter(today)).toList();
          final shown = switch (_filter) { 1 => due, 2 => later, _ => visits };
          return ListView(padding: EdgeInsets.zero, children: [
            GreenHero(
              padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 14, 20, 24),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  const GhLogo(size: 26, badge: true),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('Bonjour, ${app.firstName}', style: headline(context, 19, color: Colors.white)),
                      Text(dayDate(now), style: caption(context, color: Colors.white.withValues(alpha: .7), size: 12.5)),
                    ]),
                  ),
                  _Avatar(app.firstName),
                ]),
                const SizedBox(height: 22),
                Text.rich(TextSpan(children: [
                  TextSpan(text: due.isEmpty ? 'Aucun verger\n' : '${due.length} verger${due.length > 1 ? 's' : ''}\n',
                      style: headline(context, 28, color: Colors.white)),
                  TextSpan(text: 'à mesurer aujourd\'hui', style: headline(context, 28, color: c.lime, weight: FontWeight.w500)),
                ])),
                const SizedBox(height: 18),
                const WandPanel(),
              ]),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 6, 20, 120),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                SectionTitle('Mes visites',
                    trailing: IconButton(tooltip: 'Actualiser', onPressed: _refresh, icon: Icon(Icons.refresh_rounded, color: c.ink3))),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(children: [
                    for (final (i, label, n) in [(0, 'Toutes', visits.length), (1, 'Aujourd\'hui', due.length), (2, 'À venir', later.length)])
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: _FilterChip(label: label, count: n, on: _filter == i, onTap: () => setState(() => _filter = i)),
                      ),
                  ]),
                ),
                const SizedBox(height: 16),
                if (snap.connectionState != ConnectionState.done)
                  const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
                else if (snap.hasError)
                  Notice(snap.error.toString(), title: 'Visites indisponibles', tone: Tone.bad,
                      action: TextButton(onPressed: _refresh, child: const Text('Réessayer')))
                else if (shown.isEmpty)
                  SoftCard(
                    padding: const EdgeInsets.symmetric(vertical: 34, horizontal: 20),
                    child: Column(children: [
                      const IconBubble(Icons.event_available_rounded, size: 56),
                      const SizedBox(height: 14),
                      Text('Aucune visite ici', style: headline(context, 17)),
                      const SizedBox(height: 4),
                      Text('Les vergers qui vous sont attribués apparaîtront ici.', textAlign: TextAlign.center, style: body(context)),
                    ]),
                  )
                else
                  for (var i = 0; i < shown.length; i++)
                    Reveal(delay: i, child: Padding(padding: const EdgeInsets.only(bottom: 14), child: _VisitCard(shown[i], onDone: _refresh))),
              ]),
            ),
          ]);
        },
      ),
    );
  }
}

class _Avatar extends StatelessWidget {
  const _Avatar(this.name);
  final String name;
  @override
  Widget build(BuildContext context) => Container(
        width: 44, height: 44,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          gradient: LinearGradient(colors: [context.c.orange, context.c.orangeDeep]),
          border: Border.all(color: Colors.white.withValues(alpha: .7), width: 2),
        ),
        child: Text(name.isEmpty ? '?' : name.characters.first.toUpperCase(),
            style: headline(context, 17, color: Colors.white)),
      );
}

class _FilterChip extends StatelessWidget {
  const _FilterChip({required this.label, required this.count, required this.on, required this.onTap});
  final String label;
  final int count;
  final bool on;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Pressable(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 220),
        padding: const EdgeInsets.fromLTRB(16, 9, 9, 9),
        decoration: BoxDecoration(
          color: on ? c.forest : c.surface,
          borderRadius: BorderRadius.circular(99),
          boxShadow: on ? [BoxShadow(color: c.forest.withValues(alpha: .25), blurRadius: 14, offset: const Offset(0, 6))] : null,
        ),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          Text(label, style: TextStyle(fontFamily: font, fontSize: 14, fontWeight: FontWeight.w600, color: on ? Colors.white : c.ink2)),
          const SizedBox(width: 8),
          Container(
            constraints: const BoxConstraints(minWidth: 24),
            padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
            decoration: BoxDecoration(color: on ? c.lime : c.surface2, borderRadius: BorderRadius.circular(99)),
            child: Text('$count', textAlign: TextAlign.center,
                style: TextStyle(fontFamily: font, fontSize: 12, fontWeight: FontWeight.w600, color: on ? c.forest : c.ink3)),
          ),
        ]),
      ),
    );
  }
}

class _VisitCard extends StatelessWidget {
  const _VisitCard(this.v, {required this.onDone});
  final Visit v;
  final VoidCallback onDone;

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final o = v.orchard;
    final (tone, status, icon) = !v.consent
        ? (Tone.warn, 'Accord manquant', Icons.error_outline_rounded)
        : v.status == 'in_progress'
            ? (Tone.orange, 'En cours', Icons.timelapse_rounded)
            : v.scheduledFor.isAfter(DateTime.now())
                ? (Tone.neutral, 'Planifiée', Icons.event_rounded)
                : (Tone.ok, 'Prête', Icons.check_circle_rounded);
    Future<void> open() async {
      await Navigator.push(context, MaterialPageRoute(builder: (_) => PrepareScreen(visit: v)));
      onDone();
    }

    return SoftCard(
      onTap: open,
      padding: const EdgeInsets.all(12),
      child: Row(children: [
        Stack(children: [
          OrchardThumb(seed: o.code, size: 84),
          Positioned(
            left: 6, top: 6,
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
              decoration: BoxDecoration(color: Colors.white.withValues(alpha: .9), borderRadius: BorderRadius.circular(99)),
              child: Text(shortDate(v.scheduledFor), style: TextStyle(fontFamily: font, fontSize: 10.5, fontWeight: FontWeight.w600, color: c.forest)),
            ),
          ),
        ]),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(o.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: headline(context, 16)),
            const SizedBox(height: 2),
            Row(children: [
              Icon(Icons.place_rounded, size: 14, color: c.ink3),
              const SizedBox(width: 3),
              Flexible(child: Text([if (o.village.isNotEmpty) o.village, o.variety].join(' · '), maxLines: 1, overflow: TextOverflow.ellipsis,
                  style: caption(context, size: 12.5))),
            ]),
            const SizedBox(height: 2),
            Text('${o.trees} arbres${o.areaHa != null ? ' · ${dec(o.areaHa!, 2)} ha' : ''}', maxLines: 1,
                overflow: TextOverflow.ellipsis, style: caption(context, color: c.ink2, size: 12)),
            const SizedBox(height: 9),
            Wrap(spacing: 6, runSpacing: 6, children: [
              Chip2(status, tone: tone, icon: icon),
              if (v.period != 'any') Chip2(v.period == 'morning' ? 'Matin' : 'Après-midi', icon: Icons.schedule_rounded),
              if (!o.layoutVerified) const Chip2('Plan à vérifier', tone: Tone.orange, icon: Icons.crop_free_rounded),
            ]),
          ]),
        ),
        const SizedBox(width: 6),
        ArrowButton(size: 40, onTap: open),
      ]),
    );
  }
}
