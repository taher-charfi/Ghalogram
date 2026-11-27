import 'dart:math' as math;

import '../api.dart';

/// Stop draw parameters sent to the wand (contract §5).
const defaultStopPolicy = {
  'base_rate': 0.18, 'pi_min': 0.03, 'pi_max': 0.6, 'target_rel_halfwidth': 0.08, 'max_stops': 30,
};

/// Trees walked in one section (one row, one side).
const sectionLength = 10;

/// Sections drawn per zone: [coreSections] walked, the others kept in reserve (contract §10.1).
const sectionsPerZone = 6;
const coreSections = 4;

/// Positions (0..5) of the reserve sections in a zone's systematic sample.
const reserveSlots = {1, 4};

/// Trees per row assumed when the orchard has no tree positions.
const defaultRowTrees = 20;

/// Row spacing assumed when the plan gives none and it cannot be measured.
const defaultRowSpacingM = 6.0;

bool isReserve(Map s) => s['reserve'] == true;

/// Index in [row] of the k-th tree from [first] in direction [dir], following the plan's trees (a removed tree
/// leaves a gap in the indices); plain `first + dir·k` when the plan has no position for this row.
int treeIdxAt(Orchard plan, int row, int first, int dir, int k) {
  final idx = [for (final t in plan.treePositions) if (t['row'] == row) t['idx'] as int]..sort();
  final p = idx.indexOf(first);
  if (p < 0) return first + dir * k;
  final q = p + dir * k;
  return q >= 0 && q < idx.length ? idx[q] : first + dir * k;
}

/// Human labels of a section (R1, T1 like the orchard plan; data stays 0-based).
({int row, int alley, int firstTree, int lastTree, String? side}) sectionLabels(Orchard plan, Map s) {
  final row = s['row_id'] as int, first = s['first_tree_idx'] as int? ?? 0;
  final dir = (s['direction'] as num?)?.toInt() ?? 1;
  final side = s['side'] as String?;
  final n = s['trees_expected'] as int;
  // v1.0 two-sided section: row_id is the alley, n counts both rows
  final last = side == null ? first + (n + 1) ~/ 2 - 1 : treeIdxAt(plan, row, first, dir, n - 1);
  final alley = (s['alley_id'] as num?)?.toInt() ?? (side == 'right' ? row - 1 : row);
  return (row: row + 1, alley: alley + 1, firstTree: first + 1, lastTree: last + 1, side: side);
}

class PlannedSession {
  PlannedSession(this.route, this.seed);
  final List<Map<String, dynamic>> route;
  final int seed;

  /// Sections walked unless reserves are activated during the walk.
  List<Map<String, dynamic>> get coreRoute => route.where((r) => !isReserve(r)).toList();
  int get treesExpected => coreRoute.fold(0, (s, r) => s + (r['trees_expected'] as int));
}

/// Draws the walked sections of an orchard (contract v1.1 §10.1; the backend simulator applies the same rule).
///
/// Per zone (rows r0..r1 inclusive):
/// * candidate rows = the zone's rows that have trees, without the orchard's first and last row when at
///   least 6 rows are left after removing them;
/// * 6 sections by systematic sampling with a random start: step = n/6, offset ~ U[0, step),
///   row_i = cands[floor(offset + i·step)], i = 0..5; sections i = 1 and i = 4 are reserves;
/// * a section is one row seen from one side: L = min(10, trees of the row) trees, start uniform in
///   [0, n_row − L], direction +1. With fewer than 6 candidate rows a row is drawn several times: it is then
///   cut into equal segments, one per use, and each use draws its start inside its own segment (no overlap);
///   a use is skipped when the row cannot hold one more range of L trees;
/// * side random left/right; the orchard's first row only `left`, its last row only `right`.
///   `left` ⇒ alley = row (walker between rows r and r+1), `right` ⇒ alley = row − 1;
/// * `start`/`end` = walker position in the alley beside the first/last tree: mid-point with the facing tree
///   across the alley, or half a row spacing from the row when there is no facing row.
///
/// The [seed] is drawn from a secure source and logged in the bundle; with it, anyone can redo the draw.
/// Irregular orchards (rows of different lengths) are sized row by row; orchards without tree positions get
/// rows of [defaultRowTrees] trees at the orchard centre.
PlannedSession planSession(Orchard plan, {int? seed}) {
  seed ??= math.Random.secure().nextInt(1 << 31);
  final rng = math.Random(seed);

  // tree positions by row, in walking order (growing idx)
  final byRow = <int, List<Map>>{};
  for (final t in plan.treePositions) {
    byRow.putIfAbsent(t['row'] as int, () => []).add(t as Map);
  }
  for (final l in byRow.values) {
    l.sort((a, b) => (a['idx'] as int).compareTo(b['idx'] as int));
  }
  final hasPos = byRow.isNotEmpty;
  int nRow(int r) => hasPos ? (byRow[r]?.length ?? 0) : defaultRowTrees;

  final zoneRows = [
    for (final z in plan.zones) ((z['rows'] as List)[0] as int, (z['rows'] as List)[1] as int),
  ];
  if (zoneRows.isEmpty) return PlannedSession([], seed);
  final firstRow = zoneRows.map((z) => z.$1).reduce(math.min);
  final lastRow = zoneRows.map((z) => z.$2).reduce(math.max);

  final geo = _Geo(plan, byRow);
  final route = <Map<String, dynamic>>[];
  var sid = 0;
  for (var zi = 0; zi < plan.zones.length; zi++) {
    final z = plan.zones[zi];
    final (r0, r1) = zoneRows[zi];
    final rows = [for (var r = r0; r <= r1; r++) if (nRow(r) > 0) r];
    if (rows.isEmpty) continue;
    final inner = rows.where((r) => r != firstRow && r != lastRow).toList();
    final cands = inner.length >= sectionsPerZone ? inner : rows;

    final step = cands.length / sectionsPerZone;
    final offset = rng.nextDouble() * step;
    final picks = [
      for (var i = 0; i < sectionsPerZone; i++) cands[math.min(cands.length - 1, (offset + i * step).floor())],
    ];
    final usesOf = <int, int>{};
    for (final r in picks) {
      usesOf[r] = (usesOf[r] ?? 0) + 1;
    }
    final usedSoFar = <int, int>{};

    for (var i = 0; i < sectionsPerZone; i++) {
      final row = picks[i];
      final j = usedSoFar[row] = (usedSoFar[row] ?? -1) + 1; // this use of the row: 0, 1, …
      final n = nRow(row);
      final len = math.min(sectionLength, n);
      final slots = math.min(usesOf[row]!, n ~/ len);
      if (j >= slots) continue; // the row cannot hold one more range of trees
      final segStart = j * n ~/ slots, segEnd = (j + 1) * n ~/ slots;
      final p0 = segStart + rng.nextInt(segEnd - len - segStart + 1);
      final side = row == firstRow
          ? 'left'
          : row == lastRow
              ? 'right'
              : (rng.nextBool() ? 'left' : 'right');
      final first = hasPos ? byRow[row]![p0]['idx'] as int : p0;
      route.add({
        'section_id': sid++, 'zone_id': z['id'], 'row_id': row, 'alley_id': side == 'left' ? row : row - 1,
        'side': side, 'first_tree_idx': first, 'direction': 1, 'trees_expected': len,
        'reserve': reserveSlots.contains(i),
        'start': geo.walker(row, p0, side), 'end': geo.walker(row, p0 + len - 1, side),
      });
    }
  }
  return PlannedSession(route, seed);
}

