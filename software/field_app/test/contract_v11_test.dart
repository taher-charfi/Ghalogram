// Contract v1.1 (§10): one-sided route sections, adaptive sampling with route_update, draw sha256-v1,
// v1.1 status fields, and the phone-camera mode on one-sided sections.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ghalogram_field/api.dart';
import 'package:ghalogram_field/app_state.dart';
import 'package:ghalogram_field/screens/walk_screen.dart';
import 'package:ghalogram_field/theme.dart';
import 'package:ghalogram_field/session/recorder.dart';
import 'package:ghalogram_field/session/route_planner.dart';
import 'package:ghalogram_field/session/stop_draw.dart';
import 'package:ghalogram_field/wand/camera_wand.dart';
import 'package:ghalogram_field/wand/wand_link.dart';

import 'support.dart';

/// A regular grid: [rows] rows (lengths from [lengths], else [perRow]), 6 m between rows, 4 m between trees,
/// rows running east, row numbers growing southward (to the right of the walking direction).
Orchard gridPlan({int rows = 24, int perRow = 20, List<int>? lengths, List<List<int>>? zones, bool positions = true}) {
  const lat0 = 36.65, lon0 = 10.59;
  final k = 111320.0, kx = 111320.0 * 0.80258; // cos(36.65°)
  final trees = <Map<String, dynamic>>[];
  for (var r = 0; r < rows; r++) {
    final n = lengths?[r] ?? perRow;
    for (var i = 0; i < n; i++) {
      trees.add({'id': 'R${r + 1}-T${i + 1}', 'row': r, 'idx': i, 'lat': lat0 - r * 6 / k, 'lon': lon0 + i * 4 / kx});
    }
  }
  final zs = zones ?? [[0, rows ~/ 2 - 1], [rows ~/ 2, rows - 1]];
  return Orchard({
    'id': 'o1', 'code': 'ORC-TEST', 'name': 'Test', 'variety': 'Maltaise demi-sanguine', 'species': 'citrus',
    'trees_declared': trees.length, 'lat': lat0, 'lon': lon0,
    'zones': [
      for (var z = 0; z < zs.length; z++)
        {'id': 'ABCD'[z], 'rows': zs[z], 'trees': trees.where((t) => (t['row'] as int) >= zs[z][0] && (t['row'] as int) <= zs[z][1]).length},
    ],
    'tree_positions': positions ? trees : [],
  });
}

void checkRoute(Orchard plan, PlannedSession s) {
  final rowsCount = <int, int>{};
  for (final t in plan.treePositions) {
    rowsCount[t['row'] as int] = (rowsCount[t['row'] as int] ?? 0) + 1;
  }
  final zr = [for (final z in plan.zones) ((z['rows'] as List)[0] as int, (z['rows'] as List)[1] as int)];
  final first = zr.map((z) => z.$1).reduce((a, b) => a < b ? a : b);
  final last = zr.map((z) => z.$2).reduce((a, b) => a > b ? a : b);
  final ranges = <int, List<(int, int)>>{};
  for (var i = 0; i < s.route.length; i++) {
    final r = s.route[i];
    expect(r['section_id'], i);
    final row = r['row_id'] as int, side = r['side'];
    final z = zr[plan.zones.indexWhere((z) => z['id'] == r['zone_id'])];
    expect(row, inInclusiveRange(z.$1, z.$2));
    expect(side, anyOf('left', 'right'));
    expect(r['alley_id'], side == 'left' ? row : row - 1);
    if (row == first) expect(side, 'left');
    if (row == last) expect(side, 'right');
    expect(r['direction'], 1);
    final n = plan.treePositions.isEmpty ? defaultRowTrees : rowsCount[row]!;
    final len = r['trees_expected'] as int, s0 = r['first_tree_idx'] as int;
    expect(len, n < sectionLength ? n : sectionLength);
    expect(s0, inInclusiveRange(0, n - len));
    for (final (a, b) in ranges[row] ?? const <(int, int)>[]) {
      expect(s0 + len <= a || s0 >= b, isTrue, reason: 'overlapping ranges on row $row');
    }
    ranges.putIfAbsent(row, () => []).add((s0, s0 + len));
    expect(r['start']['lat'], isA<double>());
    expect(r['end']['lon'], isA<double>());
  }
}

