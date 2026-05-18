import 'dart:convert';
import 'dart:io';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => 'ApiException: $message (Status: $statusCode)';
}

/// Abstract API Client for Backend Integration.
/// Currently supports mock responses but is architected for REST/GraphQL.
class ApiClient {
  final String baseUrl;
  // TODO: Add HTTP client (e.g., Dio or http package) once backend is ready.

  ApiClient({required this.baseUrl});

  Future<dynamic> get(String endpoint, {Map<String, String>? headers}) async {
    // Simulate network latency
    await Future.delayed(const Duration(milliseconds: 1500));
    throw UnimplementedError("GET not fully implemented without backend.");
  }

  Future<dynamic> post(String endpoint, {Map<String, dynamic>? body, Map<String, String>? headers}) async {
    // Simulate network latency
    await Future.delayed(const Duration(milliseconds: 1500));
    throw UnimplementedError("POST not fully implemented without backend.");
  }

  Future<dynamic> postMultipart(String endpoint, {required File file, Map<String, String>? fields}) async {
    // Simulate network latency for file uploads
    await Future.delayed(const Duration(milliseconds: 2500));
    throw UnimplementedError("Multipart POST not fully implemented without backend.");
  }
}
