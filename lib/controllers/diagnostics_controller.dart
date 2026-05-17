import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';
import '../models/disease_model.dart';
import '../models/agent_trace_model.dart';

enum DiagnosticStatus { initial, loading, success, clarificationNeeded, error }

class DiagnosticsController extends ChangeNotifier {
  DiagnosticStatus _status = DiagnosticStatus.initial;
  File? _leafImage;
  File? _voiceMemo;
  String _inputText = '';
  
  DiseaseModel? _matchedDisease;
  double _confidence = 0.0;
  AgentTraceModel? _activeTrace;
  String _clarificationQuestion = '';
  String _errorMessage = '';

  final ImagePicker _picker = ImagePicker();

  // Getters
  DiagnosticStatus get status => _status;
  File? get leafImage => _leafImage;
  File? get voiceMemo => _voiceMemo;
  String get inputText => _inputText;
  DiseaseModel? get matchedDisease => _matchedDisease;
  double get confidence => _confidence;
  AgentTraceModel? get activeTrace => _activeTrace;
  String get clarificationQuestion => _clarificationQuestion;
  String get errorMessage => _errorMessage;

  // Setters
  void setImage(File image) {
    _leafImage = image;
    notifyListeners();
  }

  void setVoice(File voice) {
    _voiceMemo = voice;
    notifyListeners();
  }

  void setInputText(String text) {
    _inputText = text;
    notifyListeners();
  }

  // Task 1.3: Real Camera Capture using ImagePicker
  Future<void> captureLeafImage(ImageSource source) async {
    try {
      final XFile? pickedFile = await _picker.pickImage(
        source: source,
        maxWidth: 1024,
        maxHeight: 1024,
        imageQuality: 85,
      );
      if (pickedFile != null) {
        _leafImage = File(pickedFile.path);
        // Automatically inject Roman Urdu simulation when a photo is selected
        _inputText = "gandum ke patay pe peela powder agaya hai";
        notifyListeners();
      }
    } catch (e) {
      _errorMessage = "Camera access denied. Please allow permissions in settings.";
      _status = DiagnosticStatus.error;
      notifyListeners();
    }
  }

  void reset() {
    _status = DiagnosticStatus.initial;
    _leafImage = null;
    _voiceMemo = null;
    _inputText = '';
    _matchedDisease = null;
    _confidence = 0.0;
    _activeTrace = null;
    _clarificationQuestion = '';
    _errorMessage = '';
    notifyListeners();
  }

  // Simulate diagnostic API call with multimodal fusion and Antigravity logic
  Future<void> runDiagnosis({required double userBudget}) async {
    if (_leafImage == null && _inputText.isEmpty && _voiceMemo == null) {
      _errorMessage = "Please capture a crop photo or record a voice request.";
      _status = DiagnosticStatus.error;
      notifyListeners();
      return;
    }

    _status = DiagnosticStatus.loading;
    notifyListeners();

    // Simulate network delay for API calls (Whisper + TFLite + Antigravity)
    await Future.delayed(const Duration(milliseconds: 2500));

    try {
      // Clarification trigger (low confidence)
      if (_leafImage == null && _inputText.contains('masla')) {
        _clarificationQuestion = "Bhai, kya paton par peela powder ban raha hai ya safed keere hain? (Please tap one)";
        _status = DiagnosticStatus.clarificationNeeded;
        notifyListeners();
        return;
      }

      // Successful diagnosis simulation (e.g. Wheat Yellow Rust)
      _matchedDisease = DiseaseModel(
        diseaseId: "dis-001",
        diseaseName: "Wheat Yellow Rust",
        symptomsUrdu: "گندم کے پتوں پر پیلے رنگ کا پاؤڈر یا دھبے بن جانا۔",
        symptomsRomanUrdu: "gandum ke paton pe peela powder ya peele dhabe ban jana",
        symptomsEnglish: "Yellow stripe-like pustules or powder appearing on wheat leaves.",
        causes: "Fungal pathogen Puccinia striiformis under cool, humid weather.",
        treatments: [
          "Spray Tebuconazole 250 EC at 200 ml per acre.",
          "Use disease-resistant seed varieties such as Faisalabad-08 or Galaxy-13.",
          "Avoid excessive nitrogen fertilization."
        ],
        urgencyLevel: "High",
        contagionRate: "High",
      );
      
      _confidence = 0.96;

      // Antigravity trace
      _activeTrace = AgentTraceModel(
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
            content: "Switch provider search mode to 'Low Cost / Philanthropic' due to farmer's financial request ($userBudget PKR). Retrieve providers within a 10km radius of G-13 specializing in wheat disease.",
          ),
        ],
      );

      _status = DiagnosticStatus.success;
      notifyListeners();
    } catch (e) {
      _errorMessage = "Connection timeout. Switched to offline diagnosis cache.";
      _status = DiagnosticStatus.error;
      notifyListeners();
    }
  }
}
