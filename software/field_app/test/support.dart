import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:ghalogram_field/api.dart';
import 'package:ghalogram_field/field/gps.dart';
import 'package:ghalogram_field/wand/wand_link.dart';

/// Recorded session from the mock wand (software/mock/generate_session.py --seed 32).
Map<String, dynamic> loadFixture() =>
    jsonDecode(File('test/fixtures/session_32.json').readAsStringSync()) as Map<String, dynamic>;

/// Orchard plan as the server would return it for the fixture's orchard.
Orchard fixturePlan(Map<String, dynamic> b) {
  final o = b['orchard'] as Map<String, dynamic>;
  return Orchard({
    'id': '00000000-0000-0000-0000-000000000001', 'code': o['id'], 'name': 'Verger Salah', 'village': 'Beni Khalled',
    'variety': o['variety'], 'species': o['species'], 'trees_declared': o['trees_declared'], 'area_ha': o['area_ha'],
    'lat': o['origin']['lat'], 'lon': o['origin']['lon'], 'zones': o['zones'], 'tree_positions': o['tree_positions'],
    'polygon': o['polygon'],
  });
}

/// Test double for the wand: replays the recorded wand messages up to [until] (exclusive) when the
/// phone sends `session_start`.
class FakeWand implements WandLink {
  FakeWand(this.recording, {this.until = 0, this.battery = 82});
  final Map<String, dynamic> recording;
  int until;
  final double battery;
  final sent = <Map<String, dynamic>>[];
  final _out = StreamController<Map<String, dynamic>>.broadcast(sync: true);
  final _states = StreamController<WandState>.broadcast();
  WandState _state = WandState.connected;

  List<Map<String, dynamic>> get wandMessages => (recording['messages'] as List)
      .cast<Map<String, dynamic>>()
      .where((m) => m['from'] == 'wand')
      .toList();

  @override
  String get name => 'GH-W-0042';
  @override
  String get serial => '0042';
  @override
  String get firmware => '1.4.2';
  @override
  Map<String, String> get modelVersions => const {'detector': 'citrus-v3', 'tracker': 'bt-2'};
  @override
  Stream<Map<String, dynamic>> get messages => _out.stream;
  @override
  Stream<WandState> get states => _states.stream;
  @override
  WandState get state => _state;
  set state(WandState s) {
    _state = s;
    _states.add(s);
  }

  @override
  bool get connected => _state == WandState.connected;
  @override
  Stream<({int from, int to})> get gaps => const Stream.empty();
  @override
  Map<String, dynamic>? get lastStatus => {'battery_pct': battery, 'temp_c': 34.0};
  @override
  int? get rssi => -58;

  @override
  Future<void> connect() async {}
  @override
  Future<void> disconnect() async {}

  @override
  Future<void> send(Map<String, dynamic> message) async {
    sent.add(message);
    if (message['type'] == 'session_start') {
      for (final m in wandMessages.take(until)) {
        _out.add({...m}..remove('from'));
      }
    }
    if (message['type'] == 'control' && message['action'] == 'end') {
      for (final m in wandMessages.skip(until)) {
        _out.add({...m}..remove('from'));
      }
    }
  }
}

class FakeGps extends GpsService {
  FakeGps() {
    state = GpsState.good;
  }
  @override
  double? get accuracy => 3;
  @override
  bool get ready => true;
  @override
  Future<void> acquire() async {}
  @override
  void release() {}
  @override
  Map<String, dynamic>? fix() => {'lat': 36.6488, 'lon': 10.5955, 'acc_m': 3.0, 'speed_mps': 0.8, 'heading_deg': 90.0};
}

class FakeApi extends ApiClient {
  FakeApi(this.visitList, this.planFor) : super('https://terrain.ghalogram.tn');
  final List<Visit> visitList;
  final Orchard planFor;
  @override
  Future<List<Visit>> visits() async => visitList;
  @override
  Future<Orchard> plan(String code) async => planFor;
  @override
  Future<Visit> startVisit(String id) async => visitList.first;
  @override
  Future<ReportCreated> uploadSession(Map<String, dynamic> bundle) async => ReportCreated({
        'report_code': 'RPT-397225DD', 'verify_code': 'GH-27NS-YVQ5', 'share_url': 'https://ghalogram.tn/r/x',
        'grade': 'A', 'kg': 26830.0, 'kg_low': 24910.0, 'kg_high': 29020.0,
      });
}

Visit visit(Orchard o, {String id = 'v1', String date = '2026-11-17', bool consent = true, String status = 'planned'}) => Visit({
      'id': id, 'status': status, 'scheduled_for': date, 'owner_consent': consent, 'grouped': false, 'price_dt': 60,
      'orchard': o.json,
    });
