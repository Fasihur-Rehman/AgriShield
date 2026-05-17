import 'package:flutter/material.dart';
import 'theme.dart';
import 'screens/home_screen.dart';

void main() => runApp(const AgriShieldApp());

class AgriShieldApp extends StatelessWidget {
  const AgriShieldApp({super.key});
  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'AgriShield',
      theme: AppTheme.premiumDarkTheme,
      home: const HomeScreen(),
    );
  }
}
