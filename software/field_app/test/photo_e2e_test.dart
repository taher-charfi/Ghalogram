// End-to-end photo flow against a running server: the app's own CameraWand and SessionRecorder take one
// photo per tree along the drawn route, photograph the drawn parts up close, then upload the session.
// Run with the API started (demo data seeded):
//   flutter test test/photo_e2e_test.dart --dart-define=GHALO_SERVER=http://localhost:8000
@Tags(['e2e'])
library;

import 'dart:io';
import 'dart:math' as math;
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:ghalogram_field/api.dart';
import 'package:ghalogram_field/session/recorder.dart';
import 'package:ghalogram_field/session/route_planner.dart';
import 'package:ghalogram_field/wand/camera_wand.dart';

const server = String.fromEnvironment('GHALO_SERVER');

/// A small valid PNG with random pixels, so every "photo" is different (and gets different analysis).
Uint8List photo(math.Random rng) {
  const w = 200, h = 160;
  final raw = BytesBuilder();
  for (var y = 0; y < h; y++) {
    raw.addByte(0);
    for (var x = 0; x < w; x++) {
      raw.add([40 + rng.nextInt(60), 110 + rng.nextInt(90), 40 + rng.nextInt(50)]);
    }
  }
  final idat = ZLibCodec().encode(raw.toBytes());
  Uint8List chunk(String type, List<int> data) {
    final b = BytesBuilder()
      ..add((ByteData(4)..setUint32(0, data.length)).buffer.asUint8List())
      ..add(type.codeUnits)
      ..add(data);
    final crcIn = [...type.codeUnits, ...data];
    var c = 0xFFFFFFFF;
    for (final byte in crcIn) {
      c ^= byte;
      for (var k = 0; k < 8; k++) {
        c = (c & 1) != 0 ? 0xEDB88320 ^ (c >> 1) : c >> 1;
      }
    }
    b.add((ByteData(4)..setUint32(0, c ^ 0xFFFFFFFF)).buffer.asUint8List());
    return b.toBytes();
  }

  final ihdr = (ByteData(13)
        ..setUint32(0, w)
        ..setUint32(4, h)
        ..setUint8(8, 8)
        ..setUint8(9, 2))
      .buffer
      .asUint8List();
  return Uint8List.fromList([137, 80, 78, 71, 13, 10, 26, 10, ...chunk('IHDR', ihdr), ...chunk('IDAT', idat), ...chunk('IEND', [])]);
}

/// Orchard photos from test/fixtures/photos (made by software/mock/tree_photos.py), used in turn.
final _fixtures = Directory('test/fixtures/photos').existsSync()
    ? (Directory('test/fixtures/photos').listSync().whereType<File>().toList()..sort((a, b) => a.path.compareTo(b.path)))
    : <File>[];
var _treeI = 0, _closeI = 0;
Uint8List treePhoto(math.Random rng) {
  final t = _fixtures.where((f) => f.path.contains('tree_')).toList();
  return t.isEmpty ? photo(rng) : t[_treeI++ % t.length].readAsBytesSync();
}

Uint8List closePhoto(math.Random rng) {
  final c = _fixtures.where((f) => f.path.contains('close_')).toList();
  return c.isEmpty ? photo(rng) : c[_closeI++ % c.length].readAsBytesSync();
}

void main() {
  test('one photo per tree becomes a sealed report with its photos', () async {
    HttpOverrides.global = null; // real network
    final api = ApiClient(server);
    await api.login('amine@ghalogram.tn', 'ghalogram-demo-2026');
    final me = await api.me();
    final visits = await api.visits();
    final visit = visits.firstWhere((v) => v.consent);
    await api.startVisit(visit.id);
    final plan = await api.plan(visit.orchard.code);
    final wand = CameraWand(api: api, plan: plan);
    final rec = SessionRecorder(visit: visit, plan: plan, wand: wand, operatorId: me['id'], planned: planSession(plan));
    await rec.start();

    final rng = math.Random(7);
    var trees = 0, sweeps = 0;
    while (!wand.routeDone) {
      final shot = await wand.captureTree(treePhoto(rng));
      trees++;
      if (shot.stopDrawn) {
        await wand.captureSweep(closePhoto(rng));
        sweeps++;
      }
    }
    await rec.finish();
    expect(trees, rec.treesExpected);
    expect(sweeps, greaterThanOrEqualTo(3));

    final report = await api.uploadSession(rec.bundle());
    // ignore: avoid_print
    print('report ${report.code} · ${report.kg} kg (${report.kgLow}–${report.kgHigh}) · grade ${report.grade} · '
        '$trees tree photos, $sweeps close photos · ${report.shareUrl}');
    expect(report.kg, greaterThan(0));

    final doc = await HttpClient().getUrl(Uri.parse('$server/public/reports/${Uri.parse(report.shareUrl).pathSegments.last}'))
        .then((r) => r.close())
        .then((r) => r.transform(const SystemEncoding().decoder).join());
    expect(doc, contains('"photos"'));
  }, skip: server.isEmpty ? 'set --dart-define=GHALO_SERVER=… to run against a live server' : false,
      timeout: const Timeout(Duration(minutes: 5)));

  test('a refused session is resumed, completed and accepted', () async {
    HttpOverrides.global = null;
    final api = ApiClient(server);
    await api.login('amine@ghalogram.tn', 'ghalogram-demo-2026');
    final me = await api.me();
    final visit = (await api.visits()).firstWhere((v) => v.consent);
    await api.startVisit(visit.id);
    final plan = await api.plan(visit.orchard.code);
    final wand = CameraWand(api: api, plan: plan);
    final rec = SessionRecorder(visit: visit, plan: plan, wand: wand, operatorId: me['id'], planned: planSession(plan));
    await rec.start();
    final rng = math.Random(11);

    // stop early: a few trees, fewer than 3 random stops
    while (wand.shots.where((s) => s.kind == 'tree').length < 4) {
      final shot = await wand.captureTree(treePhoto(rng));
      if (shot.stopDrawn) await wand.captureSweep(closePhoto(rng));
      if (rec.stopsDone >= 2) break;
    }
    await rec.finish();
    expect(rec.stopsDone, lessThan(SessionRecorder.minStops));
    final refused = await api.uploadSession(rec.bundle()).then<Object>((r) => r, onError: (Object e) => e);
    expect(refused, isA<ApiException>());
    expect((refused as ApiException).status, 422);

    // the operator resumes the same session and completes the route
    await rec.resume();
    while (!wand.routeDone) {
      final shot = await wand.captureTree(treePhoto(rng));
      if (shot.stopDrawn) await wand.captureSweep(closePhoto(rng));
    }
    await rec.finish();
    final report = await api.uploadSession(rec.bundle());
    // ignore: avoid_print
    print('resumed session sealed: ${report.code} · ${report.kg} kg · ${rec.stopsDone} stops');
    expect(report.kg, greaterThan(0));
  }, skip: server.isEmpty ? 'set --dart-define=GHALO_SERVER=… to run against a live server' : false,
      timeout: const Timeout(Duration(minutes: 5)));
}
