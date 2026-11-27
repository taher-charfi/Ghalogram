import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../theme.dart';

// ------------------------------------------------------------------ formatting

String tonnes(double kg) => (kg / 1000).toStringAsFixed(1).replaceAll('.', ',');

String thousands(num n) {
  final s = n.round().abs().toString();
  final b = StringBuffer(n < 0 ? '−' : '');
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) b.write(' ');
    b.write(s[i]);
  }
  return b.toString();
}

String two(int n) => n.toString().padLeft(2, '0');
String clock(Duration d) => '${two(d.inMinutes)}:${two(d.inSeconds % 60)}';
String dec(double v, int d) => v.toStringAsFixed(d).replaceAll('.', ',');

const _months = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const _days = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
String shortDate(DateTime d) => '${d.day} ${_months[d.month - 1]}';
String dayDate(DateTime d) => '${_days[d.weekday - 1]} ${d.day} ${_months[d.month - 1]}';

// ------------------------------------------------------------------ brand

/// The official Ghalogram mark (green shutter), optionally on a white disc for coloured backgrounds.
class GhLogo extends StatelessWidget {
  const GhLogo({super.key, this.size = 40, this.badge = false});
  final double size;
  final bool badge;
  @override
  Widget build(BuildContext context) {
    final img = Image.asset('assets/brand/logo_mark.png', width: size, height: size, filterQuality: FilterQuality.medium);
    if (!badge) return img;
    return Container(
      width: size * 1.45, height: size * 1.45,
      alignment: Alignment.center,
      decoration: BoxDecoration(color: Colors.white, shape: BoxShape.circle,
          boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: .18), blurRadius: 18, offset: const Offset(0, 6))]),
      child: img,
    );
  }
}

class Wordmark extends StatelessWidget {
  const Wordmark({super.key, this.color, this.size = 20});
  final Color? color;
  final double size;
  @override
  Widget build(BuildContext context) => Row(mainAxisSize: MainAxisSize.min, children: [
        GhLogo(size: size * 1.5),
        SizedBox(width: size * .45),
        Text('Ghalogram', style: headline(context, size, color: color ?? context.c.forest, weight: FontWeight.w600)),
      ]);
}

// ------------------------------------------------------------------ surfaces

/// Green gradient header with a soft aerial-orchard pattern, rounded at the bottom.
class GreenHero extends StatelessWidget {
  const GreenHero({super.key, required this.child, this.padding = const EdgeInsets.fromLTRB(20, 12, 20, 28), this.radius = 36});
  final Widget child;
  final EdgeInsets padding;
  final double radius;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return ClipRRect(
      borderRadius: BorderRadius.vertical(bottom: Radius.circular(radius)),
      child: Container(
        decoration: BoxDecoration(gradient: c.hero),
        child: Stack(children: [
          Positioned.fill(child: CustomPaint(painter: OrchardPattern(c.lime))),
          Padding(padding: padding, child: child),
        ]),
      ),
    );
  }
}

/// Rows of trees seen from above, fading out: the orchard behind every green header.
class OrchardPattern extends CustomPainter {
  OrchardPattern(this.color, {this.opacity = .16});
  final Color color;
  final double opacity;
  @override
  void paint(Canvas canvas, Size s) {
    canvas.save();
    canvas.translate(s.width * .55, -s.height * .15);
    canvas.rotate(-0.42);
    const gap = 22.0;
    for (var r = 0; r < (s.height * 1.6 / gap); r++) {
      for (var i = 0; i < (s.width * 1.4 / gap); i++) {
        final x = i * gap + (r.isOdd ? gap / 2 : 0), y = r * gap;
        final fade = (1 - (x / (s.width * 1.4))).clamp(0.0, 1.0);
        canvas.drawCircle(Offset(x, y), 4.2 + (i * 7 + r * 3) % 5 * .35,
            Paint()..color = color.withValues(alpha: opacity * fade));
      }
    }
    canvas.restore();
    // glow
    canvas.drawCircle(Offset(s.width * .9, s.height * .1), s.width * .5, Paint()
      ..shader = RadialGradient(colors: [color.withValues(alpha: .28), color.withValues(alpha: 0)])
          .createShader(Rect.fromCircle(center: Offset(s.width * .9, s.height * .1), radius: s.width * .5)));
  }

  @override
  bool shouldRepaint(OrchardPattern old) => old.color != color;
}

