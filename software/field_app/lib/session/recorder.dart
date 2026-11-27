import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';

import '../api.dart';
import '../field/gps.dart';
import '../wand/wand_link.dart';
import 'route_planner.dart';

/// A sweep in progress (between stop_request and sweep_result).
class ActiveSweep {
  ActiveSweep(this.request);
  final Map<String, dynamic> request;
  double coverage = 0;
  int found = 0;
  int radarOpen = 0;
  Map<String, dynamic>? result;
  DateTime? doneAt;

  int get stopId => request['stop_id'] as int;
  int get treeId => request['tree_id'] as int;
  String get face => request['part']['face'] as String;
  String get level => request['part']['level'] as String;
  double get piTree => (request['pi_tree'] as num).toDouble();
  double get drawU => (request['draw_u'] as num).toDouble();
}

class LiveEstimate {
  LiveEstimate(this.kg, this.low, this.high);
  final double kg, low, high;
}

/// Records one measurement session: logs every message in both directions, keeps live figures for the
/// screens, and assembles the bundle uploaded to the server (contract §6).
class SessionRecorder extends ChangeNotifier {
  SessionRecorder({required this.visit, required this.plan, required this.wand, required this.operatorId,
      required PlannedSession planned, this.gps, Map<String, dynamic>? stopPolicy})
      : route = planned.route,
        seed = planned.seed,
        stopPolicy = stopPolicy ?? Map<String, dynamic>.from(defaultStopPolicy);

  final Visit visit;
  final Orchard plan;
  final WandLink wand;
  final GpsService? gps;
  final String operatorId;
  final List<Map<String, dynamic>> route;
  final Map<String, dynamic> stopPolicy;
  final int seed;

  /// Coefficient of variation of a zone's walk counts above which its reserve sections are walked
  /// (adaptive sampling, contract §10.2). Depends on the spread of the counts only, never on their level.
  static const cvThreshold = 0.35;

  final String sessionId = const Uuid().v4();
  final List<Map<String, dynamic>> log = [];
  final Map<int, Map<String, dynamic>> trees = {};
  final Map<int, int> treeToPlanIndex = {};     // walked tree -> satellite tree it matches
  final Set<int> sweptTrees = {};
  final List<Map<String, dynamic>> results = [];
  final _warnings = StreamController<String>.broadcast();
  final _notices = StreamController<String>.broadcast();

  /// Reserve sections activated during the walk, in activation order (appended to the walking order).
  final List<int> activated = [];

  /// Adaptive-sampling decisions, one per zone once its core sections are walked (activated or not).
  final List<Map<String, dynamic>> adaptiveDecisions = [];
  final List<Map<String, dynamic>> _routeUpdates = [];
  final Set<String> _zonesChecked = {};
  final Set<int> _closedSections = {};

  /// Last wand position reported by `status` (contract §10.4); null with a v1.0 wand.
  String? wandStep;
  int? wandSection;
  int? treesInSection;

  ActiveSweep? sweep;
  int fruitsSeen = 0;
  int currentSection = -1;
  int? currentTree;
  double? battery;
  bool paused = false;
  DateTime? startedAt, endedAt;
  StreamSubscription? _sub, _gapSub, _linkSub;
  Map<String, dynamic>? _startBody;
  DateTime? _lastStartResend;
  Timer? _gpsTimer;
  final Map<int, int> treesBySection = {};
  int _phoneSeq = 0;
  Completer<void>? _summary;

  Stream<String> get warnings => _warnings.stream;

  /// Information for the operator (reserve sections activated…), in French.
  Stream<String> get notices => _notices.stream;
  int get stopsDone => results.length;
  int get maxStops => (stopPolicy['max_stops'] as num?)?.toInt() ?? 30;
  Duration get elapsed => startedAt == null ? Duration.zero : DateTime.now().toUtc().difference(startedAt!);

  /// Sections to walk, in walking order: the core sections, then the activated reserves.
  List<Map<String, dynamic>> get activeRoute => [
        ...route.where((r) => !isReserve(r)),
        for (final id in activated)
          if (sectionInfo(id) != null) sectionInfo(id)!,
      ];
  Set<int> get _activeIds => {for (final r in activeRoute) r['section_id'] as int};
  int get treesExpected => activeRoute.fold(0, (s, r) => s + (r['trees_expected'] as int));

