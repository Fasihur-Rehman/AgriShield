import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'theme/app_theme.dart';
import 'controllers/diagnostics_controller.dart';
import 'controllers/booking_controller.dart';
import 'views/home_screen.dart';

import 'core/api/api_client.dart';
import 'data/repositories/diagnostics_repository.dart';

void main() {
  final apiClient = ApiClient(baseUrl: 'https://api.agrishield.com');
  final diagnosticsRepo = MockDiagnosticsRepository(apiClient: apiClient);

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => DiagnosticsController(repository: diagnosticsRepo)),
        ChangeNotifierProvider(create: (_) => BookingController()),
      ],
      child: const AgriShieldApp(),
    ),
  );
}

class AgriShieldApp extends StatelessWidget {
  const AgriShieldApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AgriShield',
      theme: AppTheme.themeData,
      debugShowCheckedModeBanner: false,
      home: const HomeScreen(),
    );
  }
}
