import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:ghalogram_field/session/route_planner.dart';
import 'package:ghalogram_field/wand/ble_protocol.dart';

import 'support.dart';

void main() {
  group('NDJSON over BLE', () {
    test('a message split across packets is reassembled', () {
      final msg = {'v': '1.0', 'type': 'tree_observed', 'tree_id': 7, 'note': 'é' * 300};
      final packets = ndjsonPackets(msg, 20);
      expect(packets.length, greaterThan(10));
      expect(packets.every((p) => p.length <= 20), isTrue);
      final d = NdjsonDecoder();
      final out = [for (final p in packets) ...d.add(p)];
      expect(out, [msg]);
    });

    test('several messages in one packet, and bad lines are skipped', () {
      final d = NdjsonDecoder();
      final errors = <String>[];
      final out = d.add(utf8.encode('{"a":1}\nnot json\n{"b":2}\n{"c":'), onError: (l, _) => errors.add(l));
      expect(out, [{'a': 1}, {'b': 2}]);
      expect(errors, ['not json']);
      expect(d.add(utf8.encode('3}\n')), [{'c': 3}]);
    });
  });

  group('route planner', () {
    final plan = fixturePlan(loadFixture());

    test('v1.1: six one-sided sections per zone, two in reserve (fixture orchard)', () {
      final s = planSession(plan, seed: 32);
      // zones A (rows 0-5) and B (6-11) have 6 rows: one section per row; zone C (12-14) reuses its 3 rows,
      // two ranges of 10 trees each on rows of 20 trees
      expect(s.route.map((r) => r['zone_id']), [...List.filled(6, 'A'), ...List.filled(6, 'B'), ...List.filled(6, 'C')]);
      expect(s.route.sublist(0, 12).map((r) => r['row_id']), [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
      expect(s.route.sublist(12).map((r) => r['row_id']), [12, 12, 13, 13, 14, 14]);
      expect(s.route.where((r) => r['reserve'] == true).length, 6);
      expect(s.treesExpected, 120); // 12 core sections of 10 trees
      expect(s.route.first['side'], 'left'); // row 0: only from alley 0
      expect(s.route.last['side'], 'right'); // last row: only from the alley before it
    });

    test('the draw is reproducible from the seed and changes with it', () {
      final a = planSession(plan, seed: 5).route.map((r) => r['first_tree_idx']).toList();
      final b = planSession(plan, seed: 5).route.map((r) => r['first_tree_idx']).toList();
      final c = [for (var s = 6; s < 12; s++) planSession(plan, seed: s).route.map((r) => r['first_tree_idx']).toList()];
      expect(a, b);
      expect(c.any((x) => x.toString() != a.toString()), isTrue);
      for (final r in planSession(plan, seed: 5).route) {
        expect(r['first_tree_idx'] as int, inInclusiveRange(0, 10)); // rows of 20 trees, sections of 10
        expect(r['start']['lat'], isA<double>());
      }
    });
  });
}
