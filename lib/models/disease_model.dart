class DiseaseModel {
  final String diseaseId;
  final String diseaseName;
  final String symptomsUrdu;
  final String symptomsRomanUrdu;
  final String symptomsEnglish;
  final String causes;
  final List<String> treatments;
  final String urgencyLevel;
  final String contagionRate;

  DiseaseModel({
    required this.diseaseId,
    required this.diseaseName,
    required this.symptomsUrdu,
    required this.symptomsRomanUrdu,
    required this.symptomsEnglish,
    required this.causes,
    required this.treatments,
    required this.urgencyLevel,
    required this.contagionRate,
  });

  factory DiseaseModel.fromJson(Map<String, dynamic> json) {
    return DiseaseModel(
      diseaseId: json['disease_id'] ?? '',
      diseaseName: json['disease_name'] ?? '',
      symptomsUrdu: json['symptoms_urdu'] ?? '',
      symptomsRomanUrdu: json['symptoms_roman_urdu'] ?? '',
      symptomsEnglish: json['symptoms_english'] ?? '',
      causes: json['causes'] ?? '',
      treatments: List<String>.from(json['treatments'] ?? []),
      urgencyLevel: json['urgency_level'] ?? 'Medium',
      contagionRate: json['contagion_rate'] ?? 'Medium',
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'disease_id': diseaseId,
      'disease_name': diseaseName,
      'symptoms_urdu': symptomsUrdu,
      'symptoms_roman_urdu': symptomsRomanUrdu,
      'symptoms_english': symptomsEnglish,
      'causes': causes,
      'treatments': treatments,
      'urgency_level': urgencyLevel,
      'contagion_rate': contagionRate,
    };
  }
}