class FakePhotoApi extends ApiClient {
  FakePhotoApi() : super('http://test');
  var n = 0;
  final _jpeg = base64Encode([0xFF, 0xD8, 0xFF, 0xD9]);
  @override
  Future<PhotoAnalysis> uploadPhoto(Uint8List bytes, {required String sessionId, required String kind,
      required String variety, String face = '', String level = '', int walkCountPart = 0}) async {
    n++;
    // very different trees: 20, 200, 20, 200… so the zone's CV is high
    final walk = n.isEven ? 200 : 20;
    return PhotoAnalysis({
      'photo_id': 'p$n', 'sha256': 'h$n', 'model': 'demo-random-v0', 'annotated_jpeg_b64': _jpeg,
      'analysis': kind == 'tree'
          ? {'walk_count': walk, 'parts': {for (final p in ['alley_low', 'alley_mid', 'alley_high', 'row_low', 'row_mid', 'row_high']) p: walk ~/ 6},
              'diam_hist': {'min_mm': 40, 'bin_mm': 5, 'counts': List.filled(14, 0)}, 'canopy': {'height_m': 3.0, 'width_m': 3.0, 'volume_m3': 14.0},
              'quality': {'blur_ratio': .1, 'speed_mps': 0, 'frames': 1, 'occlusion_est': .3}}
          : {'close_count': walkCountPart + 2, 'diameters_mm': [70, 72], 'ripeness': {'green': 0, 'turning': 0, 'ripe': 2},
              'damage': {'count': 0, 'types': {}}, 'radar': {'flags': 0, 'confirmed': 0, 'radar_only': 0}, 'duration_s': 5.0},
    });
  }
}

/// Wand double driven by the test: messages are pushed one by one, phone messages are recorded.
class ScriptWand implements WandLink {
  final sent = <Map<String, dynamic>>[];
  final _out = StreamController<Map<String, dynamic>>.broadcast(sync: true);
  final _states = StreamController<WandState>.broadcast(sync: true);
  int _seq = 0;
  void push(String type, Map<String, dynamic> body) =>
      _out.add({'v': '1.0', 'type': type, 'session_id': 's', 'seq': _seq++, 't_ms': _seq * 100, ...body});
  @override
  String get name => 'GH-W-0001';
  @override
  String get serial => '0001';
  @override
  String get firmware => '2.0';
  @override
  Map<String, String> get modelVersions => const {};
  @override
  Stream<Map<String, dynamic>> get messages => _out.stream;
  @override
  Stream<WandState> get states => _states.stream;
  @override
  WandState get state => WandState.connected;
  @override
  bool get connected => true;
  @override
  Stream<({int from, int to})> get gaps => const Stream.empty();
  @override
  Map<String, dynamic>? get lastStatus => null;
  @override
  int? get rssi => null;
  @override
  Future<void> connect() async {}
  @override
  Future<void> disconnect() async {}
  @override
  Future<void> send(Map<String, dynamic> m) async => sent.add(m);
  void reconnect() => _states.add(WandState.connected);
}

