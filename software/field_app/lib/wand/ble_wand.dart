import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter_reactive_ble/flutter_reactive_ble.dart';

import 'ble_protocol.dart';
import 'wand_link.dart';

/// Bluetooth is available on Android and iOS only; the web build is for the office, not the field.
bool get bleSupported =>
    !kIsWeb && (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.iOS);

/// A wand seen during a scan.
class WandCandidate {
  WandCandidate(this.id, this.name, this.rssi);
  final String id, name;
  final int rssi;
}

/// Scans for Ghalogram wands (devices advertising the Ghalogram service).
class WandScanner {
  WandScanner([FlutterReactiveBle? ble]) : _ble = ble ?? FlutterReactiveBle();
  final FlutterReactiveBle _ble;

  Stream<BleStatus> get status => _ble.statusStream;

  /// Wands found so far, strongest signal first. Restarted on every listen.
  Stream<List<WandCandidate>> scan() {
    final found = <String, WandCandidate>{};
    late StreamController<List<WandCandidate>> ctrl;
    StreamSubscription<DiscoveredDevice>? sub;
    ctrl = StreamController<List<WandCandidate>>(
      onListen: () {
        sub = _ble.scanForDevices(withServices: [Uuid.parse(GhaloBle.serviceUuid)], scanMode: ScanMode.lowLatency).listen(
          (d) {
            final name = d.name.isNotEmpty ? d.name : 'Canne ${d.id.substring(math.max(0, d.id.length - 5))}';
            found[d.id] = WandCandidate(d.id, name, d.rssi);
            ctrl.add(found.values.toList()..sort((a, b) => b.rssi.compareTo(a.rssi)));
          },
          onError: ctrl.addError,
        );
      },
      onCancel: () => sub?.cancel(),
    );
    return ctrl.stream;
  }
}

/// The real wand over Bluetooth Low Energy (contract §1.1).
class BleWand implements WandLink {
  BleWand({required this.deviceId, required this.name, FlutterReactiveBle? ble}) : _ble = ble ?? FlutterReactiveBle();

  final String deviceId;
  @override
  final String name;
  final FlutterReactiveBle _ble;

  final _out = StreamController<Map<String, dynamic>>.broadcast();
  final _states = StreamController<WandState>.broadcast();
  final _gaps = StreamController<({int from, int to})>.broadcast();
  final _decoder = NdjsonDecoder();
  StreamSubscription<ConnectionStateUpdate>? _conn;
  StreamSubscription<List<int>>? _notify;
  Timer? _rssiTimer;
  WandState _state = WandState.disconnected;
  bool _wanted = false;
  int _payload = 20;
  int? _lastSeq;
  int? _rssi;
  Map<String, dynamic>? _lastStatus;
  Map<String, dynamic> _info = const {};
  Future<void> _writeChain = Future.value();

  QualifiedCharacteristic _char(String uuid) => QualifiedCharacteristic(
      serviceId: Uuid.parse(GhaloBle.serviceUuid), characteristicId: Uuid.parse(uuid), deviceId: deviceId);

  @override
  String get serial => (_info['serial'] as String?) ?? name.replaceFirst('${GhaloBle.namePrefix}-', '');
  @override
  String get firmware => (_info['firmware'] as String?) ?? '';
  /// Wi-Fi address of the live camera view (wand >= 0.3.0), e.g. http://192.168.1.98:8080; null if none.
  String? get viewUrl => _info['view_url'] as String?;
  @override
  Map<String, String> get modelVersions =>
      {for (final e in ((_info['model_versions'] as Map?) ?? const {}).entries) '${e.key}': '${e.value}'};
  @override
  Stream<Map<String, dynamic>> get messages => _out.stream;
  @override
  Stream<WandState> get states => _states.stream;
  @override
  WandState get state => _state;
  @override
  bool get connected => _state == WandState.connected;
  @override
  Stream<({int from, int to})> get gaps => _gaps.stream;
  @override
  Map<String, dynamic>? get lastStatus => _lastStatus;
  @override
  int? get rssi => _rssi;

