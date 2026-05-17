import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';
import '../models/disease_model.dart';
import '../models/agent_trace_model.dart';
import '../data/repositories/diagnostics_repository.dart';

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
  String _errorMessageUrdu = '';

  final DiagnosticsRepository repository;
  final ImagePicker _picker = ImagePicker();

  DiagnosticsController({required this.repository});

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
  String get errorMessageUrdu => _errorMessageUrdu;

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
      _errorMessageUrdu = "کیمرہ تک رسائی سے انکار کر دیا گیا۔ براہ کرم ترتیبات میں اجازت دیں۔";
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
    _errorMessageUrdu = '';
    notifyListeners();
  }

  Future<void> runDiagnosis({required double userBudget}) async {
    _status = DiagnosticStatus.loading;
    notifyListeners();

    try {
      final result = await repository.runDiagnosis(
        image: _leafImage,
        text: _inputText,
        voice: _voiceMemo,
        budget: userBudget,
      );

      _matchedDisease = result.disease;
      _activeTrace = result.trace;
      _confidence = result.confidence;
      _status = DiagnosticStatus.success;
      notifyListeners();

    } catch (e) {
      if (e.toString().contains("CLARIFICATION_NEEDED")) {
        _clarificationQuestion = "Bhai, kya paton par peela powder ban raha hai ya safed keere hain? (Please tap one)";
        _status = DiagnosticStatus.clarificationNeeded;
      } else {
        _errorMessage = e.toString().replaceAll('ApiException: ', '');
        _errorMessageUrdu = "کنکشن ٹائم آؤٹ ہو گیا۔ آف لائن تشخیص پر منتقل کر دیا گیا۔";
        _status = DiagnosticStatus.error;
      }
      notifyListeners();
    }
  }
}
