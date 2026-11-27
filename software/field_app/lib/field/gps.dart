import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:geolocator/geolocator.dart';

enum GpsState { off, denied, searching, weak, good }

/// Phone GPS, shared by the whole app. The walk sends one `gps_fix` per second to the wand
/// (contract §3); the preparation screen checks the fix is precise enough before starting.
class GpsService extends ChangeNotifier {
  static const goodAccuracyM = 6.0;

  Position? last;
  GpsState state = GpsState.off;
  StreamSubscription<Position>? _sub;
  int _listeners = 0;

  double? get accuracy => last?.accuracy;
  bool get ready => state == GpsState.good || state == GpsState.weak;

  /// Starts listening (counted: call [release] once per [acquire]).
  Future<void> acquire() async {
    _listeners++;
    if (_sub != null) return;
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        _set(GpsState.off);
        return;
      }
      var p = await Geolocator.checkPermission();
      if (p == LocationPermission.denied) p = await Geolocator.requestPermission();
      if (p == LocationPermission.denied || p == LocationPermission.deniedForever) {
        _set(GpsState.denied);
        return;
      }
      _set(GpsState.searching);
      _sub = Geolocator.getPositionStream(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.best, distanceFilter: 0),
      ).listen((pos) {
        last = pos;
        _set(pos.accuracy <= goodAccuracyM ? GpsState.good : GpsState.weak);
      }, onError: (_) => _set(GpsState.searching));
    } catch (_) {
      _set(GpsState.off);
    }
  }

  void release() {
    _listeners = (_listeners - 1).clamp(0, 1 << 20);
    if (_listeners == 0) {
      _sub?.cancel();
      _sub = null;
      if (state != GpsState.denied) _set(GpsState.off);
    }
  }

  /// Opens the system screen that turns location on or grants the permission.
  Future<void> openSettings() =>
      state == GpsState.denied ? Geolocator.openAppSettings() : Geolocator.openLocationSettings();

  /// Fields of a `gps_fix` message, or null without a fix.
  Map<String, dynamic>? fix() {
    final p = last;
    if (p == null) return null;
    return {
      'lat': p.latitude, 'lon': p.longitude, 'acc_m': double.parse(p.accuracy.toStringAsFixed(1)),
      'speed_mps': p.speed < 0 ? 0.0 : double.parse(p.speed.toStringAsFixed(2)),
      'heading_deg': p.heading < 0 ? 0.0 : double.parse(p.heading.toStringAsFixed(1)),
    };
  }

  void _set(GpsState s) {
    state = s;
    notifyListeners();
  }
}
