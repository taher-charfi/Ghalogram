import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';

/// Orchard plan seen from above: zones, satellite tree positions and the drawn route. During the walk,
/// counted trees glow from lime (few fruit) to orange (many), swept trees get a ring and the current
/// tree a halo.
class OrchardMap extends StatelessWidget {
  const OrchardMap({super.key, required this.plan, required this.route, this.counts = const {},
      this.swept = const {}, this.current, this.currentSection = -1, this.doneSections = const {}, this.aspect = 1.25});

  final Orchard plan;
  final List route;
  final Map<int, int> counts;
  final Set<int> swept;
  final int? current;
  final int currentSection;
  final Set<int> doneSections;
  final double aspect;

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return AspectRatio(
      aspectRatio: aspect,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(26),
        child: DecoratedBox(
          decoration: BoxDecoration(
            gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight,
                colors: dark ? [const Color(0xFF15301F), const Color(0xFF0E2416)] : [const Color(0xFFE3F0D6), const Color(0xFFCFE5BF)]),
          ),
          child: CustomPaint(painter: _MapPainter(plan, route, counts, swept, current, currentSection, doneSections, c, dark)),
        ),
      ),
    );
  }
}

class _MapPainter extends CustomPainter {
  _MapPainter(this.plan, this.route, this.counts, this.swept, this.current, this.currentSection, this.doneSections, this.c, this.dark);
  final Orchard plan;
  final List route;
  final Map<int, int> counts;
  final Set<int> swept;
  final int? current, currentSection;
  final Set<int> doneSections;
  final Gh c;
  final bool dark;

  TextPainter _text(String t, double size, Color col, {FontWeight w = FontWeight.w600}) => TextPainter(
      text: TextSpan(text: t, style: TextStyle(fontFamily: font, fontSize: size, color: col, fontWeight: w)),
      textDirection: TextDirection.ltr)
    ..layout();

  @override
  void paint(Canvas canvas, Size size) {
    final pos = plan.treePositions;
    if (pos.isEmpty) {
      final tp = _text('Positions des arbres indisponibles', 12, c.ink3, w: FontWeight.w500);
      tp.paint(canvas, size.center(Offset(-tp.width / 2, -tp.height / 2)));
      return;
    }
    final lat0 = plan.lat ?? (pos.first['lat'] as num).toDouble();
    final lon0 = plan.lon ?? (pos.first['lon'] as num).toDouble();
    final cosLat = math.cos(lat0 * math.pi / 180);
    Offset local(num lat, num lon) => Offset((lon - lon0) * 111320 * cosLat, -(lat - lat0) * 111320);

    final pts = [for (final t in pos) local(t['lat'], t['lon'])];
    final minX = pts.map((p) => p.dx).reduce(math.min), maxX = pts.map((p) => p.dx).reduce(math.max);
    final minY = pts.map((p) => p.dy).reduce(math.min), maxY = pts.map((p) => p.dy).reduce(math.max);
    const padL = 44.0, padR = 20.0, padT = 24.0, padB = 22.0;
    final s = math.min((size.width - padL - padR) / math.max(1, maxX - minX), (size.height - padT - padB) / math.max(1, maxY - minY));
    final ox = padL + ((size.width - padL - padR) - (maxX - minX) * s) / 2;
    final oy = padT + ((size.height - padT - padB) - (maxY - minY) * s) / 2;
    Offset tr(Offset p) => Offset(ox + (p.dx - minX) * s, oy + (p.dy - minY) * s);

    // zones: soft rounded bands with a round label
    final byZone = <String, List<Offset>>{};
    for (var i = 0; i < pos.length; i++) {
      final z = pos[i]['zone'];
      if (z != null) byZone.putIfAbsent('$z', () => []).add(tr(pts[i]));
    }
    var zi = 0;
    for (final e in byZone.entries) {
      final xs = e.value.map((p) => p.dx), ys = e.value.map((p) => p.dy);
      final r = Rect.fromLTRB(xs.reduce(math.min) - 8, ys.reduce(math.min) - 7, xs.reduce(math.max) + 8, ys.reduce(math.max) + 7);
      canvas.drawRRect(RRect.fromRectAndRadius(r, const Radius.circular(14)),
          Paint()..color = Colors.white.withValues(alpha: dark ? (zi.isEven ? .05 : .03) : (zi.isEven ? .55 : .32)));
      zi++;
      final tp = _text(e.key, 11, Colors.white);
      final chip = Offset(r.left - 18, r.center.dy);
      canvas.drawCircle(chip, 12, Paint()..color = c.green);
      tp.paint(canvas, chip - Offset(tp.width / 2, tp.height / 2));
    }

    // route
    for (final r in route) {
      final st = r['start'], en = r['end'];
      if (st == null || en == null) continue;
      final a = tr(local(st['lat'], st['lon'])), b = tr(local(en['lat'], en['lon']));
      final sid = r['section_id'] as int;
      final done = doneSections.contains(sid), now = sid == currentSection;
      if (now) {
        canvas.drawLine(a, b, Paint()
          ..color = c.orange.withValues(alpha: .28)
          ..strokeWidth = 14
          ..strokeCap = StrokeCap.round);
      }
      final paint = Paint()
        ..color = done ? c.green : c.orange
        ..strokeWidth = now ? 5 : 3.6
        ..strokeCap = StrokeCap.round;
      if (done || now) {
        canvas.drawLine(a, b, paint);
      } else {
        final len = (b - a).distance;
        for (double d = 0; d < len; d += 10) {
          canvas.drawLine(Offset.lerp(a, b, d / len)!, Offset.lerp(a, b, math.min(1, (d + 5) / len))!, paint);
        }
      }
    }

    // trees
    final maxCount = counts.isEmpty ? 1 : counts.values.reduce(math.max);
    final minCount = counts.isEmpty ? 0 : counts.values.reduce(math.min);
    final rad = math.max(1.8, math.min(3.8, s * 1.15));
    final idle = dark ? const Color(0xFF2F5A3A) : const Color(0xFF9CC48A);
    for (var i = 0; i < pts.length; i++) {
      final p = tr(pts[i]);
      final n = counts[i];
      if (n == null) {
        canvas.drawCircle(p, rad * .85, Paint()..color = idle);
        continue;
      }
      final t = maxCount == minCount ? .5 : (n - minCount) / (maxCount - minCount);
      canvas.drawCircle(p, rad * 1.05, Paint()..color = Color.lerp(c.lime, c.orange, t)!);
      if (swept.contains(i)) {
        canvas.drawCircle(p, rad + 3, Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.8
          ..color = dark ? Colors.white : c.forest);
      }
    }
    if (current != null && current! < pts.length) {
      final p = tr(pts[current!]);
      canvas.drawCircle(p, rad + 11, Paint()..color = c.orange.withValues(alpha: .22));
      canvas.drawCircle(p, rad + 5, Paint()..color = c.orange.withValues(alpha: .4));
      canvas.drawCircle(p, rad + 1.5, Paint()..color = Colors.white);
      canvas.drawCircle(p, rad, Paint()..color = c.orangeDeep);
    }

    // section numbers, in walking order
    for (var k = 0; k < route.length; k++) {
      final r = route[k];
      final st = r['start'];
      if (st == null) continue;
      final a = tr(local(st['lat'], st['lon']));
      final sid = r['section_id'] as int;
      final done = doneSections.contains(sid);
      final center = a.translate(-2, -12);
      canvas.drawCircle(center, 9.5, Paint()..color = Colors.white);
      canvas.drawCircle(center, 8, Paint()..color = done ? c.green : c.orange);
      if (!done) {
        final tp = _text('${k + 1}', 9.5, Colors.white);
        tp.paint(canvas, center - Offset(tp.width / 2, tp.height / 2));
      } else {
        canvas.drawPath(Path()
          ..moveTo(center.dx - 3.5, center.dy)
          ..lineTo(center.dx - 1, center.dy + 2.6)
          ..lineTo(center.dx + 3.8, center.dy - 2.6), Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 1.8
          ..strokeCap = StrokeCap.round
          ..color = Colors.white);
      }
    }

    // compass
    final na = Offset(size.width - 22, 22);
    canvas.drawCircle(na, 13, Paint()..color = Colors.white.withValues(alpha: dark ? .12 : .85));
    canvas.drawPath(Path()
      ..moveTo(na.dx, na.dy - 8)
      ..lineTo(na.dx + 4.5, na.dy + 3)
      ..lineTo(na.dx - 4.5, na.dy + 3)
      ..close(), Paint()..color = c.orange);
    final n = _text('N', 7.5, dark ? Colors.white : c.forest);
    n.paint(canvas, Offset(na.dx - n.width / 2, na.dy + 2));
  }

