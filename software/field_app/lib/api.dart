import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  ApiException(this.status, this.message, [this.errors = const []]);
  final int status;
  final String message;
  final List<String> errors;
  @override
  String toString() => errors.isEmpty ? message : '$message\n${errors.join('\n')}';
}

class Orchard {
  Orchard(this.json);
  final Map<String, dynamic> json;
  String get id => json['id'];
  String get code => json['code'];
  String get name => json['name'];
  String get village => json['village'] ?? '';
  String get variety => json['variety'];
  String get species => json['species'] ?? 'citrus';
  int get trees => json['trees_declared'];
  double? get areaHa => (json['area_ha'] as num?)?.toDouble();
  double? get lat => (json['lat'] as num?)?.toDouble();
  double? get lon => (json['lon'] as num?)?.toDouble();
  List get zones => json['zones'] as List? ?? const [];
  List get treePositions => json['tree_positions'] as List? ?? const [];
  List? get polygon => json['polygon'] as List?;

  // outline and tree grid (docs/demande-et-verger): none -> declared (grower, web) -> verified (operator, on site)
  String get layoutStatus => json['layout_status'] ?? 'none';
  bool get layoutVerified => layoutStatus == 'verified';
  int get layoutRevision => json['layout_revision'] ?? 0;
  Map<String, dynamic>? get layout => (json['layout'] as Map?)?.cast<String, dynamic>();
  Map<String, dynamic> get declared => (json['declared'] as Map?)?.cast<String, dynamic>() ?? const {};
  String get accessNote => json['access_note'] ?? '';
}

/// Who to call and how to get in (from the grower's request).
class Contact {
  Contact(this.json);
  final Map<String, dynamic> json;
  String get name => json['name'] ?? '';
  String get phone => json['phone'] ?? '';
  String? get owner => json['owner'];
  bool get someonePresent => json['someone_present'] != false;
  String get accessNote => json['access_note'] ?? '';
  String get notes => json['notes'] ?? '';
  String? get ref => json['ref'];
}

class Visit {
  Visit(this.json) : orchard = Orchard(json['orchard']);
  final Map<String, dynamic> json;
  final Orchard orchard;
  String get id => json['id'];
  String get status => json['status'];
  DateTime get scheduledFor => DateTime.parse(json['scheduled_for']);
  bool get consent => json['owner_consent'] == true;
  bool get grouped => json['grouped'] == true;
  double get price => (json['price_dt'] as num).toDouble();
  String get period => json['period'] ?? 'any';
  Contact? get contact => json['contact'] == null ? null : Contact((json['contact'] as Map).cast<String, dynamic>());
}

/// The tree grid computed by the server for an outline and row settings (not saved).
class GridPreview {
  GridPreview(this.json);
  final Map<String, dynamic> json;
  double get areaHa => (json['area_ha'] as num).toDouble();
  int get rows => json['rows'];
  int get gridCount => json['grid_count'];
  int get formulaCount => json['formula_count'];
  List<String> get warnings => (json['warnings'] as List).cast<String>();
  List get trees => json['tree_positions'] as List;
  List get zones => json['zones'] as List;

  // optional (newer server): crowns read on the image, zones by vigour; absent on an older server
  Map<String, dynamic> get crowns => (json['crowns'] as Map?)?.cast<String, dynamic>() ?? const {};
  String get crownSource => crowns['source'] as String? ?? 'none';

  /// Grid places where the image shows no crown (same ids as `removed`, e.g. "R3-T7"). Only a suggestion.
  List<String> get suggestedRemoved => [for (final e in (crowns['suggested_removed'] as List?) ?? const []) '$e'];
  double? get meanCrownM => (crowns['mean_crown_m'] as num?)?.toDouble();
  String get zonesMethod => json['zones_method'] as String? ?? 'rows';
}

/// "Zone A · vigueur forte" when the zones come from the vigour map, else "A · Rangs 1 à 8".
String zoneLabel(Map z, {String? method}) {
  final vc = z['vigour_class'];
  if (vc != null && (method == null || method == 'vigour')) return 'Zone ${z['id']} · vigueur $vc';
  return '${z['id']} · ${z['label'] ?? ''}';
}

class ReportCreated {
  ReportCreated(this.json);
  final Map<String, dynamic> json;
  String get code => json['report_code'];
  String get verifyCode => json['verify_code'];
  String get shareUrl => json['share_url'];
  String get grade => json['grade'];
  double get kg => (json['kg'] as num).toDouble();
  double get kgLow => (json['kg_low'] as num).toDouble();
  double get kgHigh => (json['kg_high'] as num).toDouble();
}