/// Frosted panel for content on top of the green hero.
class Glass extends StatelessWidget {
  const Glass({super.key, required this.child, this.padding = const EdgeInsets.all(16), this.radius = 24});
  final Widget child;
  final EdgeInsets padding;
  final double radius;
  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(radius),
        child: BackdropFilter(
          filter: ui.ImageFilter.blur(sigmaX: 14, sigmaY: 14),
          child: Container(
            padding: padding,
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: .13),
              borderRadius: BorderRadius.circular(radius),
              border: Border.all(color: Colors.white.withValues(alpha: .22)),
            ),
            child: child,
          ),
        ),
      );
}

/// White rounded card with a soft shadow.
class SoftCard extends StatelessWidget {
  const SoftCard({super.key, required this.child, this.padding = const EdgeInsets.all(18), this.radius = 26, this.color, this.onTap,
      this.gradient});
  final Widget child;
  final EdgeInsets padding;
  final double radius;
  final Color? color;
  final Gradient? gradient;
  final VoidCallback? onTap;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final box = Container(
      padding: padding,
      decoration: BoxDecoration(
          color: gradient == null ? (color ?? c.surface) : null, gradient: gradient,
          borderRadius: BorderRadius.circular(radius), boxShadow: c.soft),
      child: child,
    );
    if (onTap == null) return box;
    return Pressable(onTap: onTap!, child: box);
  }
}

/// Gives any child a gentle press-down scale.
class Pressable extends StatefulWidget {
  const Pressable({super.key, required this.child, required this.onTap});
  final Widget child;
  final VoidCallback onTap;
  @override
  State<Pressable> createState() => _PressableState();
}

class _PressableState extends State<Pressable> {
  bool _down = false;
  @override
  Widget build(BuildContext context) => GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapDown: (_) => setState(() => _down = true),
        onTapCancel: () => setState(() => _down = false),
        onTapUp: (_) => setState(() => _down = false),
        onTap: widget.onTap,
        child: AnimatedScale(scale: _down ? .97 : 1, duration: const Duration(milliseconds: 120), child: widget.child),
      );
}

/// Section title with an optional trailing action ("Voir tout").
class SectionTitle extends StatelessWidget {
  const SectionTitle(this.title, {super.key, this.trailing, this.padding = const EdgeInsets.fromLTRB(4, 26, 4, 12)});
  final String title;
  final Widget? trailing;
  final EdgeInsets padding;
  @override
  Widget build(BuildContext context) => Padding(
        padding: padding,
        child: Row(children: [Expanded(child: Text(title, style: headline(context, 18))), ?trailing]),
      );
}

// ------------------------------------------------------------------ status

enum Tone { neutral, ok, warn, bad, orange, glass }

(Color fg, Color bg) toneColors(BuildContext context, Tone tone) {
  final c = context.c;
  return switch (tone) {
    Tone.neutral => (c.ink2, c.surface2),
    Tone.ok => (c.green, c.limeSoft),
    Tone.warn => (c.warn, c.warnSoft),
    Tone.bad => (c.bad, c.badSoft),
    Tone.orange => (c.orangeDeep, c.orangeSoft),
    Tone.glass => (Colors.white, Colors.white.withValues(alpha: .16)),
  };
}

/// Rounded status chip with a dot or an icon.
class Chip2 extends StatelessWidget {
  const Chip2(this.text, {super.key, this.tone = Tone.neutral, this.icon, this.dot = false, this.solid = false});
  final String text;
  final Tone tone;
  final IconData? icon;
  final bool dot, solid;
  @override
  Widget build(BuildContext context) {
    final (fg, bg) = toneColors(context, tone);
    final f = solid ? Colors.white : fg;
    return Container(
      padding: EdgeInsets.fromLTRB(icon != null || dot ? 9 : 12, 6, 12, 6),
      decoration: BoxDecoration(color: solid ? fg : bg, borderRadius: BorderRadius.circular(99)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        if (dot) ...[Container(width: 7, height: 7, decoration: BoxDecoration(color: f, shape: BoxShape.circle)), const SizedBox(width: 6)],
        if (icon != null) ...[Icon(icon, size: 15, color: f), const SizedBox(width: 5)],
        Flexible(child: Text(text, maxLines: 1, overflow: TextOverflow.ellipsis,
            style: TextStyle(fontFamily: font, fontSize: 12.5, fontWeight: FontWeight.w600, color: f, height: 1.2))),
      ]),
    );
  }
}

