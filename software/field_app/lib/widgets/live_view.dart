import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../theme.dart';
import '../wand/ble_wand.dart';
import '../wand/wand_link.dart';
import 'ui.dart';

/// Live view of the wand camera (wand program >= 0.3.0).
///
/// Images cannot go over Bluetooth (a few kB/s), so the wand serves them on its Wi-Fi address: /image.jpg is the
/// last image with one box per orange seen by the model, /etat.json says whether the frames are counted, whether
/// a tree is in front of the camera (share of leaves) and the live count of the tree in front.
/// The wand gives that address in its INFO characteristic (`view_url`); it can also be typed here (kept on the
/// phone). The phone and the wand must be on the same Wi-Fi (in the orchard: the phone's hotspot).
/// This view only watches: nothing here changes the measurement.

const _prefKey = 'wand_view_url';

Future<String?> savedViewUrl() async => (await SharedPreferences.getInstance()).getString(_prefKey);

/// The address to use: the one the wand gave, else the one typed earlier.
Future<String?> resolveViewUrl(WandLink? w) async => (w is BleWand ? w.viewUrl : null) ?? await savedViewUrl();

Future<void> openLiveView(BuildContext context, WandLink? wand) =>
    Navigator.push(context, MaterialPageRoute(builder: (_) => LiveViewScreen(wand: wand)));

Future<String?> askViewUrl(BuildContext context, String? current) async {
  final ctl = TextEditingController(text: current ?? 'http://192.168.1.');
  final v = await showDialog<String>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Adresse de la canne'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        TextField(controller: ctl, keyboardType: TextInputType.url, autofocus: true,
            decoration: const InputDecoration(hintText: 'http://192.168.1.98:8080')),
        const SizedBox(height: 8),
        const Text('Affichée par la canne au démarrage (ligne « vue directe »).'),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Annuler')),
        FilledButton(onPressed: () => Navigator.pop(ctx, ctl.text.trim()), child: const Text('OK')),
      ],
    ),
  );
  if (v == null || v.isEmpty) return null;
  var url = v.startsWith('http') ? v : 'http://$v';
  if (url.endsWith('/')) url = url.substring(0, url.length - 1);
  if (!RegExp(r':\d+$').hasMatch(url)) url = '$url:8080';
  (await SharedPreferences.getInstance()).setString(_prefKey, url);
  return url;
}

/// The live image, its state messages and (optionally) the counts of the last trees. Fetches only while shown.
class LiveCameraPanel extends StatefulWidget {
  const LiveCameraPanel({super.key, required this.wand, this.trees = const [], this.dark = false});
  final WandLink? wand;
  final List<Map<String, dynamic>> trees; // tree_observed messages, oldest first
  final bool dark;
  @override
  State<LiveCameraPanel> createState() => _LiveCameraPanelState();
}

