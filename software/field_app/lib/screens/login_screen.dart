import 'package:flutter/material.dart';

import '../api.dart';
import '../app_state.dart';
import '../theme.dart';
import '../widgets/ui.dart';
import 'settings_sheet.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false, _hide = true;
  String? _error;

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await AppScope.of(context).login(_email.text, _password.text);
    } on ApiException catch (e) {
      setState(() => _error = e.status == 401 ? 'E-mail ou mot de passe incorrect.' : e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Scaffold(
      backgroundColor: c.heroTop,
      body: Container(
        decoration: BoxDecoration(gradient: c.hero),
        child: Stack(children: [
          Positioned.fill(child: CustomPaint(painter: OrchardPattern(c.lime, opacity: .2))),
          SafeArea(
            bottom: false,
            child: LayoutBuilder(
              builder: (context, box) => SingleChildScrollView(
                child: ConstrainedBox(
                  constraints: BoxConstraints(minHeight: box.maxHeight),
                  child: Column(mainAxisAlignment: MainAxisAlignment.spaceBetween, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(24, 8, 12, 0),
                      child: Row(children: [
                        const Spacer(),
                        IconButton(tooltip: 'Réglages', onPressed: () => showSettings(context),
                            icon: const Icon(Icons.tune_rounded, color: Colors.white)),
                      ]),
                    ),
                    Reveal(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(28, 6, 28, 34),
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          const GhLogo(size: 46, badge: true),
                          const SizedBox(height: 26),
                          Text.rich(TextSpan(children: [
                            TextSpan(text: 'Mesurez la récolte\n', style: headline(context, 30, color: Colors.white, weight: FontWeight.w400)),
                            TextSpan(text: 'avant de vendre.', style: headline(context, 30, color: c.lime)),
                          ])),
                          const SizedBox(height: 12),
                          Text('La canne compte les fruits, le serveur scelle le rapport. Un chiffre juste pour le producteur et l\'acheteur.',
                              style: body(context, size: 14.5, color: Colors.white.withValues(alpha: .78))),
                          const SizedBox(height: 22),
                          const Wrap(spacing: 8, runSpacing: 8, children: [
                            Chip2('Marche guidée', tone: Tone.glass, icon: Icons.directions_walk_rounded),
                            Chip2('Arrêts au hasard', tone: Tone.glass, icon: Icons.shuffle_rounded),
                            Chip2('Rapport scellé', tone: Tone.glass, icon: Icons.verified_rounded),
                          ]),
                        ]),
                      ),
                    ),
                    Container(
                      decoration: BoxDecoration(color: c.surface, borderRadius: const BorderRadius.vertical(top: Radius.circular(36))),
                      padding: EdgeInsets.fromLTRB(24, 28, 24, 24 + MediaQuery.of(context).padding.bottom),
                      child: AutofillGroup(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                          Text('Connexion', style: headline(context, 24)),
                          const SizedBox(height: 4),
                          Text('Avec le compte opérateur remis par Ghalogram.', style: body(context)),
                          const SizedBox(height: 22),
                          TextField(
                            key: const Key('email'),
                            controller: _email,
                            keyboardType: TextInputType.emailAddress,
                            autofillHints: const [AutofillHints.username],
                            textInputAction: TextInputAction.next,
                            decoration: const InputDecoration(labelText: 'E-mail', prefixIcon: Icon(Icons.alternate_email_rounded)),
                          ),
                          const SizedBox(height: 12),
                          TextField(
                            key: const Key('password'),
                            controller: _password,
                            obscureText: _hide,
                            autofillHints: const [AutofillHints.password],
                            decoration: InputDecoration(
                              labelText: 'Mot de passe',
                              prefixIcon: const Icon(Icons.lock_outline_rounded),
                              suffixIcon: IconButton(
                                tooltip: _hide ? 'Afficher' : 'Masquer',
                                onPressed: () => setState(() => _hide = !_hide),
                                icon: Icon(_hide ? Icons.visibility_outlined : Icons.visibility_off_outlined, color: c.ink3),
                              ),
                            ),
                            onSubmitted: (_) => _submit(),
                          ),
                          AnimatedSize(
                            duration: const Duration(milliseconds: 200),
                            child: _error == null
                                ? const SizedBox(width: double.infinity)
                                : Padding(padding: const EdgeInsets.only(top: 12), child: Notice(_error!, tone: Tone.bad)),
                          ),
                          const SizedBox(height: 22),
                          PillAction('Se connecter', onPressed: _submit, busy: _busy),
                          const SizedBox(height: 16),
                          Center(child: Text('Serveur : ${AppScope.of(context).server}', style: caption(context))),
                        ]),
                      ),
                    ),
                  ]),
                ),
              ),
            ),
          ),
        ]),
      ),
    );
  }
}