/// Round icon in a tinted circle.
class IconBubble extends StatelessWidget {
  const IconBubble(this.icon, {super.key, this.tone = Tone.ok, this.size = 42});
  final IconData icon;
  final Tone tone;
  final double size;
  @override
  Widget build(BuildContext context) {
    final (fg, bg) = toneColors(context, tone);
    return Container(width: size, height: size, decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
        child: Icon(icon, size: size * .5, color: fg));
  }
}

/// Dark green circle with a diagonal arrow, as in "open this".
class ArrowButton extends StatelessWidget {
  const ArrowButton({super.key, this.onTap, this.size = 44, this.icon = Icons.north_east_rounded, this.light = false});
  final VoidCallback? onTap;
  final double size;
  final IconData icon;
  final bool light;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final w = Container(
      width: size, height: size,
      decoration: BoxDecoration(color: light ? Colors.white : c.forest, shape: BoxShape.circle),
      child: Icon(icon, size: size * .45, color: light ? c.forest : Colors.white),
    );
    return onTap == null ? w : Pressable(onTap: onTap!, child: w);
  }
}

/// Notice with icon on a soft tinted background.
class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.tone = Tone.warn, this.title, this.action, this.icon});
  final String text;
  final String? title;
  final Tone tone;
  final Widget? action;
  final IconData? icon;
  @override
  Widget build(BuildContext context) {
    final (fg, bg) = toneColors(context, tone);
    return Container(
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
      padding: const EdgeInsets.fromLTRB(14, 12, 12, 12),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(icon ?? (tone == Tone.bad ? Icons.error_outline_rounded : tone == Tone.ok ? Icons.check_circle_outline_rounded : Icons.info_outline_rounded),
            color: fg, size: 22),
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (title != null) ...[Text(title!, style: TextStyle(fontFamily: font, fontWeight: FontWeight.w600, color: fg, fontSize: 14)), const SizedBox(height: 2)],
            Text(text, style: body(context, size: 13.5, color: context.c.ink)),
          ]),
        ),
        if (action != null) ...[const SizedBox(width: 6), action!],
      ]),
    );
  }
}

// ------------------------------------------------------------------ figures

/// Number that counts up smoothly to [value].
class CountUp extends StatelessWidget {
  const CountUp(this.value, {super.key, required this.format, required this.style});
  final double value;
  final String Function(double) format;
  final TextStyle style;
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(end: value),
        duration: const Duration(milliseconds: 700),
        curve: Curves.easeOutCubic,
        builder: (_, v, _) => Text(format(v), style: style),
      );
}

/// Small stat with icon bubble, value and label.
class StatTile extends StatelessWidget {
  const StatTile({super.key, required this.icon, required this.value, required this.label, this.tone = Tone.ok, this.of});
  final IconData icon;
  final String value, label;
  final String? of;
  final Tone tone;
  @override
  Widget build(BuildContext context) => SoftCard(
        padding: const EdgeInsets.fromLTRB(14, 14, 12, 14),
        radius: 22,
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          IconBubble(icon, tone: tone, size: 36),
          const SizedBox(height: 12),
          Row(crossAxisAlignment: CrossAxisAlignment.baseline, textBaseline: TextBaseline.alphabetic, children: [
            Flexible(child: FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft,
                child: Text(value, style: figure(context, 22)))),
            if (of != null) Text(of!, style: caption(context)),
          ]),
          const SizedBox(height: 2),
          Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: caption(context)),
        ]),
      );
}

/// Glass stat for the green header.
class GlassStat extends StatelessWidget {
  const GlassStat(this.label, this.value, {super.key, this.icon});
  final String label, value;
  final IconData? icon;
  @override
  Widget build(BuildContext context) => Glass(
        radius: 20,
        padding: const EdgeInsets.fromLTRB(12, 10, 10, 11),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            if (icon != null) ...[Icon(icon, size: 14, color: Colors.white70), const SizedBox(width: 5)],
            Flexible(child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis,
                style: caption(context, color: Colors.white.withValues(alpha: .75), size: 11.5))),
          ]),
          const SizedBox(height: 4),
          Text(value, maxLines: 1, overflow: TextOverflow.ellipsis,
              style: figure(context, 17, color: Colors.white, weight: FontWeight.w600)),
        ]),
      );
}