class _LiveCameraPanelState extends State<LiveCameraPanel> {
  final _client = http.Client();
  String? _url;
  bool _resolved = false;
  Uint8List? _image;
  Map<String, dynamic>? _state;
  String? _error;
  DateTime? _lastImage;
  Timer? _imgTimer, _stateTimer;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    resolveViewUrl(widget.wand).then((u) {
      if (!mounted) return;
      setState(() {
        _url = u;
        _resolved = true;
      });
      if (u != null) _start();
    });
  }

  void _start() {
    _imgTimer?.cancel();
    _stateTimer?.cancel();
    _imgTimer = Timer.periodic(const Duration(milliseconds: 250), (_) => _fetchImage());
    _stateTimer = Timer.periodic(const Duration(milliseconds: 700), (_) => _fetchState());
    _fetchState();
  }

  Future<void> _fetchImage() async {
    if (_busy || _url == null) return;
    _busy = true;
    try {
      final r = await _client.get(Uri.parse('$_url/image.jpg')).timeout(const Duration(seconds: 3));
      if (!mounted) return;
      if (r.statusCode == 200) {
        setState(() {
          _image = r.bodyBytes;
          _lastImage = DateTime.now();
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _error = 'Canne injoignable en Wi-Fi');
    } finally {
      _busy = false;
    }
  }

  Future<void> _fetchState() async {
    if (_url == null) return;
    try {
      final r = await _client.get(Uri.parse('$_url/etat.json')).timeout(const Duration(seconds: 3));
      if (!mounted || r.statusCode != 200) return;
      setState(() => _state = jsonDecode(r.body) as Map<String, dynamic>);
    } catch (_) {
      if (mounted) setState(() => _error = 'Canne injoignable en Wi-Fi');
    }
  }

  Future<void> _editUrl() async {
    final u = await askViewUrl(context, _url);
    if (u == null || !mounted) return;
    setState(() {
      _url = u;
      _image = null;
      _state = null;
      _error = null;
    });
    _start();
  }

  @override
  void dispose() {
    _imgTimer?.cancel();
    _stateTimer?.cancel();
    _client.close();
    super.dispose();
  }

  /// Link problem, if any: (title, detail).
  (String, String)? _problem() {
    final fresh = _lastImage != null && DateTime.now().difference(_lastImage!).inSeconds < 4;
    if (_url == null) return ('Adresse de la canne inconnue', 'Touchez « Adresse » et saisissez l\'adresse affichée par la canne.');
    if (_error != null && !fresh) return ('Pas de liaison Wi-Fi avec la canne', 'Le téléphone et la canne doivent être sur le même Wi-Fi.');
    final age = (_state?['age_s'] as num?)?.toDouble();
    if (_state == null || age == null || age > 3) {
      return ('La caméra n\'envoie pas d\'image', 'Vision en cours de chargement, ou caméra arrêtée.');
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final c = context.c;
    final s = _state;
    final problem = _resolved ? _problem() : null;
    final counting = s?['counting'] == true;
    final treeInView = s?['tree_in_view'] == true;
    final inView = (s?['in_view'] as num?)?.toInt() ?? 0;
    final fps = (s?['fps'] as num?)?.toDouble() ?? 0;
    final foliage = (((s?['foliage'] as num?)?.toDouble() ?? 0) * 100).round();
    final tree = (s?['tree'] as num?)?.toInt();
    final expected = (s?['trees_expected'] as num?)?.toInt();
    final treeFruits = (s?['tree_fruits'] as num?)?.toInt();
    final sweepFound = (s?['sweep_found'] as num?)?.toInt();
    final recent = widget.trees.reversed.take(12).toList();

    Widget pill(String text, Color bg, IconData icon) => Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(99)),
          child: Row(mainAxisSize: MainAxisSize.min, children: [
            Icon(icon, size: 15, color: Colors.white),
            const SizedBox(width: 5),
            Text(text, style: const TextStyle(fontFamily: font, fontSize: 12.5, fontWeight: FontWeight.w600, color: Colors.white)),
          ]),
        );

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (problem != null)
        Notice(problem.$2, tone: Tone.bad, title: problem.$1, icon: Icons.videocam_off_rounded,
            action: TextButton(onPressed: _editUrl, child: const Text('Adresse')))
      else if (s != null) ...[
        // 1. am I filming a tree?   2. is it counted?
        Notice(
          treeInView
              ? '$inView orange${inView > 1 ? 's' : ''} à l\'image · feuillage $foliage %${s['blurred'] == true ? ' · image floue, stabilisez' : ''}'
              : 'Feuillage $foliage % : tournez la caméra vers les arbres du rang.',
          tone: treeInView ? Tone.ok : Tone.warn,
          title: treeInView ? 'Vous filmez un arbre' : 'Pas d\'arbre devant la caméra',
          icon: treeInView ? Icons.park_rounded : Icons.do_not_disturb_on_rounded,
        ),
        const SizedBox(height: 8),
        Wrap(spacing: 6, runSpacing: 6, children: [
          counting
              ? pill('Comptage en cours', c.green, Icons.fiber_manual_record_rounded)
              : pill('En attente · rien n\'est compté', Colors.grey.shade600, Icons.pause_circle_rounded),
          if (sweepFound != null) pill('Balayage : $sweepFound fruits', c.orange, Icons.center_focus_strong_rounded)
          else if (tree != null && treeFruits != null)
            pill(tree == 0 ? 'Avant le 1er tronc : $treeFruits' : 'Arbre $tree${expected != null ? '/$expected' : ''} : $treeFruits oranges',
                c.orange, Icons.spa_rounded),
          pill('${fps.toStringAsFixed(1)} img/s', Colors.blueGrey, Icons.speed_rounded),
        ]),
      ],
      const SizedBox(height: 10),
      ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: Container(
          color: Colors.black,
          child: AspectRatio(
            aspectRatio: 4 / 3,
            child: _image == null
                ? Center(child: _resolved
                    ? Text(_url == null ? 'Aucune adresse' : 'En attente d\'une image…', style: body(context, color: Colors.white70))
                    : const CircularProgressIndicator())
                : InteractiveViewer(maxScale: 4, child: Image.memory(_image!, gaplessPlayback: true, fit: BoxFit.contain)),
          ),
        ),
      ),
      const SizedBox(height: 6),
      Row(children: [
        Expanded(
          child: Text('Cadre bleu : orange vue et comptée · cadre gris : vue en attente, non comptée',
              style: caption(context, size: 11.5, color: c.ink3)),
        ),
        TextButton.icon(onPressed: _editUrl, icon: const Icon(Icons.edit_rounded, size: 16), label: const Text('Adresse')),
      ]),
      if (recent.isNotEmpty) ...[
        const SizedBox(height: 8),
        Text('Comptage par arbre (en marchant)', style: headline(context, 14)),
        const SizedBox(height: 8),
        Wrap(spacing: 6, runSpacing: 6, children: [
          for (final t in recent)
            Chip2(
              '${t['row_id'] != null ? 'R${(t['row_id'] as int) + 1}' : ''}'
              '${t['tree_idx'] != null ? '·T${(t['tree_idx'] as int) + 1}' : ' #${t['tree_id']}'} : ${t['walk_count']}',
              tone: Tone.ok,
              icon: Icons.park_rounded,
            ),
        ]),
      ],
    ]);
  }
}

/// Full-screen version (from the wand screen).
class LiveViewScreen extends StatelessWidget {
  const LiveViewScreen({super.key, this.wand});
  final WandLink? wand;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Vue caméra de la canne')),
        body: ListView(padding: const EdgeInsets.all(16), children: [LiveCameraPanel(wand: wand)]),
      );
}
