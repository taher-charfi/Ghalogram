import 'package:flutter/material.dart';

import '../theme.dart';

const faceLabel = {'alley': 'côté allée', 'row': 'côté rang'};
const levelLabel = {'low': 'bas', 'mid': 'milieu', 'high': 'haut'};

/// The canopy seen from the alley: two faces × three levels. The drawn part glows orange and fills up
/// as the wand covers it.
class TreeParts extends StatelessWidget {
  const TreeParts({super.key, required this.face, required this.level, required this.coverage});
  final String face, level;
  final double coverage;

  @override
  Widget build(BuildContext context) => AspectRatio(
        aspectRatio: 1.3,
        child: TweenAnimationBuilder<double>(
          tween: Tween(end: coverage),
          duration: const Duration(milliseconds: 380),
          curve: Curves.easeOutCubic,
          builder: (context, v, _) => CustomPaint(painter: _TreePainter(face, level, v, context.c)),
        ),
      );
}

class _TreePainter extends CustomPainter {
  _TreePainter(this.face, this.level, this.coverage, this.c);
  final String face, level;
  final double coverage;
  final Gh c;

  TextPainter _t(String s, Color col, FontWeight w) => TextPainter(
      text: TextSpan(text: s, style: TextStyle(fontFamily: font, fontSize: 11.5, color: col, fontWeight: w)),
      textDirection: TextDirection.ltr)
    ..layout();

  @override
  void paint(Canvas canvas, Size s) {
    const labelW = 52.0, top = 24.0, bottomPad = 30.0;
    final canopy = Rect.fromLTRB(labelW, top, s.width - 6, s.height - bottomPad);
    final shape = RRect.fromRectAndRadius(canopy, Radius.circular(canopy.height * .46));

    // trunk + soft shadow
    final trunk = RRect.fromRectAndRadius(
        Rect.fromCenter(center: Offset(canopy.center.dx, canopy.bottom + 13), width: 16, height: 28), const Radius.circular(6));
    canvas.drawOval(Rect.fromCenter(center: Offset(canopy.center.dx, s.height - 3), width: canopy.width * .55, height: 8),
        Paint()..color = c.shadow);
    canvas.drawRRect(trunk, Paint()..color = const Color(0xFF8A6A4A));

    // canopy
    canvas.drawRRect(shape.shift(const Offset(0, 6)), Paint()..color = c.shadow);
    canvas.save();
    canvas.clipRRect(shape);
    canvas.drawRect(canopy, Paint()
      ..shader = LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [c.lime, c.leaf, c.green])
          .createShader(canopy));
    const faces = ['alley', 'row'], levels = ['high', 'mid', 'low'];
    final cw = canopy.width / 2, ch = canopy.height / 3;
    for (var fi = 0; fi < 2; fi++) {
      for (var li = 0; li < 3; li++) {
        final r = Rect.fromLTWH(canopy.left + fi * cw, canopy.top + li * ch, cw, ch).deflate(3);
        final on = faces[fi] == face && levels[li] == level;
        if (!on) {
          canvas.drawRRect(RRect.fromRectAndRadius(r, const Radius.circular(12)), Paint()..color = Colors.white.withValues(alpha: .14));
          continue;
        }
        canvas.drawRRect(RRect.fromRectAndRadius(r, const Radius.circular(12)), Paint()..color = Colors.white.withValues(alpha: .92));
        final h = r.height * coverage.clamp(0, 1);
        canvas.save();
        canvas.clipRRect(RRect.fromRectAndRadius(r, const Radius.circular(12)));
        canvas.drawRect(Rect.fromLTRB(r.left, r.bottom - h, r.right, r.bottom), Paint()
          ..shader = LinearGradient(begin: Alignment.bottomCenter, end: Alignment.topCenter,
              colors: coverage >= 1 ? [c.green, c.leaf] : [c.orangeDeep, c.orange]).createShader(r));
        canvas.restore();
        canvas.drawRRect(RRect.fromRectAndRadius(r.inflate(1.5), const Radius.circular(13)), Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3
          ..color = coverage >= 1 ? c.green : c.orange);
      }
    }
    canvas.restore();

    for (var li = 0; li < 3; li++) {
      final on = levels[li] == level;
      final tp = _t(levelLabel[levels[li]]!, on ? c.orangeDeep : c.ink3, on ? FontWeight.w600 : FontWeight.w500);
      tp.paint(canvas, Offset(0, canopy.top + li * ch + ch / 2 - tp.height / 2));
    }
    for (var fi = 0; fi < 2; fi++) {
      final on = faces[fi] == face;
      final tp = _t(faceLabel[faces[fi]]!, on ? c.orangeDeep : c.ink3, on ? FontWeight.w600 : FontWeight.w500);
      tp.paint(canvas, Offset(canopy.left + fi * cw + cw / 2 - tp.width / 2, 2));
    }
  }

  @override
  bool shouldRepaint(_TreePainter old) => old.coverage != coverage || old.face != face || old.level != level;
}