void main() {
  walkScreenTests();

  group('draw sha256-v1 (contract §10.5)', () {
    for (final (seed, tree, u, part) in [
      (966183841, 0, 0.024301917959219765, 'alley_high'),
      (966183841, 1, 0.5900842593132332, 'row_high'),
      (966183841, 17, 0.539725729640513, 'row_high'),
      (7, 0, 0.18382614969654887, 'alley_mid'),
      (7, 42, 0.6468395886097913, 'alley_low'),
      (0, 0, 0.6811973287628694, 'alley_mid'),
    ]) {
      test('seed $seed tree $tree', () {
        final d = drawUPart(seed, tree);
        expect(d.u, u); // exact, not rounded
        expect('${d.face}_${d.level}', part);
      });
    }

    test('stop decision: unrounded pi_tree and u, method, max_stops', () {
      const policy = {'base_rate': 0.18, 'pi_min': 0.03, 'pi_max': 0.6, 'max_stops': 30};
      // u(966183841, 0) = 0.0243 < pi_min: always drawn
      final s = drawStop(policy, 966183841, 0, 100, [100], 0)!;
      expect(s['draw_u'], 0.024301917959219765);
      expect(s['pi_tree'], 0.18);
      expect(s['pi_part'], 1 / 6);
      expect(s['draw_method'], 'sha256-v1');
      expect(s['part'], {'face': 'alley', 'level': 'high'});
      expect(drawStop(policy, 966183841, 0, 100, [100], 30), isNull);
      // u(7, 0) = 0.1838 > 0.18 at the mean, drawn when the tree has more fruit than the mean
      expect(drawStop(policy, 7, 0, 100, [100, 100], 0), isNull);
      expect(drawStop(policy, 7, 0, 300, [100, 300], 0)!['pi_tree'], 0.18 * 300 / 200);
    });
  });

  group('route planner v1.1', () {
    test('6 sections per zone, reserves at positions 1 and 4, 4 core sections', () {
      final plan = gridPlan();
      final s = planSession(plan, seed: 3);
      checkRoute(plan, s);
      expect(s.route.length, 12);
      expect([for (final r in s.route) r['reserve']], [false, true, false, false, true, false, false, true, false, false, true, false]);
      expect(s.coreRoute.length, 8);
      expect(s.treesExpected, 80);
      // 12 rows per zone: first / last row of the orchard left out, 6 distinct rows
      for (final z in ['A', 'B']) {
        final rows = [for (final r in s.route) if (r['zone_id'] == z) r['row_id'] as int];
        expect(rows.toSet().length, 6);
        expect(rows, isNot(contains(0)));
        expect(rows, isNot(contains(23)));
        expect(rows, orderedEquals([...rows]..sort()));
      }
    });

    test('systematic rows: one row per sixth of the zone', () {
      final plan = gridPlan(rows: 26, zones: [[0, 25]]); // 24 candidate rows, step 4
      for (var seed = 0; seed < 30; seed++) {
        final rows = [for (final r in planSession(plan, seed: seed).route) r['row_id'] as int];
        expect(rows.length, 6);
        for (var i = 1; i < 6; i++) {
          expect(rows[i] - rows[i - 1], 4);
        }
        expect(rows.first, inInclusiveRange(1, 4));
      }
    });

    test('constraints hold for many seeds, small zones and irregular rows', () {
      final plans = [
        gridPlan(),
        gridPlan(rows: 15, zones: [[0, 5], [6, 11], [12, 14]]), // zone C: 3 rows only
        gridPlan(rows: 8, lengths: [7, 12, 25, 30, 18, 9, 22, 40], zones: [[0, 3], [4, 7]]),
        gridPlan(rows: 3, perRow: 12, zones: [[0, 2]]),
        gridPlan(rows: 2, perRow: 35, zones: [[0, 1]]),
      ];
      for (final p in plans) {
        for (var seed = 0; seed < 40; seed++) {
          checkRoute(p, planSession(p, seed: seed));
        }
      }
    });

    test('rows reused without overlap, a short row is not reused', () {
      // 2 rows of 35 trees: 3 uses each, three ranges of 10 trees per row
      final p = gridPlan(rows: 2, perRow: 35, zones: [[0, 1]]);
      final s = planSession(p, seed: 1);
      expect(s.route.length, 6);
      expect(s.route.where((r) => r['row_id'] == 0).every((r) => r['side'] == 'left'), isTrue);
      expect(s.route.where((r) => r['row_id'] == 1).every((r) => r['side'] == 'right'), isTrue);
      // 3 rows of 12 trees: each row holds a single range of 10 trees, the second use is skipped
      final q = gridPlan(rows: 3, perRow: 12, zones: [[0, 2]]);
      final t = planSession(q, seed: 1);
      expect(t.route.length, 3);
      expect(t.route.map((r) => r['row_id']), [0, 1, 2]);
    });

    test('walker positions: mid-alley with a facing row, half a spacing outside the edge rows', () {
      final p = gridPlan(rows: 2, perRow: 35, zones: [[0, 1]]);
      final s = planSession(p, seed: 1);
      double latOf(int row) => 36.65 - row * 6 / 111320.0;
      for (final r in s.route) {
        // facing row present on both sides here: the walker is between rows 0 and 1
        if (r['side'] == 'left') expect(r['start']['lat'] as double, closeTo((latOf(0) + latOf(1)) / 2, 1e-7));
      }
      final edge = gridPlan(rows: 3, perRow: 12, zones: [[0, 2]]);
      final e = planSession(edge, seed: 1).route;
      final r2 = e.firstWhere((r) => r['row_id'] == 2); // last row, camera right, alley 1: between rows 1 and 2
      expect(r2['start']['lat'] as double, closeTo((latOf(1) + latOf(2)) / 2, 1e-7));
      final single = gridPlan(rows: 1, perRow: 30, zones: [[0, 0]]);
      final r0 = planSession(single, seed: 2).route.first;
      expect(r0['side'], 'left');
      expect(r0['start']['lat'] as double, closeTo(latOf(0) - 3 / 111320.0, 1e-7)); // 3 m on the right of the row
    });

    test('orchard without tree positions and reproducible draw', () {
      final p = gridPlan(positions: false);
      final s = planSession(p, seed: 9);
      expect(s.route.length, 12);
      checkRoute(p, s);
      expect(jsonEncode(planSession(p, seed: 9).route), jsonEncode(s.route));
      final variants = {for (var k = 10; k < 16; k++) jsonEncode(planSession(gridPlan(), seed: k).route)};
      expect(variants.length, greaterThan(1));
    });
  });

  group('recorder v1.1', () {
    Future<(SessionRecorder, ScriptWand, PlannedSession)> start(Orchard plan) async {
      final w = ScriptWand();
      final planned = planSession(plan, seed: 4);
      final rec = SessionRecorder(visit: visit(plan), plan: plan, wand: w, operatorId: 'op', planned: planned);
      await rec.start();
      return (rec, w, planned);
    }

    var treeId = 0;
    void walkSection(ScriptWand w, Map<String, dynamic> s, int Function(int k) count, {int? upTo}) {
      for (var k = 0; k < (upTo ?? s['trees_expected'] as int); k++) {
        w.push('tree_observed', {'tree_id': treeId++, 'row_id': s['row_id'], 'section_id': s['section_id'], 'side': s['side'],
            'tree_idx': (s['first_tree_idx'] as int) + k, 'walk_count': count(k),
            'gps': {'lat': 0.0, 'lon': 0.0, 'acc_m': 3.0}});
      }
    }

    test('only core sections count; heterogeneous zone activates its reserves with a logged route_update', () async {
      final plan = gridPlan();
      final (rec, w, planned) = await start(plan);
      expect(rec.treesExpected, 80);
      expect(rec.activeRoute.length, 8);
      final notices = <String>[];
      rec.notices.listen(notices.add);

      final coresA = planned.coreRoute.where((r) => r['zone_id'] == 'A').toList();
      for (final s in coresA.take(3)) {
        walkSection(w, s, (k) => k.isEven ? 20 : 200);
      }
      expect(w.sent.where((m) => m['type'] == 'route_update'), isEmpty);
      walkSection(w, coresA[3], (k) => k.isEven ? 20 : 200);
      await Future<void>.delayed(Duration.zero);
      final upd = w.sent.where((m) => m['type'] == 'route_update').toList();
      expect(upd.length, 1);
      final reservesA = [for (final r in planned.route) if (r['zone_id'] == 'A' && r['reserve'] == true) r['section_id']];
      expect(upd.single['activate'], reservesA);
      expect(upd.single['zone_id'], 'A');
      expect(upd.single['reason'], 'heterogeneity');
      expect(upd.single['threshold'], 0.35);
      final cv = SessionRecorder.coefficientOfVariation([for (var i = 0; i < 40; i++) i.isEven ? 20.0 : 200.0]);
      expect(upd.single['cv'], cv);
      expect(cv, greaterThan(0.35));
      expect(rec.log.where((m) => m['type'] == 'route_update' && m['from'] == 'phone').length, 1);
      expect(rec.activated, reservesA);
      expect(rec.treesExpected, 100);
      expect(rec.activeRoute.map((r) => r['section_id']).toList().sublist(8), reservesA);
      expect(notices, ['Arbres très différents dans la zone A : 2 tronçons de plus']);

      // zone B is even: no activation; the reserves of A are walked last
      for (final s in planned.coreRoute.where((r) => r['zone_id'] == 'B')) {
        walkSection(w, s, (k) => 100 + k % 3);
      }
      expect(w.sent.where((m) => m['type'] == 'route_update').length, 1);
      expect(rec.adaptiveDecisions.map((d) => d['zone_id']), ['A', 'B']);
      expect(rec.walkFinished, isFalse);
      for (final id in reservesA) {
        walkSection(w, rec.sectionInfo(id as int)!, (k) => 50);
      }
      expect(rec.walkFinished, isTrue);
      expect(rec.progress, 1.0);

      // a reconnection repeats session_start and the activation
      w.sent.clear();
      w.reconnect();
      expect(w.sent.map((m) => m['type']), ['session_start', 'route_update']);
      rec.dispose();
    });

    test('a section ended early (long press) closes it; tree_idx matches the plan; status fields kept', () async {
      final plan = gridPlan();
      final (rec, w, planned) = await start(plan);
      final coresA = planned.coreRoute.where((r) => r['zone_id'] == 'A').toList();
      walkSection(w, coresA[0], (k) => 30, upTo: 4);
      final t = rec.trees.values.last;
      final pi = rec.treeToPlanIndex[t['tree_id']]!;
      expect(plan.treePositions[pi]['row'], coresA[0]['row_id']);
      expect(plan.treePositions[pi]['idx'], (coresA[0]['first_tree_idx'] as int) + 3);
      expect(rec.guideSection!['section_id'], coresA[0]['section_id']);
      w.push('status', {'battery_pct': 80, 'mode': 'walk', 'step': 'wait_section', 'section_id': null, 'trees_in_section': 4, 'warnings': ['tree_skipped']});
      expect(rec.wandStep, 'wait_section');
      expect(rec.treesInSection, 4);
      expect(rec.sectionClosed(coresA[0]['section_id'] as int), isTrue);
      expect(rec.guideSection!['section_id'], coresA[1]['section_id']);
      w.push('status', {'battery_pct': 80, 'mode': 'walk', 'step': 'walking', 'section_id': coresA[1]['section_id'], 'trees_in_section': 0});
      expect(rec.wandSection, coresA[1]['section_id']);
      expect(rec.guideSection!['section_id'], coresA[1]['section_id']);
      rec.dispose();
    });

    test('last core section ended by a long press: evaluated at the next status, idle mode is normal', () async {
      final plan = gridPlan();
      final (rec, w, planned) = await start(plan);
      final coresA = planned.coreRoute.where((r) => r['zone_id'] == 'A').toList();
      for (final s in coresA.take(3)) {
        walkSection(w, s, (k) => k.isEven ? 20 : 200);
      }
      walkSection(w, coresA[3], (k) => k.isEven ? 20 : 200, upTo: 6); // ended early
      Map<String, dynamic> idle() =>
          {'battery_pct': 80, 'mode': 'idle', 'step': 'wait_section', 'section_id': null, 'trees_in_section': 0, 'warnings': []};
      w.push('status', idle());
      expect(w.sent.where((m) => m['type'] == 'route_update'), isEmpty);
      w.push('status', idle());
      expect(w.sent.where((m) => m['type'] == 'route_update').length, 1);
      // a status with our session id never re-sends session_start, whatever the mode
      expect(w.sent.where((m) => m['type'] == 'session_start').length, 1);
      rec.dispose();
    });

    test('a v1.0 route (no reserves) behaves as before', () async {
      final fx = loadFixture();
      final plan = fixturePlan(fx);
      final w = FakeWand(fx, until: 100000);
      final rec = SessionRecorder(visit: visit(plan), plan: plan, wand: w, operatorId: 'op',
          planned: PlannedSession((fx['route'] as List).cast<Map<String, dynamic>>(), fx['seed'] as int));
      await rec.start();
      expect(rec.treesExpected, 120);
      expect(w.sent.where((m) => m['type'] == 'route_update'), isEmpty);
      expect(rec.trees, isNotEmpty);
      rec.dispose();
    });
  });

  group('camera mode on one-sided sections', () {
    test('follows row, side and index of each section, draws with sha256-v1, walks activated reserves', () async {
      final plan = gridPlan();
      final api = FakePhotoApi();
      final cam = CameraWand(api: api, plan: plan);
      final planned = planSession(plan, seed: 4);
      final rec = SessionRecorder(visit: visit(plan), plan: plan, wand: cam, operatorId: 'op', planned: planned);
      await rec.start();
      final seen = <(int, int, String)>[];
      final expected = <(int, int, String)>[];
      for (final s in planned.coreRoute.where((r) => r['zone_id'] == 'A')) {
        for (var k = 0; k < (s['trees_expected'] as int); k++) {
          expected.add((s['row_id'] as int, (s['first_tree_idx'] as int) + k, s['side'] as String));
        }
      }
      var trees = 0;
      while (!cam.routeDone && trees < 200) {
        final n = cam.next;
        seen.add((n.row, n.idx, n.side));
        final shot = await cam.captureTree(Uint8List(4));
        trees++;
        await Future<void>.delayed(Duration.zero);
        if (shot.stopDrawn) await cam.captureSweep(Uint8List(4));
        await Future<void>.delayed(Duration.zero);
      }
      expect(seen.sublist(0, expected.length), expected);
      // zone A (20, 200, 20…) is heterogeneous: its 2 reserves were appended and photographed
      expect(rec.activated.length, greaterThanOrEqualTo(2));
      expect(trees, rec.treesExpected);
      final obs = rec.log.where((m) => m['type'] == 'tree_observed').toList();
      expect(obs.every((m) => m['tree_idx'] is int), isTrue);
      final stops = rec.log.where((m) => m['type'] == 'stop_request').toList();
      expect(stops, isNotEmpty);
      for (final s in stops) {
        expect(s['draw_method'], 'sha256-v1');
        expect(s['draw_u'], drawUPart(planned.seed, s['tree_id'] as int).u);
        expect(s['draw_u'] as double, lessThan(s['pi_tree'] as double));
      }
      await rec.finish();
      rec.dispose();
    });
  });
}

