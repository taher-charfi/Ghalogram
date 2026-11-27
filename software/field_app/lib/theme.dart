import 'package:flutter/material.dart';

/// Ghalogram design tokens — green first (from the logo: deep forest to lime), warm orange second.
/// Soft, rounded and luminous: white cards on a pale leaf background, green gradient headers with
/// glass panels, pill buttons. Mirrored in software/web/styles.css.
@immutable
class Gh extends ThemeExtension<Gh> {
  const Gh({
    required this.bg, required this.surface, required this.surface2, required this.ink, required this.ink2,
    required this.ink3, required this.line, required this.forest, required this.green, required this.leaf,
    required this.lime, required this.limeSoft, required this.orange, required this.orangeDeep, required this.orangeSoft,
    required this.warn, required this.warnSoft, required this.bad, required this.badSoft, required this.heroTop,
    required this.heroBottom, required this.onHero, required this.shadow, required this.idle,
  });

  final Color bg, surface, surface2, ink, ink2, ink3, line;
  final Color forest, green, leaf, lime, limeSoft;
  final Color orange, orangeDeep, orangeSoft;
  final Color warn, warnSoft, bad, badSoft;
  final Color heroTop, heroBottom, onHero, shadow, idle;

  Color get ok => green;
  Color get okSoft => limeSoft;

  LinearGradient get hero =>
      LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: [heroTop, heroBottom]);
  LinearGradient get orangeGradient => LinearGradient(colors: [const Color(0xFFFFB054), orange, orangeDeep]);
  LinearGradient get greenGradient => LinearGradient(colors: [lime, leaf, green]);
  List<BoxShadow> get soft => [BoxShadow(color: shadow, blurRadius: 30, offset: const Offset(0, 12))];

  static const light = Gh(
    bg: Color(0xFFF2F6F0), surface: Color(0xFFFFFFFF), surface2: Color(0xFFEDF3EA),
    ink: Color(0xFF10231A), ink2: Color(0xFF4F6157), ink3: Color(0xFF8C9A91), line: Color(0xFFE2EAE0),
    forest: Color(0xFF0B4527), green: Color(0xFF14713D), leaf: Color(0xFF3D9A3F), lime: Color(0xFF8CC63F),
    limeSoft: Color(0xFFE6F3D6),
    orange: Color(0xFFF28C28), orangeDeep: Color(0xFFDD6A0E), orangeSoft: Color(0xFFFFEEDC),
    warn: Color(0xFFD99A12), warnSoft: Color(0xFFFFF4D6), bad: Color(0xFFD64545), badSoft: Color(0xFFFDE6E4),
    heroTop: Color(0xFF0A3F23), heroBottom: Color(0xFF1C7C3D), onHero: Color(0xFFFFFFFF),
    shadow: Color(0x1A10231A), idle: Color(0xFFCFDCCB),
  );

  static const dark = Gh(
    bg: Color(0xFF0B1410), surface: Color(0xFF131F18), surface2: Color(0xFF1A2A20),
    ink: Color(0xFFEAF2EC), ink2: Color(0xFFA9B9AE), ink3: Color(0xFF6F8176), line: Color(0xFF213128),
    forest: Color(0xFF0A2A18), green: Color(0xFF3FB563), leaf: Color(0xFF58C06A), lime: Color(0xFF9BD24E),
    limeSoft: Color(0xFF1C3320),
    orange: Color(0xFFFF9A3D), orangeDeep: Color(0xFFF27A1A), orangeSoft: Color(0xFF3A2614),
    warn: Color(0xFFF0B83A), warnSoft: Color(0xFF34290F), bad: Color(0xFFF07070), badSoft: Color(0xFF3A1A1A),
    heroTop: Color(0xFF07291A), heroBottom: Color(0xFF145A31), onHero: Color(0xFFFFFFFF),
    shadow: Color(0x66000000), idle: Color(0xFF2A3B30),
  );

  @override
  Gh copyWith() => this;

  @override
  Gh lerp(ThemeExtension<Gh>? other, double t) => (other is Gh && t > .5) ? other : this;
}

extension GhContext on BuildContext {
  Gh get c => Theme.of(this).extension<Gh>()!;
}

const font = 'Poppins';
const _tab = [FontFeature.tabularFigures()];

TextStyle headline(BuildContext context, double size, {Color? color, FontWeight weight = FontWeight.w600}) => TextStyle(
    fontFamily: font, fontSize: size, fontWeight: weight, letterSpacing: -0.02 * size, height: 1.2,
    color: color ?? context.c.ink);