  /// Trees observed in the active sections.
  int get treesWalked {
    final ids = _activeIds;
    return trees.values.where((t) => ids.contains(t['section_id'])).length;
  }

  double get progress => treesExpected == 0 ? 0 : (treesWalked / treesExpected).clamp(0, 1).toDouble();

  /// The walk is over once the last active section has been reached and nearly all expected trees were seen.
  bool get walkFinished {
    final act = activeRoute;
    return act.isNotEmpty && currentSection == act.last['section_id'] && treesWalked >= 0.9 * treesExpected;
  }

  Map<String, dynamic>? sectionInfo(int sectionId) =>
      route.cast<Map<String, dynamic>?>().firstWhere((r) => r!['section_id'] == sectionId, orElse: () => null);

  /// Position (0-based) of a section in the walking order, -1 when it is not active.
  int activeIndex(int sectionId) => activeRoute.indexWhere((r) => r['section_id'] == sectionId);

  /// A section is over when all its trees were seen or the wand went on (long press, next section).
  bool sectionClosed(int sectionId) {
    final s = sectionInfo(sectionId);
    if (s == null) return false;
    return (treesBySection[sectionId] ?? 0) >= (s['trees_expected'] as int) || _closedSections.contains(sectionId);
  }

  /// The section the operator must walk now (or is walking): the wand's own when its status says so, else
  /// the current one while it is not over, else the next one in walking order.
  Map<String, dynamic>? get guideSection {
    final act = activeRoute;
    if (act.isEmpty) return null;
    final ws = wandSection == null ? null : sectionInfo(wandSection!);
    if (ws != null) return ws;
    if (currentSection < 0) return act.first;
    final i = activeIndex(currentSection);
    if (i < 0) return act.first;
    if (!sectionClosed(currentSection)) return act[i];
    return i + 1 < act.length ? act[i + 1] : act[i];
  }

