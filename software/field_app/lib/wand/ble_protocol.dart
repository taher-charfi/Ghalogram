import 'dart:convert';

/// BLE transport of the data contract (contract §1.1).
///
/// The wand exposes one GATT service with three characteristics:
/// - RX   (phone → wand, write with response): NDJSON bytes written by the phone.
/// - TX   (wand → phone, notify): NDJSON bytes sent by the wand.
/// - INFO (read): one JSON object {serial, firmware, model_versions, protocol}.
///
/// Both directions are a plain NDJSON byte stream: one JSON message per line, `\n` terminated.
/// A BLE packet may carry part of a line, or several lines; the receiver buffers bytes and splits on `\n`.
class GhaloBle {
  static const serviceUuid = '6a1f0001-8e2b-4c39-9d7a-47484c4f0001';
  static const rxUuid = '6a1f0002-8e2b-4c39-9d7a-47484c4f0001';
  static const txUuid = '6a1f0003-8e2b-4c39-9d7a-47484c4f0001';
  static const infoUuid = '6a1f0004-8e2b-4c39-9d7a-47484c4f0001';

  /// Wands advertise a local name starting with this prefix, followed by the serial (e.g. `GH-W-0042`).
  static const namePrefix = 'GH-W';

  static const desiredMtu = 247;
  static const protocol = '1.0';
}

/// Reassembles NDJSON lines from arbitrary BLE packets.
class NdjsonDecoder {
  final _buf = <int>[];

  /// Feeds one packet; returns the complete messages it closed. Lines that are not JSON objects are
  /// reported through [onError] and skipped.
  List<Map<String, dynamic>> add(List<int> packet, {void Function(String line, Object error)? onError}) {
    final out = <Map<String, dynamic>>[];
    for (final b in packet) {
      if (b != 0x0A) {
        _buf.add(b);
        continue;
      }
      if (_buf.isEmpty) continue;
      final line = utf8.decode(_buf, allowMalformed: true).trim();
      _buf.clear();
      if (line.isEmpty) continue;
      try {
        final m = jsonDecode(line);
        if (m is Map<String, dynamic>) {
          out.add(m);
        } else {
          onError?.call(line, const FormatException('not a JSON object'));
        }
      } catch (e) {
        onError?.call(line, e);
      }
    }
    if (_buf.length > 16 * 1024) _buf.clear(); // a line can never be that long (≤ 2 KB per message)
    return out;
  }

  void reset() => _buf.clear();
}

/// Splits one message into packets of at most [payload] bytes, newline included.
List<List<int>> ndjsonPackets(Map<String, dynamic> message, int payload) {
  final bytes = utf8.encode('${jsonEncode(message)}\n');
  return [for (var i = 0; i < bytes.length; i += payload) bytes.sublist(i, i + payload > bytes.length ? bytes.length : i + payload)];
}
