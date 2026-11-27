import 'dart:async';
import 'dart:math' as math;
import 'dart:typed_data';

import '../api.dart';
import '../field/gps.dart';
import '../session/route_planner.dart';
import '../session/stop_draw.dart';
import 'wand_link.dart';

/// Result of one photo, for the screens.
class PhotoShot {
  PhotoShot({required this.kind, required this.treeId, required this.count, required this.annotated,
      this.stopDrawn = false, this.part});
  final String kind;          // tree | sweep
  final int treeId, count;
  final Uint8List annotated;  // photo with the detections drawn
  final bool stopDrawn;
  final String? part;
}

/// Measurement with the phone camera: one photo per tree, analysed by the server (contract §9).
///
/// It plays the wand's role towards the session recorder: every analysed photo becomes a contract message
/// (`tree_observed`, then `stop_request` when the draw picks the tree, `sweep_result` after the close photo),
/// so the bundle, the estimator and the sealed report work exactly as with the Bluetooth wand.
class CameraWand implements WandLink {
  CameraWand({required this.api, required this.plan, this.gps});

  final ApiClient api;
  final Orchard plan;
  final GpsService? gps;

  final _out = StreamController<Map<String, dynamic>>.broadcast();
  final _states = StreamController<WandState>.broadcast();
  String _sessionId = '';
  List<Map<String, dynamic>> _all = const [];
  // walking order: the core sections, then the reserves activated by route_update
  final List<Map<String, dynamic>> _route = [];
  Map<String, dynamic> _policy = const {};
  int _seed = 0;
  DateTime _t0 = DateTime.now();
  int _seq = 0, _treeId = 0, _stopId = 0, _section = 0, _inSection = 0, _skipped = 0, _walkTotal = 0;
  final List<int> _walks = [];
  final Map<int, Map<String, dynamic>> _trees = {};
  Map<String, dynamic>? _pendingStop;

  /// Analysed photos of this session, newest first (kept when the walk screen is reopened).
  final List<PhotoShot> shots = [];
  String _model = 'demo';
  bool _busy = false;

  @override
  String get name => 'Caméra du téléphone';
  @override
  String get serial => 'PHONE';
  @override
  String get firmware => 'photo-1.0';
  @override
  Map<String, String> get modelVersions => {'detector': _model};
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

  bool get busy => _busy;
  bool get sweepPending => _pendingStop != null;
  bool get routeDone => _route.isEmpty || _section >= _route.length;
  Map<String, dynamic>? get pendingStop => _pendingStop;

  /// The section being photographed (or the last one when the route is done); null before session_start.
  Map<String, dynamic>? get currentSection => _route.isEmpty ? null : _route[math.min(_section, _route.length - 1)];

  /// Where the next tree photo will be taken: position in the walking order, tree in the section, its row,
  /// side and index in the row.
  ///
  /// v1.1 one-sided section: row = the section's `row_id`, side = its `side`,
  /// idx = `first_tree_idx` + direction·k (k-th tree present in the row, removed trees skipped).
  /// v1.0 two-sided section (no `side`): trees alternate left (row `row_id`) / right (row `row_id` + 1).
  ({int section, int index, int of, String side, int row, int idx}) get next {
    final r = currentSection!;
    final first = r['first_tree_idx'] as int? ?? 0;
    final side = r['side'] as String?;
    if (side == null) {
      final alley = r['row_id'] as int;
      final row = _inSection.isEven ? alley : alley + 1;
      return (section: _section, index: _inSection, of: r['trees_expected'] as int, side: _inSection.isEven ? 'left' : 'right',
          row: row, idx: first + _inSection ~/ 2);
    }
    final row = r['row_id'] as int;
    final dir = (r['direction'] as num?)?.toInt() ?? 1;
    return (section: _section, index: _inSection, of: r['trees_expected'] as int, side: side, row: row,
        idx: treeIdxAt(plan, row, first, dir, _inSection));
  }

  @override
  Future<void> connect() async {}
  @override
  Future<void> disconnect() async {}

  @override
  Future<void> send(Map<String, dynamic> m) async {
    switch (m['type']) {
      case 'session_start':
        final again = _sessionId == m['session_id'] && _all.isNotEmpty; // repeated session_start: keep the walk
        _sessionId = m['session_id'] as String;
        if (again) return;
        _all = (m['route'] as List).cast<Map<String, dynamic>>();
        _route
          ..clear()
          ..addAll(_all.where((r) => r['reserve'] != true));
        _policy = Map<String, dynamic>.from(m['stop_policy'] as Map);
        _seed = m['seed'] as int;
        _t0 = DateTime.now();
      case 'route_update':
        // adaptive sampling (contract §10.2): append the activated reserves to the walking order
        for (final id in (m['activate'] as List? ?? const [])) {
          if (_route.any((r) => r['section_id'] == id)) continue;
          final s = _all.where((r) => r['section_id'] == id);
          if (s.isNotEmpty) _route.add(s.first);
        }
      case 'control':
        if (m['action'] == 'skip_stop' && _pendingStop != null) {
          _pendingStop = null;
          _skipped++;
        }
        if (m['action'] == 'end') {
          _emit('session_summary', {'trees_observed': _treeId, 'stops_done': _stopId - _skipped, 'stops_skipped': _skipped,
              'fruits_walk_total': _walkTotal, 'files': []});
        }
    }
  }

