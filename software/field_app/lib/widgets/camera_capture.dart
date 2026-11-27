import 'dart:async';

import 'package:camera/camera.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../theme.dart';
import 'ui.dart';

/// One camera for the whole app. The walk view and the close-photo view each show a [CameraCapture], and the
/// screen cross-fades from one to the other: with a camera each, the new view asked for the camera while the
/// old one still held it, and Android left the new preview black (the shot itself still worked). Both views
/// now share this controller, which stays open while one of them is on screen and closes shortly after the
/// last one leaves.
class _CameraHub {
  static CameraController? _ctrl;
  static Future<CameraController>? _opening;
  static int _users = 0;
  static Timer? _closing;

  static void acquire() {
    _users++;
    _closing?.cancel();
  }

  static void release() {
    _users = (_users - 1).clamp(0, 1 << 20);
    if (_users == 0) {
      _closing?.cancel();
      _closing = Timer(const Duration(milliseconds: 800), close);
    }
  }

  /// The open camera, opening it if needed (shared by every caller).
  static Future<CameraController> open() {
    final c = _ctrl;
    if (c != null && c.value.isInitialized) return Future.value(c);
    return _opening ??= () async {
      try {
        final cams = await availableCameras();
        if (cams.isEmpty) throw CameraException('none', 'Aucune caméra trouvée sur cet appareil.');
        final cam = cams.firstWhere((c) => c.lensDirection == CameraLensDirection.back, orElse: () => cams.first);
        final ctrl = CameraController(cam, ResolutionPreset.high, enableAudio: false, imageFormatGroup: ImageFormatGroup.jpeg);
        await ctrl.initialize();
        _ctrl = ctrl;
        return ctrl;
      } finally {
        _opening = null;
      }
    }();
  }

  /// Frees the camera (app in the background, or no view left).
  static Future<void> close() async {
    _closing?.cancel();
    final c = _ctrl;
    _ctrl = null;
    await c?.dispose();
  }
}

/// Live camera preview with a framing guide and a shutter button. Works with the phone's back camera,
/// or the computer's webcam in the browser.
class CameraCapture extends StatefulWidget {
  /// Screenshots and widget tests: show this image instead of opening a camera.
  @visibleForTesting
  static ImageProvider? debugPreview;

  const CameraCapture({super.key, required this.onCapture, required this.label, this.busy = false,
      this.enabled = true, this.aspect = 3 / 4, this.accent});
  final Future<void> Function(Uint8List jpeg) onCapture;
  final String label;
  final bool busy, enabled;
  final double aspect;
  final Color? accent;
  @override
  State<CameraCapture> createState() => _CameraCaptureState();
}

