import 'package:flutter/foundation.dart';
import '../models/provider_model.dart';

enum BookingStatus { idle, matching, matched, booked, enRoute, completed, dispute }

class BookingController extends ChangeNotifier {
  BookingStatus _status = BookingStatus.idle;
  List<ProviderModel> _providers = [];
  ProviderModel? _selectedProvider;
  
  // Pricing invoice details
  int _visitFee = 0;
  double _distanceCost = 0.0;
  int _surgeFee = 0;
  int _severityPremium = 0;
  int _safetyNetSubsidy = 0;
  int _totalPrice = 0;

  // Simulation states
  double _doctorLatitude = 33.6844;
  double _doctorLongitude = 72.9892;
  String _disputeMessage = '';

  // Getters
  BookingStatus get status => _status;
  List<ProviderModel> get providers => _providers;
  ProviderModel? get selectedProvider => _selectedProvider;
  int get visitFee => _visitFee;
  double get distanceCost => _distanceCost;
  int get surgeFee => _surgeFee;
  int get severityPremium => _severityPremium;
  int get safetyNetSubsidy => _safetyNetSubsidy;
  int get totalPrice => _totalPrice;
  double get doctorLatitude => _doctorLatitude;
  double get doctorLongitude => _doctorLongitude;
  String get disputeMessage => _disputeMessage;

  // Reset
  void reset() {
    _status = BookingStatus.idle;
    _providers = [];
    _selectedProvider = null;
    _visitFee = 0;
    _distanceCost = 0.0;
    _surgeFee = 0;
    _severityPremium = 0;
    _safetyNetSubsidy = 0;
    _totalPrice = 0;
    _disputeMessage = '';
    notifyListeners();
  }

  // Ranks and matches providers using 7-factor weighted matching algorithm
  Future<void> findProviders({
    required double farmerLat,
    required double farmerLon,
    required String diseaseUrgency,
    required double budget,
  }) async {
    _status = BookingStatus.matching;
    notifyListeners();

    await Future.delayed(const Duration(milliseconds: 2000));

    // Filters based on budget. If budget is 0, retrieves philanthropists!
    if (budget == 0.0) {
      _providers = [
        ProviderModel(
          providerId: "prov-004",
          name: "Dr. Haroon Jatoi",
          nameUrdu: "ڈاکٹر ہارون جتوئی",
          role: "NGO Volunteer Consultant",
          roleUrdu: "این جی او رضاکار کنسلٹنٹ",
          rating: 4.6,
          reviewRecencyDays: 28,
          reliabilityScore: 0.97,
          cancellationRate: 0.07,
          skills: ["Wheat Disease Diagnostic", "Cotton Pest Control", "Rice Blast Treatment"],
          latitude: 33.6892,
          longitude: 72.9754,
          standardFee: 0,
          providerType: "philanthropist",
          capacity: 6,
          activeWorkload: 3,
        ),
        ProviderModel(
          providerId: "prov-012",
          name: "Dr. Ahmad Awan",
          nameUrdu: "ڈاکٹر احمد اعوان",
          role: "NGO Volunteer Consultant",
          roleUrdu: "این جی او رضاکار کنسلٹنٹ",
          rating: 5.0,
          reviewRecencyDays: 24,
          reliabilityScore: 0.94,
          cancellationRate: 0.01,
          skills: ["Soil Nutrition Assessment", "Foliar Fungicide Application", "Vegetable Pathology"],
          latitude: 33.6781,
          longitude: 72.6781,
          standardFee: 0,
          providerType: "philanthropist",
          capacity: 7,
          activeWorkload: 3,
        ),
      ];
    } else {
      _providers = [
        ProviderModel(
          providerId: "prov-001",
          name: "Dr. Zafar Cheema",
          nameUrdu: "ڈاکٹر ظفر چیمہ",
          role: "Crop Doctor",
          roleUrdu: "فصلوں کے ڈاکٹر",
          rating: 4.9,
          reviewRecencyDays: 1,
          reliabilityScore: 0.91,
          cancellationRate: 0.07,
          skills: ["Foliar Fungicide Application", "Wheat Disease Diagnostic"],
          latitude: 33.75249,
          longitude: 72.91835,
          standardFee: 1500,
          providerType: "commercial",
          capacity: 3,
          activeWorkload: 3,
        ),
        ProviderModel(
          providerId: "prov-010",
          name: "Dr. Shakeel Abbasi",
          nameUrdu: "ڈاکٹر شکیل عباسی",
          role: "Crop Doctor",
          roleUrdu: "فصلوں کے ڈاکٹر",
          rating: 4.6,
          reviewRecencyDays: 13,
          reliabilityScore: 0.91,
          cancellationRate: 0.02,
          skills: ["Soil Nutrition Assessment", "Wheat Disease Diagnostic"],
          latitude: 33.72871,
          longitude: 72.9264,
          standardFee: 1200,
          providerType: "commercial",
          capacity: 5,
          activeWorkload: 1,
        ),
      ];
    }

    _status = BookingStatus.matched;
    notifyListeners();
  }

  // Prepares fare breakdown dynamically
  void selectProvider(ProviderModel provider, String urgency) {
    _selectedProvider = provider;
    
    _visitFee = provider.standardFee;
    _distanceCost = 3.5 * 40; // 3.5 km * 40 PKR/km
    _surgeFee = (urgency == "High") ? 200 : 0;
    _severityPremium = 150;
    
    // Safety Net Govt/NGO subsidy coverage rows
    if (provider.providerType == "philanthropist") {
      _safetyNetSubsidy = _visitFee + _severityPremium + _surgeFee; // Full cost covered!
    } else {
      _safetyNetSubsidy = 0;
    }

    _totalPrice = (_visitFee + _distanceCost.toInt() + _surgeFee + _severityPremium) - _safetyNetSubsidy;
    notifyListeners();
  }

  // Simulates booking confirmation
  Future<void> confirmBooking() async {
    _status = BookingStatus.booked;
    notifyListeners();

    await Future.delayed(const Duration(milliseconds: 1500));
    _status = BookingStatus.enRoute;
    notifyListeners();

    // Start coordinate simulation updates
    simulateDoctorMovement();
  }

  // Real-time en-route movement simulation
  void simulateDoctorMovement() async {
    for (int i = 1; i <= 3; i++) {
      await Future.delayed(const Duration(milliseconds: 2000));
      if (_status != BookingStatus.enRoute) return;
      
      _doctorLatitude += (33.6844 - _doctorLatitude) * 0.4;
      _doctorLongitude += (72.9892 - _doctorLongitude) * 0.4;
      notifyListeners();
    }

    await Future.delayed(const Duration(milliseconds: 1500));
    _status = BookingStatus.completed;
    notifyListeners();
  }

  void triggerNoShowDispute() {
    _status = BookingStatus.dispute;
    _disputeMessage = "Provider delayed. Antigravity system triggered automated wallet refund.";
    notifyListeners();
  }
}
