class ProviderModel {
  final String id, name, role;
  final double distanceKm, rating, price;

  ProviderModel({required this.id, required this.name, required this.role, required this.distanceKm, required this.rating, required this.price});

  factory ProviderModel.fromJson(Map<String, dynamic> json) {
    return ProviderModel(
      id: json['id'] ?? '', name: json['name'] ?? '', role: json['role'] ?? '',
      distanceKm: (json['distance_km'] ?? 0).toDouble(), rating: (json['rating'] ?? 0).toDouble(), price: (json['price'] ?? 0).toDouble()
    );
  }
}