  void _set(WandState s) {
    if (s == _state) return;
    _state = s;
    _states.add(s);
  }

  @override
  Future<void> connect() {
    _wanted = true;
    final done = Completer<void>();
    _set(WandState.connecting);
    _conn?.cancel();
    _conn = _ble
        .connectToDevice(id: deviceId, connectionTimeout: const Duration(seconds: 15))
        .listen((u) async {
      switch (u.connectionState) {
        case DeviceConnectionState.connected:
          try {
            await _setup();
            _set(WandState.connected);
            if (!done.isCompleted) done.complete();
          } catch (e) {
            if (!done.isCompleted) done.completeError(e);
            _set(WandState.lost);
          }
        case DeviceConnectionState.disconnected:
          _teardown();
          if (!done.isCompleted) {
            done.completeError(u.failure?.message ?? 'Connexion à la canne impossible');
          }
          _set(_wanted ? WandState.lost : WandState.disconnected);
          if (_wanted) Future.delayed(const Duration(seconds: 2), () => _wanted ? connect() : null);
        default:
          break;
      }
    }, onError: (Object e) {
      if (!done.isCompleted) done.completeError(e);
      _set(_wanted ? WandState.lost : WandState.disconnected);
    });
    return done.future;
  }

  Future<void> _setup() async {
    try {
      final mtu = await _ble.requestMtu(deviceId: deviceId, mtu: GhaloBle.desiredMtu);
      // Android 14+ ignores the 247 asked and negotiates 517 with the Pi: mtu - 3 = 514 bytes, but a
      // characteristic value is at most 512 bytes, so Android refuses the write. Short messages (gps_fix)
      // still pass, long ones (session_start with its route) were lost. Packets stay at 244 bytes.
      _payload = math.min(GhaloBle.desiredMtu - 3, math.max(20, mtu - 3));
    } catch (_) {
      _payload = 20; // iOS negotiates by itself; stay safe
    }
    try {
      final raw = await _ble.readCharacteristic(_char(GhaloBle.infoUuid));
      final j = jsonDecode(utf8.decode(raw));
      if (j is Map<String, dynamic>) _info = j;
    } catch (_) {/* INFO is optional for older firmware */}
    _decoder.reset();
    _notify?.cancel();
    _notify = _ble.subscribeToCharacteristic(_char(GhaloBle.txUuid)).listen((packet) {
      for (final m in _decoder.add(packet)) {
        _onMessage(m);
      }
    });
    _rssiTimer?.cancel();
    _rssiTimer = Timer.periodic(const Duration(seconds: 3), (_) async {
      try {
        _rssi = await _ble.readRssi(deviceId);
      } catch (_) {}
    });
  }

  void _onMessage(Map<String, dynamic> m) {
    final seq = m['seq'];
    if (seq is int) {
      final last = _lastSeq;
      if (last != null && seq > last + 1) {
        // gap: the session recorder asks the wand to send the missing messages again (contract §2)
        _gaps.add((from: last + 1, to: seq - 1));
      }
      if (last != null && seq <= last && m['type'] != 'status') return; // duplicate after a resend
      if (last == null || seq > last) _lastSeq = seq;
    }
    if (m['type'] == 'status') _lastStatus = m;
    _out.add(m);
  }

  /// Resets the sequence tracking at the start of a session.
  void resetSequence() => _lastSeq = null;

  @override
  Future<void> send(Map<String, dynamic> message) {
    if (message['type'] == 'session_start') resetSequence();
    final packets = ndjsonPackets(message, _payload);
    final next = _writeChain.then((_) async {
      for (final p in packets) {
        await _ble.writeCharacteristicWithResponse(_char(GhaloBle.rxUuid), value: p);
      }
    });
    _writeChain = next.catchError((_) {});
    return next;
  }

  void _teardown() {
    _notify?.cancel();
    _notify = null;
    _rssiTimer?.cancel();
  }

  @override
  Future<void> disconnect() async {
    _wanted = false;
    _teardown();
    await _conn?.cancel();
    _conn = null;
    _set(WandState.disconnected);
  }
}