/// Local plane geometry of the orchard, for the walker positions.
class _Geo {
  _Geo(this.plan, this.byRow) {
    final pos = plan.treePositions;
    lat0 = plan.lat ?? (pos.isNotEmpty ? (pos.first['lat'] as num).toDouble() : 0);
    lon0 = plan.lon ?? (pos.isNotEmpty ? (pos.first['lon'] as num).toDouble() : 0);
    _cos = math.cos(lat0 * math.pi / 180);
    // along-row unit vector u: from the longest row, else the saved bearing, else east
    final rowsCfg = plan.layout?['rows'] as Map?;
    List<Map>? longest;
    for (final l in byRow.values) {
      if (l.length >= 2 && (longest == null || l.length > longest.length)) longest = l;
    }
    if (longest != null) {
      final a = xy(longest.first), b = xy(longest.last);
      final d = math.sqrt(math.pow(b.x - a.x, 2) + math.pow(b.y - a.y, 2));
      if (d > 0) u = (x: (b.x - a.x) / d, y: (b.y - a.y) / d);
    } else if (rowsCfg?['bearing_deg'] != null) {
      final th = (rowsCfg!['bearing_deg'] as num) * math.pi / 180;
      u = (x: math.sin(th), y: math.cos(th));
    }
    rowSpacing = (rowsCfg?['row_spacing_m'] as num?)?.toDouble() ?? _measuredSpacing() ?? defaultRowSpacingM;
  }

  final Orchard plan;
  final Map<int, List<Map>> byRow;
  late final double lat0, lon0, _cos;
  ({double x, double y}) u = (x: 1, y: 0);
  late final double rowSpacing;

  /// Across the rows, towards growing row number (to the right of u).
  ({double x, double y}) get v => (x: u.y, y: -u.x);

  ({double x, double y}) xy(Map t) =>
      (x: ((t['lon'] as num) - lon0) * 111320 * _cos, y: ((t['lat'] as num) - lat0) * 111320);

  Map<String, double> gps(({double x, double y}) p) =>
      {'lat': lat0 + p.y / 111320, 'lon': lon0 + p.x / (111320 * _cos), 'acc_m': 0};

  double? _measuredSpacing() {
    final keys = byRow.keys.toList()..sort();
    for (final r in keys) {
      final a = byRow[r], b = byRow[r + 1];
      if (a == null || b == null || a.isEmpty || b.isEmpty) continue;
      final p = xy(a.first), q = xy(b.first);
      final d = ((q.x - p.x) * v.x + (q.y - p.y) * v.y).abs();
      if (d > 0.5) return d;
    }
    return null;
  }

  /// Where the walker stands, in the alley on [side] of [row], beside the tree at list position [p].
  Map<String, double> walker(int row, int p, String side) {
    final trees = byRow[row];
    if (trees == null || trees.isEmpty) return {'lat': plan.lat ?? lat0, 'lon': plan.lon ?? lon0, 'acc_m': 0};
    final t = xy(trees[p.clamp(0, trees.length - 1)]);
    final facing = byRow[side == 'left' ? row + 1 : row - 1];
    if (facing != null && facing.isNotEmpty) {
      ({double x, double y})? best;
      var bestD = double.infinity;
      for (final f in facing) {
        final q = xy(f);
        final d = math.sqrt(math.pow(q.x - t.x, 2) + math.pow(q.y - t.y, 2));
        if (d < bestD) {
          bestD = d;
          best = q;
        }
      }
      // the facing row may be shorter: only a tree really across the alley gives the mid-point
      if (best != null && bestD <= 1.6 * rowSpacing) return gps((x: (t.x + best.x) / 2, y: (t.y + best.y) / 2));
    }
    // camera on the left: the walker is on the right of the row (towards row + 1), and the reverse
    final s = (side == 'left' ? 1 : -1) * rowSpacing / 2;
    return gps((x: t.x + s * v.x, y: t.y + s * v.y));
  }
}
