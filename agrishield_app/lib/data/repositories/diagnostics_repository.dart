import 'package:image_picker/image_picker.dart';
import '../../core/api/api_client.dart';
import '../../models/disease_model.dart';
import '../../models/agent_trace_model.dart';

class DiagnosticResult {
  final DiseaseModel disease;
  final AgentTraceModel trace;
  final double confidence;

  DiagnosticResult({required this.disease, required this.trace, required this.confidence});
}

abstract class DiagnosticsRepository {
  Future<DiagnosticResult> runDiagnosis({XFile? image, String? text, XFile? voice, required double budget});
}

class MockDiagnosticsRepository implements DiagnosticsRepository {
  final ApiClient apiClient;

  MockDiagnosticsRepository({required this.apiClient});

  @override
  Future<DiagnosticResult> runDiagnosis({XFile? image, String? text, XFile? voice, required double budget}) async {
    // Simulate network delay and processing (fusion of image/text/voice)
    await Future.delayed(const Duration(milliseconds: 2500));

    if (image == null && (text == null || text.isEmpty) && voice == null) {
      throw ApiException("Please capture a crop photo or record a voice request.");
    }

    if (image == null && text != null && text.contains('masla')) {
      throw ApiException("CLARIFICATION_NEEDED"); // We can handle custom error codes
    }

    // Return the hardcoded model (Moved from controller)
    final disease = DiseaseModel(
      diseaseId: "dis-001",
      diseaseName: "Wheat Yellow Rust",
      diseaseNameUrdu: "گندم کی پیلی کنگی (رسٹ)",
      symptomsUrdu: "گندم کے پتوں پر پیلے رنگ کا پاؤڈر یا دھبے بن جانا۔",
      symptomsRomanUrdu: "gandum ke paton pe peela powder ya peele dhabe ban jana",
      symptomsEnglish: "Yellow stripe-like pustules or powder appearing on wheat leaves.",
      causes: "Fungal pathogen Puccinia striiformis under cool, humid weather.",
      causesUrdu: "ٹھنڈے اور مرطوب موسم میں فنگل پیتھوجین پکیسینیا اسٹرائیفارمس۔",
      treatments: [
        "Spray Tebuconazole 250 EC at 200 ml per acre.",
        "Use disease-resistant seed varieties such as Faisalabad-08 or Galaxy-13.",
        "Avoid excessive nitrogen fertilization."
      ],
      treatmentsUrdu: [
        "ٹیبوکونازول 250 ای سی کا 200 ملی لیٹر فی ایکڑ سپرے کریں۔",
        "بیماری کے خلاف مزاحمت کرنے والے بیج استعمال کریں جیسے کہ فیصل آباد-08 یا گلیکسی-13۔",
        "نائٹروجن والی کھاد کے زیادہ استعمال سے گریز کریں۔"
      ],
      urgencyLevel: "High",
      urgencyLevelUrdu: "زیادہ",
      contagionRate: "High",
      contagionRateUrdu: "زیادہ",
    );

    final trace = AgentTraceModel(
      traceId: "ag-2026-9921-wheat-rust",
      timestamp: DateTime.now().toUtc().toIso8601String(),
      objective: "Resolve wheat crop distress in G-13, Islamabad",
      tasks: [
        AgentTask(step: 1, action: "Identify disease from fused multimodal input", status: "COMPLETED"),
        AgentTask(step: 2, action: "Analyze economic and severity constraints", status: "COMPLETED"),
        AgentTask(step: 3, action: "Rank and select the optimal provider based on constraints", status: "COMPLETED"),
        AgentTask(step: 4, action: "Simulate booking, notification, and community alerts", status: "PENDING"),
      ],
      reasoningSteps: [
        ReasoningStep(
          type: "Observation",
          content: "Farmer uploaded Leaf Image (68% Rust Match) and Roman Urdu Voice ('peela powder', 'sasta doctor'). Location: G-13. Crop: Wheat.",
        ),
        ReasoningStep(
          type: "Inference",
          content: "Symptom 'peela powder' matches Yellow Rust. Combining image & text yields 96% Rust diagnostic certainty. Disease is highly contagious. Farmer requesting budget option ('sasta').",
        ),
        ReasoningStep(
          type: "Decision",
          content: "Switch provider search mode to 'Low Cost / Philanthropic' due to farmer's financial request ($budget PKR). Retrieve providers within a 10km radius of G-13 specializing in wheat disease.",
        ),
      ],
    );

    return DiagnosticResult(disease: disease, trace: trace, confidence: 0.96);
  }
}

class RestDiagnosticsRepository implements DiagnosticsRepository {
  final ApiClient apiClient;

  RestDiagnosticsRepository({required this.apiClient});

  @override
  Future<DiagnosticResult> runDiagnosis({
    XFile? image,
    String? text,
    XFile? voice,
    required double budget,
  }) async {
    final fields = <String, String>{
      'inputText': text ?? '',
      'budget': budget.toString(),
      'latitude': '33.6844', // Default G-13 coordinates
      'longitude': '72.9892',
    };

    final response = await apiClient.postMultipart(
      '/api/agent/diagnose',
      image: image,
      voice: voice,
      fields: fields,
    );

    if (response == null || response['success'] != true) {
      throw ApiException(response?['clarification'] ?? 'Low parsing confidence. Clarification required.');
    }

    final disease = DiseaseModel.fromJson(response['disease']);
    final trace = AgentTraceModel.fromJson(response['trace']);
    final confidence = (response['confidence'] as num?)?.toDouble() ?? 0.96;

    return DiagnosticResult(disease: disease, trace: trace, confidence: confidence);
  }
}