class _CameraCaptureState extends State<CameraCapture> with WidgetsBindingObserver {
  CameraController? _ctrl;
  String? _error;
  bool _shooting = false, _flash = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (CameraCapture.debugPreview == null) _CameraHub.acquire();
    _init();
  }

  Future<void> _init() async {
    if (CameraCapture.debugPreview != null) return;
    try {
      final ctrl = await _CameraHub.open();
      if (!mounted) return;
      setState(() {
        _ctrl = ctrl;
        _error = null;
      });
    } on CameraException catch (e) {
      if (mounted) {
        setState(() => _error = e.code == 'CameraAccessDenied' || e.code.contains('ermission')
            ? 'Accès à la caméra refusé. Autorisez-le dans les réglages du navigateur ou du téléphone.'
            : (e.description ?? 'Caméra indisponible.'));
      }
    } catch (e) {
      if (mounted) setState(() => _error = 'Caméra indisponible : $e');
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState s) {
    if (CameraCapture.debugPreview != null) return;
    if (s == AppLifecycleState.inactive) {
      if (_ctrl == null) return;
      setState(() => _ctrl = null);
      _CameraHub.close();
    } else if (s == AppLifecycleState.resumed && _ctrl == null) {
      _init();
    }
  }

  Future<void> _shoot() async {
    final c = _ctrl;
    if (c == null || _shooting || widget.busy || !widget.enabled) return;
    setState(() {
      _shooting = true;
      _flash = true;
    });
    HapticFeedback.mediumImpact();
    Timer(const Duration(milliseconds: 160), () => mounted ? setState(() => _flash = false) : null);
    try {
      final file = await c.takePicture();
      await widget.onCapture(await file.readAsBytes());
    } finally {
      if (mounted) setState(() => _shooting = false);
    }
  }

  /// Without a camera (or for a photo taken earlier): pick an image file.
  Future<void> _import() async {
    if (_shooting || widget.busy || !widget.enabled) return;
    final f = await ImagePicker().pickImage(source: ImageSource.gallery, maxWidth: 2000, imageQuality: 90);
    if (f == null) return;
    setState(() => _shooting = true);
    try {
      await widget.onCapture(await f.readAsBytes());
    } finally {
      if (mounted) setState(() => _shooting = false);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    if (CameraCapture.debugPreview == null) _CameraHub.release();     // the hub closes the camera when no view is left
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final accent = widget.accent ?? c.green;
    final ctrl = _ctrl;
    final busy = widget.busy || _shooting;
    return ClipRRect(
      borderRadius: BorderRadius.circular(28),
      child: AspectRatio(
        aspectRatio: widget.aspect,
        child: Stack(fit: StackFit.expand, children: [
          Container(color: const Color(0xFF0B1A12)),
          if (CameraCapture.debugPreview != null)
            Image(image: CameraCapture.debugPreview!, fit: BoxFit.cover)
          else if (ctrl != null && ctrl.value.isInitialized)
            FittedBox(
              fit: BoxFit.cover,
              clipBehavior: Clip.hardEdge,
              child: SizedBox(
                width: ctrl.value.previewSize?.height ?? 300,
                height: ctrl.value.previewSize?.width ?? 400,
                child: CameraPreview(ctrl),
              ),
            )
          else
            Center(
              child: _error != null
                  ? Padding(
                      padding: const EdgeInsets.all(24),
                      child: Column(mainAxisSize: MainAxisSize.min, children: [
                        const Icon(Icons.no_photography_rounded, color: Colors.white70, size: 40),
                        const SizedBox(height: 10),
                        Text(_error!, textAlign: TextAlign.center, style: body(context, color: Colors.white70)),
                        const SizedBox(height: 12),
                        Row(mainAxisSize: MainAxisSize.min, children: [
                          TextButton(onPressed: _init, child: Text('Réessayer', style: TextStyle(color: c.lime))),
                          const SizedBox(width: 6),
                          FilledButton.icon(
                            style: FilledButton.styleFrom(minimumSize: const Size(0, 44), backgroundColor: c.green),
                            onPressed: _import, icon: const Icon(Icons.photo_library_rounded, size: 18),
                            label: const Text('Importer une photo')),
                        ]),
                      ]),
                    )
                  : const CircularProgressIndicator(color: Colors.white),
            ),
          // framing guide
          IgnorePointer(child: CustomPaint(painter: _GuidePainter(accent))),
          // top label
          Positioned(left: 14, top: 14, right: 14,
              child: Row(children: [Flexible(child: Chip2(widget.label, tone: Tone.glass, icon: Icons.center_focus_strong_rounded))])),
          // import from the gallery / files
          Positioned(
            left: 22, bottom: 31,
            child: Pressable(
              onTap: _import,
              child: Container(
                width: 52, height: 52,
                decoration: BoxDecoration(shape: BoxShape.circle, color: Colors.black.withValues(alpha: .35),
                    border: Border.all(color: Colors.white.withValues(alpha: .6), width: 1.5)),
                child: const Icon(Icons.photo_library_rounded, color: Colors.white, size: 24),
              ),
            ),
          ),
          // shutter
          Positioned(
            left: 0, right: 0, bottom: 18,
            child: Center(
              child: Pressable(
                onTap: _shoot,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 200),
                  width: 78, height: 78,
                  padding: const EdgeInsets.all(5),
                  decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: Colors.white, width: 4),
                      color: Colors.white.withValues(alpha: .15)),
                  child: Container(
                    decoration: BoxDecoration(shape: BoxShape.circle,
                        gradient: LinearGradient(colors: widget.enabled ? [accent, accent.withValues(alpha: .8)] : [Colors.grey, Colors.grey])),
                    child: busy
                        ? const Padding(padding: EdgeInsets.all(20), child: CircularProgressIndicator(strokeWidth: 3, color: Colors.white))
                        : const Icon(Icons.photo_camera_rounded, color: Colors.white, size: 30),
                  ),
                ),
              ),
            ),
          ),
          if (widget.busy)
            Positioned(left: 0, right: 0, top: 60,
                child: Center(child: Chip2('Analyse de la photo…', tone: Tone.glass, icon: Icons.auto_awesome_rounded))),
          IgnorePointer(child: AnimatedOpacity(opacity: _flash ? .85 : 0, duration: const Duration(milliseconds: 140),
              child: Container(color: Colors.white))),
        ]),
      ),
    );
  }
}

class _GuidePainter extends CustomPainter {
  _GuidePainter(this.color);
  final Color color;
  @override
  void paint(Canvas canvas, Size s) {
    final r = Rect.fromLTRB(s.width * .1, s.height * .14, s.width * .9, s.height * .78);
    final p = Paint()
      ..color = Colors.white.withValues(alpha: .9)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.5
      ..strokeCap = StrokeCap.round;
    const k = 26.0;
    for (final (o, dx, dy) in [(r.topLeft, 1.0, 1.0), (r.topRight, -1.0, 1.0), (r.bottomLeft, 1.0, -1.0), (r.bottomRight, -1.0, -1.0)]) {
      canvas.drawLine(o, o.translate(k * dx, 0), p);
      canvas.drawLine(o, o.translate(0, k * dy), p);
    }
    canvas.drawCircle(r.center, 4, Paint()..color = color);
  }

  @override
  bool shouldRepaint(_GuidePainter o) => false;
}