/// Large figure (tonnes, counts, percentages).
TextStyle figure(BuildContext context, double size, {Color? color, FontWeight weight = FontWeight.w600}) => TextStyle(
    fontFamily: font, fontSize: size, fontWeight: weight, letterSpacing: -0.03 * size, height: 1.05,
    color: color ?? context.c.ink, fontFeatures: _tab);

TextStyle body(BuildContext context, {double size = 14, Color? color, FontWeight weight = FontWeight.w400}) =>
    TextStyle(fontFamily: font, fontSize: size, fontWeight: weight, height: 1.45, color: color ?? context.c.ink2);

TextStyle caption(BuildContext context, {Color? color, double size = 12}) =>
    TextStyle(fontFamily: font, fontSize: size, fontWeight: FontWeight.w500, height: 1.3, color: color ?? context.c.ink3);

ThemeData buildTheme(Brightness brightness) {
  final c = brightness == Brightness.light ? Gh.light : Gh.dark;
  final base = ThemeData(brightness: brightness, useMaterial3: true, fontFamily: font);
  final pill = RoundedRectangleBorder(borderRadius: BorderRadius.circular(99));
  OutlineInputBorder field(Color col, [double w = 1]) =>
      OutlineInputBorder(borderRadius: BorderRadius.circular(18), borderSide: BorderSide(color: col, width: w));
  return base.copyWith(
    extensions: [c],
    scaffoldBackgroundColor: c.bg,
    colorScheme: ColorScheme.fromSeed(seedColor: c.green, brightness: brightness).copyWith(
        primary: c.green, onPrimary: Colors.white, secondary: c.orange, onSecondary: Colors.white, surface: c.surface,
        onSurface: c.ink, error: c.bad, outline: c.line),
    textTheme: base.textTheme.apply(bodyColor: c.ink, displayColor: c.ink, fontFamily: font),
    appBarTheme: AppBarTheme(
        backgroundColor: Colors.transparent, foregroundColor: c.ink, elevation: 0, scrolledUnderElevation: 0,
        titleTextStyle: TextStyle(fontFamily: font, fontSize: 17, fontWeight: FontWeight.w600, color: c.ink)),
    dividerTheme: DividerThemeData(color: c.line, thickness: 1, space: 1),
    inputDecorationTheme: InputDecorationTheme(
      filled: true, fillColor: c.surface2,
      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 18),
      labelStyle: TextStyle(fontFamily: font, fontSize: 14, color: c.ink3),
      floatingLabelStyle: TextStyle(fontFamily: font, fontSize: 14, color: c.green, fontWeight: FontWeight.w500),
      prefixIconColor: c.ink3,
      border: field(Colors.transparent), enabledBorder: field(Colors.transparent), focusedBorder: field(c.green, 1.6),
      errorBorder: field(c.bad), focusedErrorBorder: field(c.bad, 1.6),
    ),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(
      backgroundColor: c.green, foregroundColor: Colors.white, disabledBackgroundColor: c.surface2,
      disabledForegroundColor: c.ink3, minimumSize: const Size.fromHeight(58), shape: pill, elevation: 0,
      textStyle: const TextStyle(fontFamily: font, fontSize: 16, fontWeight: FontWeight.w600))),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(
      foregroundColor: c.ink, minimumSize: const Size.fromHeight(54), shape: pill,
      side: BorderSide(color: c.line, width: 1.4), backgroundColor: c.surface,
      textStyle: const TextStyle(fontFamily: font, fontSize: 15, fontWeight: FontWeight.w600))),
    textButtonTheme: TextButtonThemeData(style: TextButton.styleFrom(
      foregroundColor: c.green, shape: pill, textStyle: const TextStyle(fontFamily: font, fontSize: 14, fontWeight: FontWeight.w600))),
    progressIndicatorTheme: ProgressIndicatorThemeData(color: c.green, linearTrackColor: c.surface2, circularTrackColor: c.surface2),
    snackBarTheme: SnackBarThemeData(
        backgroundColor: c.forest, contentTextStyle: const TextStyle(fontFamily: font, color: Colors.white, fontSize: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)), behavior: SnackBarBehavior.floating),
    dialogTheme: DialogThemeData(backgroundColor: c.surface, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(28)),
        titleTextStyle: TextStyle(fontFamily: font, fontSize: 19, fontWeight: FontWeight.w600, color: c.ink),
        contentTextStyle: TextStyle(fontFamily: font, fontSize: 14.5, color: c.ink2, height: 1.5)),
    bottomSheetTheme: BottomSheetThemeData(backgroundColor: c.surface,
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(32))), showDragHandle: true),
  );
}