  Future<void> start() async {
    startedAt = DateTime.now().toUtc();
    _sub = wand.messages.listen(_onWand);
    _gapSub = wand.gaps.listen((g) => _sendPhone({'type': 'resend_request', 'from_seq': g.from, 'to_seq': g.to}));
    _startBody = {
      'type': 'session_start', 'orchard_id': plan.code, 'species': plan.species, 'variety': plan.variety,
      'seed': seed, 'route': route, 'stop_policy': stopPolicy,
    };
    _watchLink();
    await _sendPhone(_startBody!);
    _gpsTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      final f = gps?.fix();
      if (f != null && !paused && wand.connected) _sendPhone({'type': 'gps_fix', ...f});
    });
  }

  /// Minimum random stops for the server to estimate (backend engine: at least 3).
  static const minStops = 3;

  /// Continue a session the server refused (too few trees or stops): same session id, same log.
  Future<void> resume() async {
    endedAt = null;
    _summary = null;
    _sub = wand.messages.listen(_onWand);
    _gapSub = wand.gaps.listen((g) => _sendPhone({'type': 'resend_request', 'from_seq': g.from, 'to_seq': g.to}));
    _watchLink();
    await _sendPhone({'type': 'control', 'action': 'resume'});
    _gpsTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      final f = gps?.fix();
      if (f != null && !paused && wand.connected) _sendPhone({'type': 'gps_fix', ...f});
    });
  }

  Future<void> setPaused(bool value) async {
    paused = value;
    notifyListeners();
    await _sendPhone({'type': 'control', 'action': value ? 'pause' : 'resume'});
  }

  /// The operator cannot sweep the drawn part (ladder needed, hive, danger…); the stop is logged as skipped.
  Future<void> skipStop() async {
    final s = sweep;
    if (s == null) return;
    await _sendPhone({'type': 'control', 'action': 'skip_stop', 'stop_id': s.stopId});
    sweep = null;
    notifyListeners();
  }

  Future<void> finish() async {
    _gpsTimer?.cancel();
    _summary = Completer<void>();
    await _sendPhone({'type': 'control', 'action': 'end'});
    await _summary!.future.timeout(const Duration(seconds: 15), onTimeout: () {});
    endedAt = DateTime.now().toUtc();
    await _sub?.cancel();
    await _gapSub?.cancel();
    await _linkSub?.cancel();
  }

  /// Each time the wand (re)connects during the session, session_start is sent again with the same
  /// session id. A wand that already runs this session just continues (contract: repeated session_start
  /// = reconnection); a wand that missed it (not connected yet, or restarted) joins the session.
  void _watchLink() {
    _linkSub?.cancel();
    _linkSub = wand.states.listen((s) {
      if (s == WandState.connected && _startBody != null && endedAt == null && _summary == null) _resendStart();
    });
  }

  /// session_start again, then what the wand must know besides the route: the pause and the activated
  /// reserves (the wand ignores a section it has already appended).
  void _resendStart() {
    _sendPhone(_startBody!);
    if (paused) _sendPhone({'type': 'control', 'action': 'pause'});
    for (final u in _routeUpdates) {
      _sendPhone(u);
    }
  }

  Future<void> _sendPhone(Map<String, dynamic> body) async {
    final t = startedAt == null ? 0 : DateTime.now().toUtc().difference(startedAt!).inMilliseconds;
    final last = log.isEmpty ? 0 : log.last['t_ms'] as int;
    final m = {'v': '1.0', ...body, 'session_id': sessionId, 'seq': _phoneSeq++, 't_ms': math.max(t, last)};
    log.add({...m, 'from': 'phone'});
    try {
      await wand.send(m);
    } catch (_) {
      // link lost: the message stays in the log; the wand asks again with resend_request when back
    }
  }

  void _onWand(Map<String, dynamic> m) {
    // Lab-mode messages (model tests outside a visit) are not part of the visit: a late one, still on its way
    // when the visit starts, must not enter the sealed log (the server refuses any type outside the contract).
    if ((m['type'] as String? ?? '').startsWith('lab_')) return;
    log.add({...m, 'from': 'wand'});
    switch (m['type']) {
      case 'tree_observed':
        final id = m['tree_id'] as int;
        if (trees.containsKey(id)) break; // the same tree sent again after a resend
        trees[id] = m;
        fruitsSeen += m['walk_count'] as int;
        final sec = m['section_id'] as int;
        if (currentSection >= 0 && sec != currentSection) _closedSections.add(currentSection);
        currentSection = sec;
        treesBySection[currentSection] = (treesBySection[currentSection] ?? 0) + 1;
        currentTree = id;
        _matchToPlan(id, m);
        _checkAdaptive();
      case 'stop_request':
        sweep = ActiveSweep(m);
      case 'sweep_progress':
        if (sweep != null && sweep!.stopId == m['stop_id']) {
          sweep!
            ..coverage = (m['coverage_pct'] as num).toDouble() / 100
            ..found = m['fruits_found'] as int
            ..radarOpen = (m['radar_flags_open'] as int?) ?? 0;
        }
      case 'sweep_result':
        results.add(m);
        sweptTrees.add(m['tree_id'] as int);
        if (sweep != null && sweep!.stopId == m['stop_id']) {
          sweep!
            ..coverage = 1
            ..found = m['close_count'] as int
            ..radarOpen = 0
            ..result = m
            ..doneAt = DateTime.now();
          Future.delayed(const Duration(milliseconds: 2200), () {
            if (sweep?.stopId == m['stop_id']) {
              sweep = null;
              notifyListeners();
            }
          });
        }
      case 'status':
        battery = (m['battery_pct'] as num?)?.toDouble();
        // A status without session_id means the wand is not in our session (session_start lost or the
        // wand restarted): send it again, at most every 6 s while that lasts.
        if (m['session_id'] == null && _startBody != null && endedAt == null && _summary == null) {
          final now = DateTime.now();
          if (_lastStartResend == null || now.difference(_lastStartResend!) > const Duration(seconds: 6)) {
            _lastStartResend = now;
            _resendStart();
          }
        }
        // v1.1 status: where the wand is (contract §10.4)
        if (m.containsKey('step')) wandStep = m['step'] as String?;
        if (m.containsKey('section_id') || m.containsKey('step')) wandSection = (m['section_id'] as num?)?.toInt();
        if (m.containsKey('trees_in_section')) treesInSection = (m['trees_in_section'] as num?)?.toInt();
        // A section closed by an earlier status is evaluated now (2 s later), so the last tree of the section,
        // sent by the wand when the section ends, is in the counts. Mode "idle" (wait_section) is normal here.
        _checkAdaptive();
        if (currentSection >= 0 && (treesBySection[currentSection] ?? 0) > 0 && !_closedSections.contains(currentSection) &&
            ((wandSection != null && wandSection != currentSection) || wandStep == 'wait_section' || wandStep == 'done')) {
          _closedSections.add(currentSection); // ended (long press) or the wand moved on
        }
        for (final w in (m['warnings'] as List? ?? const [])) {
          _warnings.add(w as String);
        }
      case 'session_summary':
        _summary?.complete();
    }
    notifyListeners();
  }

  // ------------------------------------------------------------------ adaptive sampling (contract §10.2)
  /// Once the core sections of a zone are walked, CV = stdev / mean of their walk counts (sample stdev,
  /// n − 1). Above [cvThreshold], the zone's reserve sections are activated with a logged `route_update`.
  /// Evaluated once per zone and only from the counts, so the decision can be redone from the bundle.
  void _checkAdaptive() {
    if (_summary != null || endedAt != null) return;
    final zones = <String>{for (final r in route) if (!isReserve(r)) '${r['zone_id']}'};
    for (final z in zones) {
      if (_zonesChecked.contains(z)) continue;
      final cores = {for (final r in route) if ('${r['zone_id']}' == z && !isReserve(r)) r['section_id'] as int};
      if (!cores.every(sectionClosed)) continue;
      _zonesChecked.add(z);
      final walks = [for (final t in trees.values) if (cores.contains(t['section_id'])) (t['walk_count'] as num).toDouble()];
      final cv = coefficientOfVariation(walks);
      final reserves = [
        for (final r in route)
          if ('${r['zone_id']}' == z && isReserve(r) && !activated.contains(r['section_id'])) r['section_id'] as int,
      ];
      final activate = cv > cvThreshold && reserves.isNotEmpty;
      adaptiveDecisions.add({'zone_id': z, 'cv': cv, 'threshold': cvThreshold, 'trees': walks.length,
          'activate': activate ? reserves : <int>[]});
      if (!activate) continue;
      activated.addAll(reserves);
      final body = {'type': 'route_update', 'activate': reserves, 'zone_id': z, 'reason': 'heterogeneity',
          'cv': cv, 'threshold': cvThreshold};
      _routeUpdates.add(body);
      _sendPhone(body);
      final n = reserves.length;
      _notices.add('Arbres très différents dans la zone $z : $n tronçon${n > 1 ? 's' : ''} de plus');
    }
  }

  /// stdev / mean with the sample standard deviation (n − 1); 0 with fewer than 2 values or a zero mean.
  static double coefficientOfVariation(List<double> xs) {
    if (xs.length < 2) return 0;
    final mean = xs.reduce((a, b) => a + b) / xs.length;
    if (mean <= 0) return 0;
    final ss = xs.fold<double>(0, (s, x) => s + (x - mean) * (x - mean));
    return math.sqrt(ss / (xs.length - 1)) / mean;
  }

  // ------------------------------------------------------------------ map helpers
  late final double _lat0 = plan.lat ?? (plan.treePositions.isNotEmpty ? plan.treePositions.first['lat'] : 0);
  late final double _lon0 = plan.lon ?? (plan.treePositions.isNotEmpty ? plan.treePositions.first['lon'] : 0);

  ({double x, double y}) local(num lat, num lon) {
    final cosLat = math.cos(_lat0 * math.pi / 180);
    return (x: (lon - _lon0) * 111320 * cosLat, y: (lat - _lat0) * 111320);
  }

  void _matchToPlan(int treeId, Map<String, dynamic> m) {
    final pos = plan.treePositions;
    if (pos.isEmpty) return;
    final idx = m['tree_idx'];
    if (idx is int) {
      // v1.1: the tree's index in its row, an exact match with the plan
      for (var i = 0; i < pos.length; i++) {
        if (pos[i]['row'] == m['row_id'] && pos[i]['idx'] == idx) {
          treeToPlanIndex[treeId] = i;
          return;
        }
      }
    }
    if (m['gps'] == null) return;
    final p = local(m['gps']['lat'], m['gps']['lon']);
    final taken = treeToPlanIndex.values.toSet();
    int? best;
    double bestD = double.infinity;
    for (var i = 0; i < pos.length; i++) {
      if (pos[i]['row'] != m['row_id'] || taken.contains(i)) continue;
      final q = local(pos[i]['lat'], pos[i]['lon']);
      final d = (q.x - p.x).abs();
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    if (best != null) treeToPlanIndex[treeId] = best;
  }

  // ------------------------------------------------------------------ live preview
  static const _weightA = {'Maltaise demi-sanguine': 5.25e-4, 'Thomson navel': 5.0e-4, 'Clementine': 5.6e-4};

  /// Quick on-device preview (pooled ratio, 0.95 close-sweep detection). The sealed figure is computed
  /// by the server from the full message log.
  LiveEstimate? preview() {
    if (results.length < 4) return null;
    final reqs = {for (final m in log.where((m) => m['type'] == 'stop_request')) m['stop_id']: m};
    double num_ = 0, den = 0, wSum = 0, wKg = 0;
    final ratios = <double>[];
    final a = _weightA[plan.variety] ?? 5.25e-4;
    for (final r in results) {
      final q = reqs[r['stop_id']];
      if (q == null) continue;
      final pi = (q['pi_tree'] as num) * (q['pi_part'] as num);
      final y = (r['close_count'] as num).toDouble(), x = (r['walk_count_part'] as num).toDouble();
      num_ += y / pi;
      den += x / pi;
      if (x > 0) ratios.add(y / x);
      for (final d in (r['diameters_mm'] as List)) {
        wKg += a * math.pow((d as num).toDouble(), 3) / 1000 / pi;
        wSum += 1 / pi;
      }
    }
    if (den == 0 || wSum == 0) return null;
    final ratio = num_ / den, meanKg = wKg / wSum;
    final sectionZone = {for (final s in route) s['section_id']: s['zone_id']};
    final byZone = <String, List<Map<String, dynamic>>>{};
    for (final t in trees.values) {
      byZone.putIfAbsent(sectionZone[t['section_id']] as String, () => []).add(t);
    }
    double fruit = 0, treesCovered = 0;
    for (final z in plan.zones) {
      final walked = byZone[z['id']];
      if (walked == null || walked.isEmpty) continue;
      final x = walked.fold<int>(0, (s, t) => s + (t['walk_count'] as int));
      fruit += ratio * x / 0.95 * (z['trees'] as int) / walked.length;
      treesCovered += z['trees'] as int;
    }
    if (treesCovered == 0) return null;
    final kg = fruit * meanKg * plan.trees / treesCovered;
    final mean = ratios.reduce((s, v) => s + v) / ratios.length;
    final sd = math.sqrt(ratios.map((r) => (r - mean) * (r - mean)).reduce((s, v) => s + v) / math.max(1, ratios.length - 1));
    final rel = math.min(0.6, 1.645 * sd / mean / math.sqrt(ratios.length) + 0.04);
    return LiveEstimate(kg, kg * (1 - rel), kg * (1 + rel));
  }

  // ------------------------------------------------------------------ bundle
  Map<String, dynamic> bundle() => {
        'bundle_version': '1.0',
        'session_id': sessionId,
        'visit_id': visit.id,
        'orchard': {
          'id': plan.code, 'name': plan.name, 'species': plan.species, 'variety': plan.variety,
          'trees_declared': plan.trees, 'area_ha': plan.areaHa, 'zones': plan.zones, 'polygon': plan.polygon,
          'origin': {'lat': _lat0, 'lon': _lon0}, 'tree_positions': plan.treePositions,
        },
        'operator_id': operatorId,
        'wand': {'serial': wand.serial, 'firmware': wand.firmware, 'model_versions': wand.modelVersions},
        'started_at': startedAt?.toIso8601String(),
        'ended_at': (endedAt ?? DateTime.now().toUtc()).toIso8601String(),
        'route': route,
        'stop_policy': stopPolicy,
        'seed': seed,
        'messages': log,
        'files': [
          for (final r in results)
            if (r['pointcloud'] != null) r['pointcloud']
        ],
      };

  @override
  void dispose() {
    _sub?.cancel();
    _gapSub?.cancel();
    _linkSub?.cancel();
    _gpsTimer?.cancel();
    _warnings.close();
    _notices.close();
    super.dispose();
  }
}