/// Range of the estimate: rounded track, orange 90 % band, white knob on the estimate.
class RangeBar extends StatelessWidget {
  const RangeBar({super.key, required this.kg, required this.low, required this.high, this.min, this.max, this.onDark = false});
  final double kg, low, high;
  final double? min, max;
  final bool onDark;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final a = min ?? low - (high - low) * .8, b = max ?? high + (high - low) * .8;
    return LayoutBuilder(builder: (context, box) {
      double x(double v) => ((v.clamp(a, b) - a) / (b - a)) * box.maxWidth;
      final track = onDark ? Colors.white.withValues(alpha: .18) : c.surface2;
      final lbl = caption(context, color: onDark ? Colors.white70 : c.ink3, size: 11.5);
      return SizedBox(
        height: 52,
        child: Stack(clipBehavior: Clip.none, children: [
          Positioned(left: 0, right: 0, top: 14,
              child: Container(height: 12, decoration: BoxDecoration(color: track, borderRadius: BorderRadius.circular(12)))),
          TweenAnimationBuilder<double>(
            tween: Tween(begin: 0, end: 1),
            duration: const Duration(milliseconds: 800),
            curve: Curves.easeOutCubic,
            builder: (_, t, _) => Positioned(
              left: x(low), top: 14, width: math.max(10, (x(high) - x(low)) * t),
              child: Container(height: 12, decoration: BoxDecoration(gradient: c.orangeGradient, borderRadius: BorderRadius.circular(12))),
            ),
          ),
          AnimatedPositioned(
            duration: const Duration(milliseconds: 500),
            curve: Curves.easeOutCubic,
            left: x(kg) - 13, top: 7,
            child: Container(
              width: 26, height: 26,
              decoration: BoxDecoration(color: Colors.white, shape: BoxShape.circle,
                  border: Border.all(color: c.green, width: 5),
                  boxShadow: [BoxShadow(color: Colors.black.withValues(alpha: .2), blurRadius: 10, offset: const Offset(0, 3))]),
            ),
          ),
          Positioned(left: 0, top: 34, child: Text('${tonnes(low)} t', style: lbl)),
          Positioned(right: 0, top: 34, child: Text('${tonnes(high)} t', style: lbl)),
        ]),
      );
    });
  }
}

/// Animated ring (coverage, progress) with a gradient sweep.
class Ring extends StatelessWidget {
  const Ring({super.key, required this.value, this.size = 180, this.stroke = 16, this.gradient, this.track, required this.child});
  final double value, size, stroke;
  final Gradient? gradient;
  final Color? track;
  final Widget child;
  @override
  Widget build(BuildContext context) => SizedBox(
        width: size, height: size,
        child: TweenAnimationBuilder<double>(
          tween: Tween(end: value.clamp(0, 1).toDouble()),
          duration: const Duration(milliseconds: 450),
          curve: Curves.easeOutCubic,
          builder: (_, v, _) => CustomPaint(
            painter: _RingPainter(v, stroke, gradient ?? context.c.orangeGradient, track ?? context.c.surface2),
            child: Center(child: child),
          ),
        ),
      );
}

class _RingPainter extends CustomPainter {
  _RingPainter(this.v, this.stroke, this.gradient, this.track);
  final double v, stroke;
  final Gradient gradient;
  final Color track;
  @override
  void paint(Canvas canvas, Size s) {
    final r = Rect.fromCircle(center: s.center(Offset.zero), radius: s.width / 2 - stroke / 2);
    canvas.drawArc(r, 0, math.pi * 2, false, Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..color = track);
    if (v <= 0) return;
    final sweep = SweepGradient(startAngle: 0, endAngle: math.pi * 2, colors: (gradient as LinearGradient).colors,
        transform: const GradientRotation(-math.pi / 2));
    canvas.drawArc(r, -math.pi / 2, math.pi * 2 * v, false, Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = stroke
      ..strokeCap = StrokeCap.round
      ..shader = sweep.createShader(r));
  }

  @override
  bool shouldRepaint(_RingPainter o) => o.v != v || o.gradient != gradient;
}

// ------------------------------------------------------------------ actions

