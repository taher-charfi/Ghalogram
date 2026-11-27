import 'package:flutter/material.dart';

import '../api.dart';
import '../session/route_planner.dart';
import '../theme.dart';

/// Wand steps of contract §10.4 (`status.step`), as the operator reads them.
const stepLabel = {
  'wait_section': 'Prête pour le tronçon',
  'walking': 'Marche en cours',
  'wait_sweep': 'Arrêt : balayage à lancer',
  'sweeping': 'Balayage en cours',
  'done': 'Parcours terminé',
};

/// What the operator must do now, for each wand step.
const stepInstruction = {
  'wait_section': 'Placez-vous au premier arbre du tronçon, puis faites un appui long sur le bouton pour commencer.',
  'walking': 'Cliquez quand un tronc passe devant la caméra. Appui long au dernier arbre pour finir le tronçon.',
  'wait_sweep': 'Tête de la canne à 30–50 cm de la partie tirée, puis un clic pour commencer le balayage.',
  'sweeping': 'Balayez toute la partie, puis un clic pour finir.',
  'done': 'Tous les tronçons sont faits : terminez la mesure pour l\'envoyer.',
};

/// "Rang R5 (arbres T3 → T12) · marchez dans l'allée 5 · caméra à gauche" for a one-sided section (v1.1),
/// "Marchez dans l'allée 2" for a v1.0 two-sided section. Human numbering (R1, T1) like the orchard plan.
String sectionGuideText(Orchard plan, Map s) {
  final l = sectionLabels(plan, s);
  if (l.side == null) return 'Marchez dans l\'allée ${l.alley} (rangs R${l.row} et R${l.row + 1})';
  return 'Rang R${l.row} (arbres T${l.firstTree} → T${l.lastTree}) · marchez dans l\'allée ${l.alley} · '
      'caméra à ${l.side == 'left' ? 'gauche' : 'droite'}';
}

/// The wand button (contract §10.3); the line matching the current [step] is highlighted.
class ButtonGuide extends StatelessWidget {
  const ButtonGuide({super.key, this.step});
  final String? step;

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final lines = [
      (Icons.touch_app_rounded, 'Appui long', 'commencer ou finir le tronçon', step == 'wait_section'),
      (Icons.ads_click_rounded, 'Clic en marchant', 'un tronc est devant la caméra', step == 'walking'),
      (Icons.center_focus_strong_rounded, 'Après un arrêt', 'clic = commencer le balayage, clic = finir',
          step == 'wait_sweep' || step == 'sweeping'),
    ];
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Bouton de la canne', style: headline(context, 15)),
      const SizedBox(height: 8),
      for (final (icon, title, text, on) in lines)
        AnimatedContainer(
          duration: const Duration(milliseconds: 250),
          margin: const EdgeInsets.only(bottom: 6),
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(
            color: on ? c.orange.withValues(alpha: .14) : Colors.transparent,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: on ? c.orange : c.line),
          ),
          child: Row(children: [
            Icon(icon, size: 20, color: on ? c.orangeDeep : c.green),
            const SizedBox(width: 10),
            Expanded(
              child: Text.rich(TextSpan(children: [
                TextSpan(text: '$title : ', style: headline(context, 13.5, color: on ? c.orangeDeep : null)),
                TextSpan(text: text, style: body(context, size: 13.5)),
              ])),
            ),
          ]),
        ),
    ]);
  }
}
