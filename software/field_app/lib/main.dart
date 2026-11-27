import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'app_state.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'theme.dart';
import 'widgets/ui.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  final state = AppState()..load();
  runApp(GhalogramFieldApp(state: state));
}

class GhalogramFieldApp extends StatelessWidget {
  const GhalogramFieldApp({super.key, required this.state});
  final AppState state;

  @override
  Widget build(BuildContext context) => ListenableBuilder(listenable: state, builder: (context, _) => AppScope(
        state: state,
        child: MaterialApp(
          title: 'Ghalogram Terrain',
          debugShowCheckedModeBanner: false,
          theme: buildTheme(Brightness.light),
          darkTheme: buildTheme(Brightness.dark),
          themeMode: state.dark ? ThemeMode.dark : ThemeMode.light,
          // on a tablet or a desktop browser, keep the phone layout centred
          builder: (context, child) => _PhoneFrame(child: child!),
          home: const _Home(),
        ),
      ));
}

class _PhoneFrame extends StatelessWidget {
  const _PhoneFrame({required this.child});
  final Widget child;
  static const maxWidth = 480.0;
  @override
  Widget build(BuildContext context) {
    final mq = MediaQuery.of(context);
    if (mq.size.width <= maxWidth + 40) return child;
    final c = context.c;
    return ColoredBox(
      color: Theme.of(context).brightness == Brightness.dark ? const Color(0xFF060C09) : const Color(0xFFDCE8D6),
      child: Center(
        child: Container(
          width: maxWidth,
          margin: const EdgeInsets.symmetric(vertical: 16),
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(color: c.bg, borderRadius: BorderRadius.circular(36), boxShadow: c.soft),
          child: MediaQuery(data: mq.copyWith(size: Size(maxWidth, mq.size.height - 32)), child: child),
        ),
      ),
    );
  }
}

class _Home extends StatelessWidget {
  const _Home();
  @override
  Widget build(BuildContext context) {
    final app = AppScope.of(context);
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 400),
      child: !app.ready
          ? Scaffold(key: const ValueKey('splash'), body: Container(
              decoration: BoxDecoration(gradient: context.c.hero),
              child: const Center(child: GhLogo(size: 56, badge: true))))
          : app.user == null
              ? const LoginScreen(key: ValueKey('login'))
              : const HomeShell(key: ValueKey('home')),
    );
  }
}
