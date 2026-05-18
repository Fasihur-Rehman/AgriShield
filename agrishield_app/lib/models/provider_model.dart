class ProviderModel {
  final String providerId;
  final String name;
  final String nameUrdu;
  final String role;
  final String roleUrdu;
  final double rating;
  final int reviewRecencyDays;
  final double reliabilityScore;
  final double cancellationRate;
  final List<String> skills;
  final double latitude;
  final double longitude;
  final int standardFee;
  final String providerType;
  final int capacity;
  final int activeWorkload;

  ProviderModel({
    required this.providerId,
    required this.name,
    required this.nameUrdu,
    required this.role,
    required this.roleUrdu,
    required this.rating,
    required this.reviewRecencyDays,
    required this.reliabilityScore,
    required this.cancellationRate,
    required this.skills,
    required this.latitude,
    required this.longitude,
    required this.standardFee,
    required this.providerType,
    required this.capacity,
    required this.activeWorkload,
  });

  factory ProviderModel.fromJson(Map<String, dynamic> json) {
    return ProviderModel(
      providerId: json['provider_id'] ?? '',
      name: json['name'] ?? '',
      nameUrdu: json['name_urdu'] ?? '',
      role: json['role'] ?? '',
      roleUrdu: json['role_urdu'] ?? '',
      rating: (json['rating'] ?? 0.0).toDouble(),
      reviewRecencyDays: json['review_recency_days'] ?? 0,
      reliabilityScore: (json['reliability_score'] ?? 0.0).toDouble(),
      cancellationRate: (json['cancellation_rate'] ?? 0.0).toDouble(),
      skills: List<String>.from(json['skills'] ?? []),
      latitude: (json['location']?['latitude'] ?? 0.0).toDouble(),
      longitude: (json['location']?['longitude'] ?? 0.0).toDouble(),
      standardFee: json['standard_fee'] ?? 0,
      providerType: json['provider_type'] ?? 'commercial',
      capacity: json['capacity'] ?? 0,
      activeWorkload: json['active_workload'] ?? 0,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'provider_id': providerId,
      'name': name,
      'name_urdu': nameUrdu,
      'role': role,
      'role_urdu': roleUrdu,
      'rating': rating,
      'review_recency_days': reviewRecencyDays,
      'reliability_score': reliabilityScore,
      'cancellation_rate': cancellationRate,
      'skills': skills,
      'location': {
        'latitude': latitude,
        'longitude': longitude,
      },
      'standard_fee': standardFee,
      'provider_type': providerType,
      'capacity': capacity,
      'active_workload': activeWorkload,
    };
  }
}
