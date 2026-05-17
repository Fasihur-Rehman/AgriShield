class DiseaseModel {
  final String diseaseId;
  final String diseaseName;
  final String diseaseNameUrdu;
  final String symptomsUrdu;
  final String symptomsRomanUrdu;
  final String symptomsEnglish;
  final String causes;
  final String causesUrdu;
  final List<String> treatments;
  final List<String> treatmentsUrdu;
  final String urgencyLevel;
  final String urgencyLevelUrdu;
  final String contagionRate;
  final String contagionRateUrdu;

  DiseaseModel({
    required this.diseaseId,
    required this.diseaseName,
    required this.diseaseNameUrdu,
    required this.symptomsUrdu,
    required this.symptomsRomanUrdu,
    required this.symptomsEnglish,
    required this.causes,
    required this.causesUrdu,
    required this.treatments,
    required this.treatmentsUrdu,
    required this.urgencyLevel,
    required this.urgencyLevelUrdu,
    required this.contagionRate,
    required this.contagionRateUrdu,
  });

  factory DiseaseModel.fromJson(Map<String, dynamic> json) {
    return DiseaseModel(
      diseaseId: json['disease_id'] ?? '',
      diseaseName: json['disease_name'] ?? '',
      diseaseNameUrdu: json['disease_name_urdu'] ?? '',
      symptomsUrdu: json['symptoms_urdu'] ?? '',
      symptomsRomanUrdu: json['symptoms_roman_urdu'] ?? '',
      symptomsEnglish: json['symptoms_english'] ?? '',
      causes: json['causes'] ?? '',
      causesUrdu: json['causes_urdu'] ?? '',
      treatments: List<String>.from(json['treatments'] ?? []),
      treatmentsUrdu: List<String>.from(json['treatments_urdu'] ?? []),
      urgencyLevel: json['urgency_level'] ?? 'Medium',
      urgencyLevelUrdu: json['urgency_level_urdu'] ?? 'درمیانی',
      contagionRate: json['contagion_rate'] ?? 'Medium',
      contagionRateUrdu: json['contagion_rate_urdu'] ?? 'درمیانی',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'disease_id': diseaseId,
      'disease_name': diseaseName,
      'disease_name_urdu': diseaseNameUrdu,
      'symptoms_urdu': symptomsUrdu,
      'symptoms_roman_urdu': symptomsRomanUrdu,
      'symptoms_english': symptomsEnglish,
      'causes': causes,
      'causes_urdu': causesUrdu,
      'treatments': treatments,
      'treatments_urdu': treatmentsUrdu,
      'urgency_level': urgencyLevel,
      'urgency_level_urdu': urgencyLevelUrdu,
      'contagion_rate': contagionRate,
      'contagion_rate_urdu': contagionRateUrdu,
    };
  }
}
