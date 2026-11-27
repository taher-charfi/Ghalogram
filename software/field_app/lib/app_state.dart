import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'field/gps.dart';
import 'wand/ble_wand.dart';
import 'wand/wand_link.dart';

/// How a measurement is taken: one photo per tree with the phone camera, or the Bluetooth wand.
enum MeasureSource { camera, wand }

/// Login, server address, the paired wand and the phone GPS, kept for the whole app.
class AppState extends ChangeNotifier {
  AppState({GpsService? gps}) : gps = gps ?? GpsService();

  /// Override at launch for a phone on the same Wi-Fi as the server:
  /// flutter run --dart-define=GHALO_SERVER=http://192.168.1.20:8000
  static const defaultServer = String.fromEnvironment('GHALO_SERVER', defaultValue: 'http://localhost:8000');

  late ApiClient api;
  Map<String, dynamic>? user;
  String server = defaultServer;
  bool ready = false;

  /// Light by default (best in the sun); dark only when the operator turns it on.
  bool dark = false;

  MeasureSource source = MeasureSource.camera;

  final GpsService gps;

  /// The wand paired with this phone (remembered between launches), connected or not.
  WandLink? wand;
  String? wandId, wandName;
  StreamSubscription<WandState>? _wandSub;

  String get firstName => (user?['full_name'] as String? ?? '').split(' ').first;

  Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    server = p.getString('server') ?? defaultServer;
    dark = p.getBool('dark') ?? false;
    source = p.getString('source') == 'wand' ? MeasureSource.wand : MeasureSource.camera;
    wandId = p.getString('wandId');
    wandName = p.getString('wandName');
    api = ApiClient(server, token: p.getString('token'));
    if (api.token != null) {
      try {
        user = await api.me();
      } catch (_) {
        api.token = null;
      }
    }
    if (wandId != null && bleSupported) _attach(BleWand(deviceId: wandId!, name: wandName ?? 'Canne'));
    ready = true;
    notifyListeners();
  }

  Future<void> login(String email, String password) async {
    api.baseUrl = server;
    await api.login(email.trim().toLowerCase(), password);
    final me = await api.me();
    if (me['role'] != 'operator') {
      api.token = null;
      throw ApiException(403, 'Cette application est réservée aux opérateurs Ghalogram.');
    }
    user = me;
    (await SharedPreferences.getInstance()).setString('token', api.token!);
    notifyListeners();
  }

  Future<void> logout() async {
    api.token = null;
    user = null;
    (await SharedPreferences.getInstance()).remove('token');
    notifyListeners();
  }

  Future<void> setSource(MeasureSource s) async {
    source = s;
    notifyListeners();
    (await SharedPreferences.getInstance()).setString('source', s.name);
  }

  Future<void> setDark(bool value) async {
    dark = value;
    notifyListeners();
    (await SharedPreferences.getInstance()).setBool('dark', value);
  }

  Future<void> setServer(String value) async {
    server = value.trim();
    api.baseUrl = server;
    (await SharedPreferences.getInstance()).setString('server', server);
    notifyListeners();
  }

  // ------------------------------------------------------------------ wand
  /// Uses [w] as the paired wand (tests, or a wand created elsewhere).
  @visibleForTesting
  void attachWand(WandLink w) => _attach(w);

  void _attach(WandLink w) {
    _wandSub?.cancel();
    wand = w;
    _wandSub = w.states.listen((_) => notifyListeners());
  }

  /// Pairs and connects a wand found by the scanner; it is remembered for next time.
  Future<void> pairWand(WandCandidate c) async {
    await wand?.disconnect();
    _attach(BleWand(deviceId: c.id, name: c.name));
    wandId = c.id;
    wandName = c.name;
    final p = await SharedPreferences.getInstance();
    await p.setString('wandId', c.id);
    await p.setString('wandName', c.name);
    notifyListeners();
    await wand!.connect();
  }

  Future<void> connectWand() async {
    final w = wand;
    if (w == null || w.connected || w.state == WandState.connecting) return;
    await w.connect();
  }

  Future<void> forgetWand() async {
    await wand?.disconnect();
    await _wandSub?.cancel();
    wand = null;
    wandId = null;
    wandName = null;
    final p = await SharedPreferences.getInstance();
    await p.remove('wandId');
    await p.remove('wandName');
    notifyListeners();
  }
}

class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState state, required super.child}) : super(notifier: state);

  static AppState of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<AppScope>()!.notifier!;

  /// Same state, without rebuilding the caller when it changes (for use in callbacks).
  static AppState read(BuildContext context) => context.getInheritedWidgetOfExactType<AppScope>()!.notifier!;
}