  /// Photo of the next tree on the route.
  Future<PhotoShot> captureTree(Uint8List bytes) async {
    if (_pendingStop != null) throw StateError('Photographiez d\'abord la partie tirée.');
    if (routeDone) throw StateError('Le parcours est terminé.');
    _busy = true;
    try {
      final n = next;
      final r = _route[_section];
      final res = await api.uploadPhoto(bytes, sessionId: _sessionId, kind: 'tree', variety: plan.variety);
      _model = res.model;
      final a = res.analysis;
      final id = ++_treeId;
      final walk = a['walk_count'] as int;
      final msg = {
        'tree_id': id, 'row_id': n.row, 'section_id': r['section_id'], 'side': n.side,
        if (r['side'] != null) 'tree_idx': n.idx,
        'gps': _position(n.row, n.idx),
        'walk_count': walk, 'parts': a['parts'], 'diam_hist': a['diam_hist'], 'canopy': a['canopy'],
        'quality': a['quality'], 'photo': {'id': res.photoId, 'sha256': res.sha256},
      };
      _trees[id] = msg;
      _walks.add(walk);
      _walkTotal += walk;
      _emit('tree_observed', msg);
      _inSection++;
      if (_inSection >= (r['trees_expected'] as int)) {
        _section++;
        _inSection = 0;
      }
      final stop = _draw(id, walk);
      final shot = PhotoShot(kind: 'tree', treeId: id, count: walk, annotated: res.annotated, stopDrawn: stop != null,
          part: stop == null ? null : '${stop['part']['face']}_${stop['part']['level']}');
      shots.insert(0, shot);
      return shot;
    } finally {
      _busy = false;
    }
  }

  /// Close photo of the part the draw picked.
  Future<PhotoShot> captureSweep(Uint8List bytes) async {
    final s = _pendingStop;
    if (s == null) throw StateError('Aucun arrêt en attente.');
    _busy = true;
    try {
      final face = s['part']['face'] as String, level = s['part']['level'] as String;
      final tree = _trees[s['tree_id']]!;
      final x = (tree['parts'][('${face}_$level')] as num).toInt();
      final res = await api.uploadPhoto(bytes, sessionId: _sessionId, kind: 'sweep', variety: plan.variety,
          face: face, level: level, walkCountPart: x);
      final a = res.analysis;
      _emit('sweep_progress', {'stop_id': s['stop_id'], 'coverage_pct': 100.0, 'fruits_found': a['close_count'], 'radar_flags_open': 0});
      _emit('sweep_result', {
        'stop_id': s['stop_id'], 'tree_id': s['tree_id'], 'part': s['part'], 'close_count': a['close_count'],
        'walk_count_part': x, 'diameters_mm': a['diameters_mm'], 'ripeness': a['ripeness'], 'damage': a['damage'],
        'radar': a['radar'], 'coverage_pct': 100.0, 'duration_s': a['duration_s'], 'fan_used': false,
        'photo': {'id': res.photoId, 'sha256': res.sha256},
      });
      _pendingStop = null;
      final shot = PhotoShot(kind: 'sweep', treeId: s['tree_id'] as int, count: a['close_count'] as int,
          annotated: res.annotated, part: '${face}_$level');
      shots.insert(0, shot);
      return shot;
    } finally {
      _busy = false;
    }
  }

  /// Stop draw `sha256-v1` (contract §5, §10.5): the probability follows the tree's count, u and the part
  /// come from SHA-256(seed, tree_id), so anyone can redo the draw; nothing is rounded.
  Map<String, dynamic>? _draw(int treeId, int walk) {
    final d = drawStop(_policy, _seed, treeId, walk, _walks, _stopId);
    if (d == null) return null;
    final stop = {'stop_id': _stopId++, ...d};
    _pendingStop = stop;
    _emit('stop_request', stop);
    return stop;
  }

  /// Phone GPS when precise; otherwise the satellite position of the tree from the orchard plan.
  Map<String, dynamic> _position(int row, int idx) {
    final f = gps?.fix();
    if (f != null && (f['acc_m'] as num) <= 8) return {'lat': f['lat'], 'lon': f['lon'], 'acc_m': f['acc_m']};
    for (final t in plan.treePositions) {
      if (t['row'] == row && t['idx'] == idx) return {'lat': t['lat'], 'lon': t['lon'], 'acc_m': 0.0};
    }
    return {'lat': plan.lat ?? 0.0, 'lon': plan.lon ?? 0.0, 'acc_m': 50.0};
  }

  void _emit(String type, Map<String, dynamic> body) {
    _out.add({'v': '1.0', 'type': type, 'session_id': _sessionId, 'seq': _seq++,
        't_ms': DateTime.now().difference(_t0).inMilliseconds, ...body});
  }
}