/// What the server's analyser returned for one photo.
class PhotoAnalysis {
  PhotoAnalysis(this.json) : annotated = base64Decode(json['annotated_jpeg_b64'] as String);
  final Map<String, dynamic> json;
  final Uint8List annotated;
  String get photoId => json['photo_id'];
  String get sha256 => json['sha256'];
  String get model => json['model'];
  Map<String, dynamic> get analysis => Map<String, dynamic>.from(json['analysis'] as Map);
}

class ApiClient {
  ApiClient(this.baseUrl, {this.token});
  String baseUrl;
  String? token;

  Uri _u(String path, [Map<String, String>? q]) =>
      Uri.parse('${baseUrl.replaceAll(RegExp(r'/+$'), '')}$path').replace(queryParameters: q);

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        if (token != null) 'Authorization': 'Bearer $token',
      };

  dynamic _decode(http.Response r) {
    final body = r.body.isEmpty ? null : jsonDecode(utf8.decode(r.bodyBytes));
    if (r.statusCode >= 200 && r.statusCode < 300) return body;
    final detail = body is Map ? body['detail'] : null;
    if (detail is Map) {
      throw ApiException(r.statusCode, detail['message']?.toString() ?? 'Erreur',
          (detail['errors'] as List? ?? const []).map((e) => e.toString()).toList());
    }
    throw ApiException(r.statusCode, detail?.toString() ?? 'Erreur ${r.statusCode}');
  }

  Future<T> _guard<T>(Future<T> Function() f) async {
    try {
      return await f();
    } on ApiException {
      rethrow;
    } catch (e) {
      throw ApiException(0, 'Serveur injoignable. Vérifiez la connexion et l\'adresse du serveur.');
    }
  }

  Future<String> login(String email, String password) => _guard(() async {
        final r = await http.post(_u('/auth/token'),
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: {'username': email, 'password': password});
        final j = _decode(r);
        token = j['access_token'];
        return token!;
      });

  Future<Map<String, dynamic>> me() => _guard(() async => _decode(await http.get(_u('/auth/me'), headers: _headers)));

  Future<List<Visit>> visits() => _guard(() async {
        final j = _decode(await http.get(_u('/operator/visits'), headers: _headers)) as List;
        return j.map((e) => Visit(e)).toList();
      });

  Future<Visit> startVisit(String id) =>
      _guard(() async => Visit(_decode(await http.post(_u('/operator/visits/$id/start'), headers: _headers))));

  Future<Orchard> plan(String code) =>
      _guard(() async => Orchard(_decode(await http.get(_u('/operator/orchards/$code/plan'), headers: _headers))));

  // ---------------------------------------------------------------- orchard layout, on site
  /// Row direction and spacings proposed by the server (imagery, else the outline's long side).
  Future<Map<String, dynamic>> rowHint(String code, List<Map<String, double>> outline) => _guard(() async =>
      (_decode(await http.post(_u('/operator/orchards/$code/row-hint'), headers: _headers,
          body: jsonEncode({'outline': outline}))) as Map).cast<String, dynamic>());

  Future<GridPreview> previewLayout(String code, Map<String, dynamic> layout) => _guard(() async => GridPreview(
      (_decode(await http.post(_u('/operator/orchards/$code/layout/preview'), headers: _headers, body: jsonEncode(layout))) as Map)
          .cast<String, dynamic>()));

  /// Saves the checked outline and grid; returns the new plan for the route planner.
  Future<Orchard> saveLayout(String code, Map<String, dynamic> layout) => _guard(() async =>
      Orchard(_decode(await http.put(_u('/operator/orchards/$code/layout'), headers: _headers, body: jsonEncode(layout)))));

  Future<ReportCreated> uploadSession(Map<String, dynamic> bundle) => _guard(() async =>
      ReportCreated(_decode(await http.post(_u('/sessions'), headers: _headers, body: jsonEncode(bundle)))));

  /// One photo per tree (kind `tree`) or per drawn part (kind `sweep`), analysed by the server.
  Future<PhotoAnalysis> uploadPhoto(Uint8List bytes, {required String sessionId, required String kind,
          required String variety, String face = '', String level = '', int walkCountPart = 0}) =>
      _guard(() async {
        final req = http.MultipartRequest('POST', _u('/operator/photos'))
          ..fields.addAll({'session_id': sessionId, 'kind': kind, 'variety': variety, 'face': face, 'level': level,
              'walk_count_part': '$walkCountPart'})
          ..files.add(http.MultipartFile.fromBytes('file', bytes, filename: 'photo.jpg'));
        if (token != null) req.headers['Authorization'] = 'Bearer $token';
        final r = await http.Response.fromStream(await req.send());
        return PhotoAnalysis(_decode(r) as Map<String, dynamic>);
      });
}
