import 'package:flutter/material.dart';

import '../app_state.dart';
import '../theme.dart';
import '../widgets/ui.dart';

Future<void> showSettings(BuildContext context) => showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (_) => const _SettingsSheet(),
    );

class _SettingsSheet extends StatefulWidget {
  const _SettingsSheet();
  @override
  State<_SettingsSheet> createState() => _SettingsSheetState();
}

class _SettingsSheetState extends State<_SettingsSheet> {
  late final _server = TextEditingController(text: AppScope.of(context).server);

  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    return SafeArea(
      child: Padding(
        padding: EdgeInsets.fromLTRB(22, 0, 22, 20 + MediaQuery.of(context).viewInsets.bottom),
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Réglages', style: headline(context, 22)),
          const SizedBox(height: 4),
          Text('Adresse du serveur Ghalogram. Sur le terrain, celle fournie par l\'équipe.', style: body(context)),
          const SizedBox(height: 18),
          TextField(controller: _server, keyboardType: TextInputType.url,
              decoration: const InputDecoration(labelText: 'Adresse du serveur', prefixIcon: Icon(Icons.dns_rounded))),
          const SizedBox(height: 22),
          PillAction('Enregistrer', icon: Icons.check_rounded, onPressed: () async {
            await app.setServer(_server.text);
            if (context.mounted) Navigator.pop(context);
          }),
        ]),
      ),
    );
  }
}
