import 'dart:convert';

import 'package:crypto/crypto.dart';

/// Stop draw, method `sha256-v1` (data contract §5 and §10.5), shared by the phone-camera mode.
///
/// A pure function of (seed, tree_id): the wand, the phone and the backend get the same u and part in any
/// language, so anyone holding the bundle can check that the stops were drawn, not picked by hand.
/// Nothing is rounded: `pi_tree`, `pi_part` and `draw_u` are sent as computed.
const drawMethod = 'sha256-v1';
const drawFaces = ['alley', 'row'];
const drawLevels = ['low', 'mid', 'high'];
const piPart = 1 / 6;

/// (u, part) for one tree: u is an exact double in [0, 1), part is uniform among the 6 parts.
({double u, String face, String level}) drawUPart(int seed, int treeId) {
  final h = sha256.convert(utf8.encode('ghalogram-draw-v1:$seed:$treeId')).bytes;
  // unsigned 32-bit big-endian, with arithmetic only (no 32-bit signed bit operations on the web)
  int be32(int i) => h[i] * 16777216 + h[i + 1] * 65536 + h[i + 2] * 256 + h[i + 3];
  // first 8 bytes big-endian >> 11, i.e. the top 53 bits: hi * 2^21 + (lo >> 11), exact below 2^53
  final x = be32(0) * 2097152 + be32(4) ~/ 2048;
  final u = x / 9007199254740992; // 2^53
  final k = be32(8) % 6;
  return (u: u, face: drawFaces[k ~/ 3], level: drawLevels[k % 3]);
}

/// clamp(base_rate * walk / mean, pi_min, pi_max); a zero mean (no fruit seen yet) counts as ratio 1.
double drawPiTree(Map<String, dynamic> policy, int walkCount, double meanWalkSoFar) {
  final ratio = meanWalkSoFar > 0 ? walkCount / meanWalkSoFar : 1.0;
  final p = (policy['base_rate'] as num).toDouble() * ratio;
  final lo = (policy['pi_min'] as num).toDouble(), hi = (policy['pi_max'] as num).toDouble();
  return p < lo ? lo : (p > hi ? hi : p);
}

/// The `stop_request` body (without `stop_id`) if this tree is drawn, else null.
/// [walksSoFar] holds the walk counts of every tree observed in the session, this one included.
Map<String, dynamic>? drawStop(Map<String, dynamic> policy, int seed, int treeId, int walkCount, List<int> walksSoFar,
    int stopsDrawn) {
  final maxStops = (policy['max_stops'] as num?)?.toInt() ?? 30;
  if (stopsDrawn >= maxStops) return null;
  final mean = walksSoFar.isEmpty ? 0.0 : walksSoFar.reduce((a, b) => a + b) / walksSoFar.length;
  final pi = drawPiTree(policy, walkCount, mean);
  final d = drawUPart(seed, treeId);
  if (d.u >= pi) return null;
  return {
    'tree_id': treeId, 'part': {'face': d.face, 'level': d.level}, 'pi_tree': pi, 'pi_part': piPart, 'draw_u': d.u,
    'draw_method': drawMethod,
  };
}
