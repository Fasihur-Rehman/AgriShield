import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => 'ApiException: $message (Status: $statusCode)';
}

/// Robust REST API Client linking Flutter UI to the Antigravity FastAPI backend.
class ApiClient {
  final String baseUrl;

  ApiClient({required this.baseUrl});

  /// Sends a HTTP GET request.
  Future<dynamic> get(String endpoint, {Map<String, String>? headers}) async {
    final uri = Uri.parse('$baseUrl$endpoint');
    try {
      final response = await http.get(uri, headers: {
        'Content-Type': 'application/json',
        ...?headers,
      });

      return _processResponse(response);
    } catch (e) {
      throw ApiException("Connection failed: ${e.toString()}");
    }
  }

  /// Sends a HTTP POST request.
  Future<dynamic> post(String endpoint, {Map<String, dynamic>? body, Map<String, String>? headers}) async {
    final uri = Uri.parse('$baseUrl$endpoint');
    try {
      final response = await http.post(
        uri,
        headers: {
          'Content-Type': 'application/json',
          ...?headers,
        },
        body: body != null ? jsonEncode(body) : null,
      );

      return _processResponse(response);
    } catch (e) {
      throw ApiException("Connection failed: ${e.toString()}");
    }
  }

  /// Sends a Multipart HTTP POST request for uploading files (images, voice WAV recordings).
  Future<dynamic> postMultipart(
    String endpoint, {
    XFile? image,
    XFile? voice,
    Map<String, String>? fields,
    Map<String, String>? headers,
  }) async {
    final uri = Uri.parse('$baseUrl$endpoint');
    try {
      final request = http.MultipartRequest('POST', uri);

      // Add Headers
      if (headers != null) {
        request.headers.addAll(headers);
      }

      // Add text fields
      if (fields != null) {
        request.fields.addAll(fields);
      }

      // Attach Crop Leaf Photo (web-compatible using readAsBytes)
      if (image != null) {
        final bytes = await image.readAsBytes();
        final multipartFile = http.MultipartFile.fromBytes(
          'image',
          bytes,
          filename: image.name,
        );
        request.files.add(multipartFile);
      }

      // Attach Voice WAV memo (web-compatible using readAsBytes)
      if (voice != null) {
        final bytes = await voice.readAsBytes();
        final multipartFile = http.MultipartFile.fromBytes(
          'voice',
          bytes,
          filename: voice.name,
        );
        request.files.add(multipartFile);
      }

      final responseStream = await request.send();
      final response = await http.Response.fromStream(responseStream);

      return _processResponse(response);
    } catch (e) {
      throw ApiException("Multipart upload failed: ${e.toString()}");
    }
  }

  /// Helper to decode responses or throw descriptive errors.
  dynamic _processResponse(http.Response response) {
    final bodyString = response.body;
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return jsonDecode(bodyString);
    } else {
      Map<String, dynamic>? errJson;
      try {
        errJson = jsonDecode(bodyString) as Map<String, dynamic>;
      } catch (_) {}
      
      final errMsg = errJson != null && errJson.containsKey('detail')
          ? errJson['detail'].toString()
          : "Server error occurred (${response.statusCode})";
          
      throw ApiException(errMsg, statusCode: response.statusCode);
    }
  }
}
