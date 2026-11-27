import 'dart:async';

enum WandState { disconnected, connecting, connected, lost }

/// Link between the phone and the wand (data contract v1.0). The real implementation is [BleWand];
/// tests use their own fake.
abstract class WandLink {
  String get name;
  String get serial;
  String get firmware;
  Map<String, String> get modelVersions;

  /// Messages sent by the wand, decoded, in order.
  Stream<Map<String, dynamic>> get messages;

  /// Connection changes; the current value is [state].
  Stream<WandState> get states;
  WandState get state;
  bool get connected => state == WandState.connected;

  /// Gaps detected in the wand's `seq` numbers; the session asks for a resend.
  Stream<({int from, int to})> get gaps;

  /// Last `status` message received (battery, temperature, mode, warnings), if any.
  Map<String, dynamic>? get lastStatus;

  /// Received signal strength in dBm, when known.
  int? get rssi;

  Future<void> connect();
  Future<void> send(Map<String, dynamic> message);
  Future<void> disconnect();
}
