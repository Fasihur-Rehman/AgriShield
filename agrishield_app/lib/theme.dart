import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class AppTheme {
  static const Color primaryGreen = Color(0xFF2E7D32);
  static const Color accentNeon = Color(0xFF00E676);
  static const Color backgroundDark = Color(0xFF121212);
  static const Color cardDark = Color(0xFF1E1E1E);
  static const Color textLight = Color(0xFFF5F5F5);
  static const Color textMuted = Color(0xFFAAAAAA);

  static ThemeData get premiumDarkTheme {
    return ThemeData(
      brightness: Brightness.dark,
      scaffoldBackgroundColor: backgroundDark,
      primaryColor: primaryGreen,
      textTheme: GoogleFonts.interTextTheme().copyWith(
        displayLarge: GoogleFonts.outfit(color: textLight, fontWeight: FontWeight.bold, fontSize: 32),
        displayMedium: GoogleFonts.outfit(color: textLight, fontWeight: FontWeight.w600, fontSize: 24),
        bodyLarge: GoogleFonts.inter(color: textLight, fontSize: 16),
        bodyMedium: GoogleFonts.inter(color: textMuted, fontSize: 14),
      ),
    );
  }
}