  @override
  bool shouldRepaint(covariant _MapPainter old) => true;
}

/// Decorative aerial thumbnail of an orchard (rows of trees), unique per orchard code.
class OrchardThumb extends StatelessWidget {
  const OrchardThumb({super.key, required this.seed, this.size = 76});
  final String seed;
  final double size;
  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(22),
        child: SizedBox(width: size, height: size, child: CustomPaint(painter: _ThumbPainter(seed.hashCode, context.c))),
      );
}

class _ThumbPainter extends CustomPainter {
  _ThumbPainter(this.seed, this.c);
  final int seed;
  final Gh c;
  @override
  void paint(Canvas canvas, Size s) {
    final rng = math.Random(seed);
    canvas.drawRect(Offset.zero & s, Paint()
      ..shader = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [c.leaf, c.forest])
          .createShader(Offset.zero & s));
    canvas.save();
    canvas.translate(s.width / 2, s.height / 2);
    canvas.rotate(-0.5 + rng.nextDouble() * .3);
    canvas.translate(-s.width, -s.height);
    const gap = 11.0;
    final lit = rng.nextInt(5) + 7;
    for (var r = 0; r < 2 * s.height / gap; r++) {
      for (var i = 0; i < 2 * s.width / gap; i++) {
        final on = r == lit && i % 3 != 0;
        canvas.drawCircle(Offset(i * gap + (r.isOdd ? gap / 2 : 0), r * gap), on ? 3.6 : 3.1 + rng.nextDouble() * .8,
            Paint()..color = on ? c.orange : Color.lerp(c.lime, c.leaf, rng.nextDouble())!.withValues(alpha: .9));
      }
    }
    canvas.restore();
    canvas.drawRect(Offset.zero & s, Paint()
      ..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter,
          colors: [Colors.white.withValues(alpha: .14), Colors.black.withValues(alpha: .2)]).createShader(Offset.zero & s));
  }

  @override
  bool shouldRepaint(_ThumbPainter o) => o.seed != seed;
}