/// The walk screen shows the section, the alley, the camera side and the wand step in French.
void walkScreenTests() {
  // the real font (the test font draws every letter as a wide square and overflows rows)
  setUpAll(() async {
    final l = FontLoader('Poppins');
    for (final f in ['Regular', 'Medium', 'SemiBold', 'Bold']) {
      l.addFont(Future.value(ByteData.sublistView(File('assets/fonts/Poppins-$f.ttf').readAsBytesSync())));
    }
    await l.load();
  });

  testWidgets('walk screen: one-sided section guidance and wand step', (t) async {
    t.view.physicalSize = const Size(390 * 2.5, 1600 * 2.5);
    t.view.devicePixelRatio = 2.5;
    final plan = gridPlan();
    final w = ScriptWand();
    final planned = planSession(plan, seed: 4);
    final state = AppState(gps: FakeGps())
      ..api = FakeApi([visit(plan)], plan)
      ..user = {'id': 'op-1', 'full_name': 'Amine Trabelsi', 'role': 'operator'}
      ..ready = true;
    final rec = SessionRecorder(visit: visit(plan), plan: plan, wand: w, operatorId: 'op', planned: planned, gps: state.gps);
    await t.pumpWidget(AppScope(state: state,
        child: MaterialApp(theme: buildTheme(Brightness.light), home: WalkScreen(recorder: rec))));
    await t.pump(const Duration(milliseconds: 500));
    final s0 = planned.coreRoute.first;
    final l = sectionLabels(plan, s0);
    final side = s0['side'] == 'left' ? 'gauche' : 'droite';
    expect(find.textContaining('Tronçon 1 · Rang R${l.row} (arbres T${l.firstTree} → T${l.lastTree}) · '
        'marchez dans l\'allée ${l.alley} · caméra à $side'), findsOneWidget);
    expect(find.text('Tronçon 1 sur 8 · Zone A'), findsOneWidget);
    expect(find.textContaining('Appui long'), findsOneWidget);

    w.push('status', {'battery_pct': 80, 'mode': 'walk', 'step': 'wait_section', 'section_id': null, 'warnings': []});
    await t.pump();
    expect(find.text('Prête pour le tronçon'), findsOneWidget);
    expect(find.textContaining('appui long sur le bouton pour commencer'), findsOneWidget);

    w.push('status', {'battery_pct': 80, 'mode': 'walk', 'step': 'walking', 'section_id': s0['section_id'],
        'trees_in_section': 3, 'warnings': ['tree_skipped']});
    await t.pump();
    expect(find.text('Arbre 4 sur 10'), findsOneWidget);
    expect(find.textContaining('Arbre oublié ?'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
    await t.pump(const Duration(seconds: 5));
    rec.dispose();
  });
}
