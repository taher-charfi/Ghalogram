import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../theme.dart';
import 'profile_screen.dart';
import 'visits_screen.dart';
import 'wand_screen.dart';

/// Signed-in shell: three tabs under a floating pill navigation bar.
class HomeShell extends StatefulWidget {
  const HomeShell({super.key});
  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;
  final _built = <int>{0}; // tabs are built the first time they are opened

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Scaffold(
      extendBody: true,
      body: IndexedStack(index: _tab, children: [
        const VisitsScreen(),
        _built.contains(1) ? const WandScreen(embedded: true) : const SizedBox(),
        _built.contains(2) ? const ProfileScreen() : const SizedBox(),
      ]),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(40, 0, 40, 14),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(99),
          child: BackdropFilter(
            filter: ui.ImageFilter.blur(sigmaX: 16, sigmaY: 16),
            child: Container(
              height: 68,
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: c.surface.withValues(alpha: .86),
                borderRadius: BorderRadius.circular(99),
                border: Border.all(color: c.line),
                boxShadow: c.soft,
              ),
              child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                for (final (i, icon, label) in [
                  (0, Icons.home_rounded, 'Visites'),
                  (1, Icons.sensors_rounded, 'Canne'),
                  (2, Icons.person_rounded, 'Profil'),
                ])
                  Expanded(
                    flex: _tab == i ? 5 : 3,
                    child: GestureDetector(
                      behavior: HitTestBehavior.opaque,
                      onTap: () => setState(() {
                        _tab = i;
                        _built.add(i);
                      }),
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 260),
                        curve: Curves.easeOutCubic,
                        decoration: BoxDecoration(
                          gradient: _tab == i ? LinearGradient(colors: [c.leaf, c.green]) : null,
                          borderRadius: BorderRadius.circular(99),
                        ),
                        child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                          Icon(icon, color: _tab == i ? Colors.white : c.ink3, size: 23),
                          if (_tab == i) ...[
                            const SizedBox(width: 6),
                            Flexible(child: Text(label, maxLines: 1, overflow: TextOverflow.clip,
                                style: const TextStyle(fontFamily: font, fontSize: 13.5, fontWeight: FontWeight.w600, color: Colors.white))),
                          ],
                        ]),
                      ),
                    ),
                  ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}
