import 'package:flutter/material.dart';

import '../app_state.dart';
import '../screens/wand_screen.dart';
import '../theme.dart';
import '../wand/ble_wand.dart';
import '../wand/wand_link.dart';
import 'section_guide.dart';
import 'ui.dart';

String signalLabel(int? rssi) => rssi == null
    ? '—'
    : rssi > -60
        ? 'Fort'
        : rssi > -75
            ? 'Bon'
            : 'Faible';

/// "Marche en cours · tronçon 3 · 4 arbres" from a v1.1 status (contract §10.4); null for a v1.0 wand.
/// The section number is the route's section_id + 1.
String? wandStepText(Map<String, dynamic>? status) {
  final step = status?['step'] as String?;
  if (step == null) return null;
  final sid = (status!['section_id'] as num?)?.toInt();
  final n = (status['trees_in_section'] as num?)?.toInt();
  return [
    stepLabel[step] ?? step,
    if (sid != null) 'tronçon ${sid + 1}',
    if (sid != null && n != null) '$n arbre${n > 1 ? 's' : ''}',
  ].join(' · ');
}

(Tone, String) wandStateLabel(WandState s) => switch (s) {
      WandState.connected => (Tone.ok, 'Connectée'),
      WandState.connecting => (Tone.warn, 'Connexion…'),
      WandState.lost => (Tone.bad, 'Liaison perdue'),
      WandState.disconnected => (Tone.neutral, 'Hors ligne'),
    };

/// The paired wand, shown on the green header as a glass card (or as a white card with [onLight]).
class WandPanel extends StatelessWidget {
  const WandPanel({super.key, this.onLight = false});
  final bool onLight;

  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    final w = app.wand;
    final fg = onLight ? context.c.ink : Colors.white;
    final sub = onLight ? context.c.ink3 : Colors.white.withValues(alpha: .72);

    Widget frame(Widget child) => onLight
        ? SoftCard(onTap: () => openWandScreen(context), padding: const EdgeInsets.all(16), child: child)
        : Pressable(onTap: () => openWandScreen(context), child: Glass(padding: const EdgeInsets.all(14), child: child));

    Widget head(String title, String subtitle, Widget trailing, {bool lit = false, IconData icon = Icons.sensors_rounded}) => Row(children: [
          _WandIcon(lit: lit, onLight: onLight, icon: icon),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: headline(context, 16, color: fg)),
              const SizedBox(height: 1),
              Text(subtitle, maxLines: 1, overflow: TextOverflow.ellipsis, style: caption(context, color: sub, size: 12.5)),
            ]),
          ),
          trailing,
        ]);

    if (app.source == MeasureSource.camera) {
      return frame(head('Photo par arbre', 'Caméra du téléphone · analyse par le serveur',
          Chip2('Prête', tone: onLight ? Tone.ok : Tone.glass, icon: Icons.photo_camera_rounded), lit: true, icon: Icons.photo_camera_rounded));
    }
    if (!bleSupported) {
      return frame(head('Canne de mesure', 'Bluetooth disponible sur Android et iOS', Icon(Icons.chevron_right_rounded, color: sub)));
    }
    if (w == null) {
      return frame(head('Aucune canne associée', 'Associez la canne avant la première mesure',
          Chip2('Associer', tone: onLight ? Tone.ok : Tone.glass, icon: Icons.add_rounded)));
    }

    final st = w.state;
    final (tone, text) = wandStateLabel(st);
    final batt = (w.lastStatus?['battery_pct'] as num?)?.round();
    return frame(Column(children: [
      head(w.name, w.connected ? 'Prête à mesurer' : 'Touchez pour reconnecter',
          Chip2(text, tone: onLight ? tone : Tone.glass, dot: true), lit: w.connected),
      if (w.connected) ...[
        const SizedBox(height: 14),
        Row(children: [
          Expanded(child: _Metric(Icons.battery_5_bar_rounded, batt == null ? '—' : '$batt %', 'Batterie', onLight: onLight,
              warn: batt != null && batt < 30)),
          Expanded(child: _Metric(Icons.network_cell_rounded, signalLabel(w.rssi), 'Signal', onLight: onLight)),
          Expanded(child: _Metric(Icons.memory_rounded, w.firmware.isEmpty ? '—' : 'v${w.firmware}', 'Logiciel', onLight: onLight)),
        ]),
        if (wandStepText(w.lastStatus) case final step?) ...[
          const SizedBox(height: 10),
          Row(children: [
            Icon(Icons.directions_walk_rounded, size: 18, color: onLight ? context.c.green : context.c.lime),
            const SizedBox(width: 6),
            Expanded(child: Text(step, maxLines: 1, overflow: TextOverflow.ellipsis, style: caption(context, color: sub, size: 12.5))),
          ]),
        ],
      ],
    ]));
  }
}

class _Metric extends StatelessWidget {
  const _Metric(this.icon, this.value, this.label, {required this.onLight, this.warn = false});
  final IconData icon;
  final String value, label;
  final bool onLight, warn;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final fg = warn ? c.orange : onLight ? c.ink : Colors.white;
    return Row(children: [
      Icon(icon, size: 18, color: warn ? c.orange : onLight ? c.green : c.lime),
      const SizedBox(width: 6),
      Flexible(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(value, maxLines: 1, overflow: TextOverflow.ellipsis, style: headline(context, 14, color: fg)),
          Text(label, style: caption(context, size: 11, color: onLight ? c.ink3 : Colors.white.withValues(alpha: .65))),
        ]),
      ),
    ]);
  }
}

class _WandIcon extends StatelessWidget {
  const _WandIcon({required this.lit, required this.onLight, this.icon = Icons.sensors_rounded});
  final bool lit, onLight;
  final IconData icon;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Container(
      width: 46, height: 46,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: lit ? LinearGradient(colors: [c.lime, c.leaf]) : null,
        color: lit ? null : (onLight ? c.surface2 : Colors.white.withValues(alpha: .16)),
      ),
      child: Icon(icon, color: lit ? Colors.white : (onLight ? c.ink3 : Colors.white70), size: 24),
    );
  }
}
