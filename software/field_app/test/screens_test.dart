// Renders every operator screen with the recorded mock session, to review the design.
// Images go to build/screens/ (not committed):  flutter test test/screens_test.dart --update-goldens
@Tags(['screens'])
library;

import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ghalogram_field/api.dart';
import 'package:ghalogram_field/app_state.dart';
import 'package:ghalogram_field/screens/login_screen.dart';
import 'package:ghalogram_field/screens/prepare_screen.dart';
import 'package:ghalogram_field/screens/result_screen.dart';
import 'package:ghalogram_field/screens/home_shell.dart';
import 'package:ghalogram_field/screens/walk_screen.dart';
import 'package:ghalogram_field/session/recorder.dart';
import 'package:ghalogram_field/session/route_planner.dart';
import 'package:ghalogram_field/theme.dart';

import 'support.dart';

Future<void> _loadFonts() async {
  Future<void> load(String family, List<String> files) async {
    final l = FontLoader(family);
    for (final f in files) {
      l.addFont(Future.value(ByteData.sublistView(File(f).readAsBytesSync())));
    }
    await l.load();
  }

  await load('Poppins', [for (final w in ['Regular', 'Medium', 'SemiBold', 'Bold']) 'assets/fonts/Poppins-$w.ttf']);
  final root = Platform.environment['FLUTTER_ROOT'] ?? '${Platform.environment['USERPROFILE']}/flutter';
  final icons = File('$root/bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf');
  if (icons.existsSync()) await load('MaterialIcons', [icons.path]);
}

void main() {
  final fx = loadFixture();
  final plan = fixturePlan(fx);
  final msgs = FakeWand(fx).wandMessages;
  int indexOf(bool Function(Map<String, dynamic>) f, [int nth = 1]) {
    var n = 0;
    for (var i = 0; i < msgs.length; i++) {
      if (f(msgs[i]) && ++n == nth) return i;
    }
    return msgs.length;
  }

  setUpAll(_loadFonts);

  Future<AppState> app(WidgetTester t, Widget home, {double height = 844, Brightness b = Brightness.light, FakeWand? wand}) async {
    t.view.physicalSize = Size(390 * 2.5, height * 2.5);
    t.view.devicePixelRatio = 2.5;
    final state = AppState(gps: FakeGps())
      ..api = FakeApi([
        visit(plan),
        visit(Orchard({...plan.json, 'name': 'Verger Hamza', 'code': 'ORC-NBL-0420', 'trees_declared': 340, 'area_ha': 0.71}),
            id: 'v2', consent: false),
        visit(Orchard({...plan.json, 'name': 'Verger Lotfi', 'village': 'Menzel Bouzelfa', 'variety': 'Thomson navel',
            'code': 'ORC-MBZ-0031'}), id: 'v3', date: '2026-12-17'),
        visit(Orchard({...plan.json, 'name': 'Verger Rym', 'village': 'Menzel Bouzelfa', 'variety': 'Clementine',
            'trees_declared': 180, 'area_ha': 0.39, 'code': 'ORC-MBZ-0044'}), id: 'v4', date: '2026-12-18'),
      ], plan)
      ..user = {'id': 'op-1', 'full_name': 'Amine Trabelsi', 'role': 'operator'}
      ..ready = true;
    if (wand != null) state.attachWand(wand);
    await t.pumpWidget(AppScope(
      state: state,
      child: MaterialApp(debugShowCheckedModeBanner: false, theme: buildTheme(b), darkTheme: buildTheme(b), home: home),
    ));
    return state;
  }

  Future<void> shot(WidgetTester t, String name) async {
    // let images (logo) decode, then settle the entrance animations
    await t.runAsync(() async {
      for (final e in find.byType(Image).evaluate()) {
        await precacheImage((e.widget as Image).image, e);
      }
    });
    await t.pump(const Duration(seconds: 1));
    debugDisableShadows = false; // real soft shadows in the images
    await t.pump();
    await expectLater(find.byType(MaterialApp), matchesGoldenFile('../build/screens/$name.png'));
    debugDisableShadows = true;
  }

  SessionRecorder recorder(AppState s, FakeWand w) => SessionRecorder(
      visit: visit(plan), plan: plan, wand: w, operatorId: 'op-1', gps: s.gps,
      planned: PlannedSession((fx['route'] as List).cast<Map<String, dynamic>>(), fx['seed'] as int));

  Future<void> finish(WidgetTester t) async {
    await t.pumpWidget(const SizedBox());
    await t.pump(const Duration(seconds: 3));
  }

  testWidgets('01 login', (t) async {
    await app(t, const LoginScreen());
    await t.pump();
    await shot(t, '01_login');
  });

  testWidgets('02 visits', (t) async {
    await app(t, const HomeShell(), height: 1180, wand: FakeWand(fx));
    await t.pump();
    await t.pump();
    await shot(t, '02_visits');
    await finish(t);
  });

  testWidgets('03 prepare', (t) async {
    await app(t, PrepareScreen(visit: visit(plan)), height: 1520, wand: FakeWand(fx));
    await t.pump();
    await t.pump();
    await shot(t, '03_prepare');
    await finish(t);
  });

  for (final (name, until, dark) in [
    ('04_walk', indexOf((m) => m['type'] == 'sweep_result', 9) + 12, false),
    ('05_sweep', indexOf((m) => m['type'] == 'sweep_progress', 30), false),
    ('06_sweep_done', indexOf((m) => m['type'] == 'sweep_result', 10) + 1, false),
    ('07_walk_dark', indexOf((m) => m['type'] == 'sweep_result', 14) + 30, true),
  ]) {
    testWidgets(name, (t) async {
      final w = FakeWand(fx, until: until);
      late SessionRecorder rec;
      final s = await app(t, const SizedBox(), height: name.startsWith('04') ? 1180 : 844,
          b: dark ? Brightness.dark : Brightness.light, wand: w);
      rec = recorder(s, w);
      await t.pumpWidget(AppScope(
          state: s,
          child: MaterialApp(debugShowCheckedModeBanner: false,
              theme: buildTheme(dark ? Brightness.dark : Brightness.light), home: WalkScreen(recorder: rec))));
      await t.pump(const Duration(milliseconds: 500));
      await t.pump(Duration(milliseconds: name.contains('walk') ? 2600 : 500));
      await t.pump(const Duration(seconds: 5)); // let the wand warning toast clear
      await shot(t, name);
      await finish(t);
      rec.dispose();
    });
  }

  testWidgets('08 result', (t) async {
    final w = FakeWand(fx, until: msgs.length);
    final s = await app(t, const SizedBox(), height: 1060, wand: w);
    final rec = recorder(s, w);
    await t.runAsync(() async {
      await rec.start();
      await rec.finish();
    });
    await t.pumpWidget(AppScope(
        state: s,
        child: MaterialApp(debugShowCheckedModeBanner: false, theme: buildTheme(Brightness.light), home: ResultScreen(recorder: rec))));
    await t.pump();
    await t.pump();
    await shot(t, '08_result');
    await finish(t);
  });
}