/// Main call to action: green pill with a white arrow disc, label and chevrons.
class PillAction extends StatelessWidget {
  const PillAction(this.label, {super.key, this.onPressed, this.icon = Icons.arrow_forward_rounded, this.orange = false, this.busy = false});
  final String label;
  final VoidCallback? onPressed;
  final IconData icon;
  final bool orange, busy;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final enabled = onPressed != null && !busy;
    final g = orange
        ? LinearGradient(colors: [c.orange, c.orangeDeep])
        : LinearGradient(colors: [c.green, c.forest]);
    return Opacity(
      opacity: enabled || busy ? 1 : .45,
      child: Pressable(
        onTap: enabled ? onPressed! : () {},
        child: Container(
          height: 62,
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(gradient: g, borderRadius: BorderRadius.circular(99),
              boxShadow: [BoxShadow(color: (orange ? c.orange : c.green).withValues(alpha: .35), blurRadius: 20, offset: const Offset(0, 8))]),
          child: Row(children: [
            Container(
              width: 50, height: 50,
              decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
              child: busy
                  ? Padding(padding: const EdgeInsets.all(15), child: CircularProgressIndicator(strokeWidth: 2.4, color: orange ? c.orange : c.green))
                  : Icon(icon, color: orange ? c.orangeDeep : c.forest, size: 24),
            ),
            Expanded(child: Text(label, textAlign: TextAlign.center,
                style: const TextStyle(fontFamily: font, fontSize: 16, fontWeight: FontWeight.w600, color: Colors.white))),
            Text('›››', style: TextStyle(fontFamily: font, fontSize: 20, color: Colors.white.withValues(alpha: .55), letterSpacing: 1)),
            const SizedBox(width: 16),
          ]),
        ),
      ),
    );
  }
}

/// Slide the knob to the end to confirm: prevents starting a measurement by accident.
class SlideToConfirm extends StatefulWidget {
  const SlideToConfirm({super.key, required this.label, required this.onConfirm, this.enabled = true, this.busy = false});
  final String label;
  final VoidCallback onConfirm;
  final bool enabled, busy;
  @override
  State<SlideToConfirm> createState() => _SlideToConfirmState();
}

class _SlideToConfirmState extends State<SlideToConfirm> {
  double _x = 0;
  bool _done = false;
  @override
  Widget build(BuildContext context) {
    final c = context.c;
    return Opacity(
      opacity: widget.enabled ? 1 : .45,
      child: LayoutBuilder(builder: (context, box) {
        const knob = 50.0, pad = 6.0;
        final max = box.maxWidth - knob - pad * 2;
        final t = (_x / max).clamp(0.0, 1.0);
        return Container(
          height: 62,
          decoration: BoxDecoration(
            gradient: LinearGradient(colors: [c.orange, c.orangeDeep]),
            borderRadius: BorderRadius.circular(99),
            boxShadow: [BoxShadow(color: c.orange.withValues(alpha: .35), blurRadius: 20, offset: const Offset(0, 8))],
          ),
          child: Stack(alignment: Alignment.centerLeft, children: [
            Center(
              child: Opacity(
                opacity: 1 - t,
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  const SizedBox(width: 40),
                  Text(widget.label, style: const TextStyle(fontFamily: font, fontSize: 16, fontWeight: FontWeight.w600, color: Colors.white)),
                  const SizedBox(width: 10),
                  Text('›››', style: TextStyle(fontSize: 20, color: Colors.white.withValues(alpha: .6))),
                ]),
              ),
            ),
            AnimatedPositioned(
              duration: Duration(milliseconds: _x == 0 || _done ? 250 : 0),
              curve: Curves.easeOutCubic,
              left: pad + (_done ? max : _x),
              child: GestureDetector(
                onHorizontalDragUpdate: !widget.enabled || _done ? null : (d) => setState(() => _x = (_x + d.delta.dx).clamp(0, max)),
                onHorizontalDragEnd: !widget.enabled || _done
                    ? null
                    : (_) {
                        if (_x > max * .85) {
                          setState(() => _done = true);
                          widget.onConfirm();
                          Future.delayed(const Duration(seconds: 2), () => mounted ? setState(() { _done = false; _x = 0; }) : null);
                        } else {
                          setState(() => _x = 0);
                        }
                      },
                child: Container(
                  width: knob, height: knob,
                  decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                  child: widget.busy || _done
                      ? Padding(padding: const EdgeInsets.all(15), child: CircularProgressIndicator(strokeWidth: 2.4, color: c.orange))
                      : Icon(Icons.play_arrow_rounded, color: c.orangeDeep, size: 28),
                ),
              ),
            ),
          ]),
        );
      }),
    );
  }
}

/// Fades and lifts its child in, with a delay for staggered lists.
class Reveal extends StatelessWidget {
  const Reveal({super.key, required this.child, this.delay = 0});
  final Widget child;
  final int delay;
  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: Duration(milliseconds: 450 + delay * 70),
        curve: Interval((delay * 70) / (450 + delay * 70), 1, curve: Curves.easeOutCubic),
        builder: (_, t, child) => Opacity(opacity: t, child: Transform.translate(offset: Offset(0, 16 * (1 - t)), child: child)),
        child: child,
      );
}
