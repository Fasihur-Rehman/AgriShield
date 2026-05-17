import 'package:flutter/material.dart';

class AppTheme {
  // Master Color Palette (Clean Light Mode)
  static const Color primaryGreen = Color(0xFF1F6F43);   // Rich forest green (#1F6F43)
  static const Color secondaryMint = Color(0xFFDDEBDA);  // Soft mint green (#DDEBDA)
  static const Color bgOffWhite = Color(0xFFF8FAF7);     // Crisp off-white background (#F8FAF7)
  
  // Clean neutral text and borders
  static const Color textDark = Color(0xFF1F2937);       // Charcoal gray
  static const Color textMuted = Color(0xFF6B7280);      // Slate gray for subtexts
  static const Color borderLight = Color(0xFFE5E7EB);    // Divider borders

  static ThemeData get themeData {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      primaryColor: primaryGreen,
      scaffoldBackgroundColor: bgOffWhite,
      colorScheme: const ColorScheme.light(
        primary: primaryGreen,
        secondary: secondaryMint,
        surface: Colors.white,
        background: bgOffWhite,
        error: Color(0xFFEF4444),
      ),
      fontFamily: 'Outfit',
      textTheme: const TextTheme(
        headlineLarge: TextStyle(fontSize: 28, fontWeight: FontWeight.bold, color: textDark),
        headlineMedium: TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: textDark),
        titleLarge: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: textDark),
        bodyLarge: TextStyle(fontSize: 14, color: textDark),
        bodyMedium: TextStyle(fontSize: 12, color: textMuted),
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: primaryGreen,
        foregroundColor: Colors.white,
        elevation: 0,
        centerTitle: true,
        titleTextStyle: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.white),
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: secondaryMint, width: 1.5),
        ),
        elevation: 1,
      ),
    );
  }
}
