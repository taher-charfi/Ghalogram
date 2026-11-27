import 'package:flutter/material.dart';

import '../app_state.dart';
import '../theme.dart';
import '../widgets/ui.dart';
import 'settings_sheet.dart';

/// Profile tab: who is signed in, server, and sign out.
class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    final c = context.c;
    final name = app.user?['full_name'] as String? ?? '';
    final email = app.user?['email'] as String? ?? '';
    return ListView(padding: EdgeInsets.zero, children: [
      GreenHero(
        padding: EdgeInsets.fromLTRB(20, MediaQuery.of(context).padding.top + 26, 20, 30),
        child: Column(children: [
          Container(
            width: 84, height: 84,
            alignment: Alignment.center,
            decoration: BoxDecoration(shape: BoxShape.circle,
                gradient: LinearGradient(colors: [c.orange, c.orangeDeep]),
                border: Border.all(color: Colors.white, width: 3)),
            child: Text(name.isEmpty ? '?' : name.characters.first.toUpperCase(), style: headline(context, 34, color: Colors.white)),
          ),
          const SizedBox(height: 12),
          Text(name, style: headline(context, 21, color: Colors.white)),
          if (email.isNotEmpty) Text(email, style: caption(context, color: Colors.white70, size: 13)),
          const SizedBox(height: 10),
          const Chip2('Opérateur terrain', tone: Tone.glass, icon: Icons.verified_user_rounded),
        ]),
      ),
      Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 120),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SoftCard(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(children: [
              _Row(Icons.dns_rounded, 'Serveur', app.server, onTap: () => showSettings(context)),
              Divider(indent: 70, color: c.line),
              SwitchListTile(
                contentPadding: const EdgeInsets.symmetric(horizontal: 16),
                secondary: const IconBubble(Icons.dark_mode_rounded, size: 40),
                title: Text('Mode sombre', style: headline(context, 14.5)),
                subtitle: Text('Le mode clair reste plus lisible en plein soleil', style: caption(context, size: 12.5)),
                value: app.dark,
                activeThumbColor: Colors.white,
                activeTrackColor: c.green,
                onChanged: app.setDark,
              ),
              Divider(indent: 70, color: c.line),
              const _Row(Icons.shield_rounded, 'Signature des rapports', 'Ed25519 · vérifiable par code'),
              Divider(indent: 70, color: c.line),
              const _Row(Icons.info_rounded, 'Version', 'Ghalogram Terrain 0.2'),
            ]),
          ),
          const SizedBox(height: 18),
          OutlinedButton.icon(
            style: OutlinedButton.styleFrom(foregroundColor: c.bad),
            onPressed: app.logout,
            icon: const Icon(Icons.logout_rounded),
            label: const Text('Se déconnecter'),
          ),
        ]),
      ),
    ]);
  }
}

class _Row extends StatelessWidget {
  const _Row(this.icon, this.title, this.value, {this.onTap});
  final IconData icon;
  final String title, value;
  final VoidCallback? onTap;
  @override
  Widget build(BuildContext context) => InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          child: Row(children: [
            IconBubble(icon, size: 40),
            const SizedBox(width: 14),
            Expanded(
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(title, style: headline(context, 14.5)),
                Text(value, maxLines: 1, overflow: TextOverflow.ellipsis, style: caption(context, size: 12.5)),
              ]),
            ),
            if (onTap != null) Icon(Icons.chevron_right_rounded, color: context.c.ink3),
          ]),
        ),
      );
}
