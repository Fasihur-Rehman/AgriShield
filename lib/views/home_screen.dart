import 'dart:io';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../theme/app_theme.dart';
import '../controllers/diagnostics_controller.dart';
import '../controllers/booking_controller.dart';
import '../models/disease_model.dart';
import '../models/provider_model.dart';
import '../models/agent_trace_model.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final TextEditingController _budgetController = TextEditingController(text: "1500");
  final double _farmerLatitude = 33.6844;
  final double _farmerLongitude = 72.9892;
  String _currentLanguage = 'Urdu';

  @override
  Widget build(BuildContext context) {
    final diagController = Provider.of<DiagnosticsController>(context);
    final bookController = Provider.of<BookingController>(context);

    return Scaffold(
      backgroundColor: AppTheme.bgOffWhite,
      body: LayoutBuilder(
        builder: (context, constraints) {
          final isWeb = constraints.maxWidth >= 850;
          return isWeb 
              ? _buildWebDashboard(diagController, bookController)
              : _buildMobileLayout(diagController, bookController);
        },
      ),
      bottomNavigationBar: _buildBottomStatusBar(diagController, bookController),
    );
  }

  // ==================== MOBILE PORTRAIT VIEWPORT ====================
  Widget _buildMobileLayout(DiagnosticsController diagController, BookingController bookController) {
    return SingleChildScrollView(
      physics: const BouncingScrollPhysics(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildPremiumHeader(isWeb: false),
          Padding(
            padding: const EdgeInsets.all(16.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildFarmerContextSection(),
                const SizedBox(height: 20),
                _buildMediaUploadSection(diagController),
                const SizedBox(height: 20),
                _buildBudgetConstraintSection(),
                const SizedBox(height: 24),
                _buildActionButtons(diagController, bookController),
                const SizedBox(height: 20),
                _buildDiagnosticResults(diagController, bookController),
                const SizedBox(height: 20),
                _buildMatchedProviders(diagController, bookController),
                const SizedBox(height: 20),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==================== WEB DESKTOP DASHBOARD VIEWPORT ====================
  Widget _buildWebDashboard(DiagnosticsController diagController, BookingController bookController) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _buildPremiumHeader(isWeb: true),
        Expanded(
          child: Padding(
            padding: const EdgeInsets.all(20.0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Column 1: Context & Media Inputs (Width: 350)
                SizedBox(
                  width: 350,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _buildFarmerContextSection(),
                        const SizedBox(height: 20),
                        _buildMediaUploadSection(diagController),
                        const SizedBox(height: 20),
                        _buildBudgetConstraintSection(),
                        const SizedBox(height: 24),
                        _buildActionButtons(diagController, bookController),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 24),
                
                // Column 2: Disease diagnostics
                Expanded(
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (diagController.status == DiagnosticStatus.initial)
                          _buildWebPlaceholderCard(
                            icon: Icons.search,
                            title: "Diagnostics Standby",
                            subtitle: "Snap crop photo or record Roman Urdu voice memo to analyze disease pathogens.",
                          )
                        else
                          _buildDiagnosticResults(diagController, bookController),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 24),
                
                // Column 3: Doctors matching list
                SizedBox(
                  width: 380,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (bookController.status == BookingStatus.idle)
                          _buildWebPlaceholderCard(
                            icon: Icons.support_agent,
                            title: "Provider Match Standby",
                            subtitle: "Select a diagnostic option to rank nearby response crop doctors.",
                          )
                        else
                          _buildMatchedProviders(diagController, bookController),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildWebPlaceholderCard({required IconData icon, required String title, required String subtitle}) {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 80, horizontal: 20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppTheme.secondaryMint, width: 1.5),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, size: 60, color: AppTheme.primaryGreen.withOpacity(0.4)),
          const SizedBox(height: 16),
          Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: AppTheme.textDark)),
          const SizedBox(height: 8),
          Text(
            subtitle,
            style: const TextStyle(fontSize: 12, color: AppTheme.textMuted),
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }

  // ==================== DUAL HEADER PANEL ====================
  Widget _buildPremiumHeader({required bool isWeb}) {
    return Container(
      padding: EdgeInsets.only(
        top: isWeb ? 24 : 60,
        bottom: 24,
        left: 24,
        right: 24,
      ),
      decoration: const BoxDecoration(
        color: AppTheme.primaryGreen,
        borderRadius: BorderRadius.only(
          bottomLeft: Radius.circular(25),
          bottomRight: Radius.circular(25),
        ),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: const [
                  Text(
                    'السلام علیکم!',
                    style: TextStyle(
                      fontFamily: 'NotoNastaliqUrdu',
                      fontSize: 14,
                      color: Colors.white,
                    ),
                  ),
                  SizedBox(width: 8),
                  Text(
                    'Welcome to AgriShield',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.white),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                isWeb 
                    ? 'AgriShield Autonomous Multimodal AI Web Orchestrator Console' 
                    : 'Autonomous Crop Disease Response System',
                style: const TextStyle(color: Colors.white70, fontSize: 12),
              ),
            ],
          ),
          // Language Switcher toggle
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 4),
            decoration: BoxDecoration(
              color: Colors.white.withOpacity(0.15),
              borderRadius: BorderRadius.circular(20),
            ),
            child: Row(
              children: [
                _buildLanguagePill('Urdu', 'اردو'),
                _buildLanguagePill('English', 'EN'),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildLanguagePill(String value, String label) {
    final isSelected = _currentLanguage == value;
    return GestureDetector(
      onTap: () {
        setState(() {
          _currentLanguage = value;
        });
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
        decoration: BoxDecoration(
          color: isSelected ? Colors.white : Colors.transparent,
          borderRadius: BorderRadius.circular(15),
        ),
        child: Text(
          label,
          style: TextStyle(
            color: isSelected ? AppTheme.primaryGreen : Colors.white,
            fontWeight: FontWeight.bold,
            fontSize: 11,
          ),
        ),
      ),
    );
  }

  // Location Widget
  Widget _buildFarmerContextSection() {
    return _buildCard(
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: const BoxDecoration(
              color: AppTheme.secondaryMint,
              shape: BoxShape.circle,
            ),
            child: const Icon(Icons.location_on, color: AppTheme.primaryGreen, size: 22),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Farm GPS coordinates',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark),
                ),
                const SizedBox(height: 2),
                Text(
                  'G-13, Islamabad • $_farmerLatitude, $_farmerLongitude',
                  style: const TextStyle(fontSize: 11, color: AppTheme.textMuted),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // Snap photo & Record Voice note
  Widget _buildMediaUploadSection(DiagnosticsController diagController) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          "Identify Crop Disease Pathogens",
          style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: AppTheme.textDark),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            // Snap Leaf photo card
            Expanded(
              child: InkWell(
                onTap: () {
                  diagController.setImage(File("dummy_leaf_rust.jpg"));
                  diagController.setInputText("gandum ke patay pe peela powder agaya hai");
                },
                child: _buildCard(
                  child: Container(
                    height: 100,
                    alignment: Alignment.center,
                    child: diagController.leafImage != null
                        ? Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: const [
                              Icon(Icons.check_circle, color: AppTheme.primaryGreen, size: 34),
                              SizedBox(height: 6),
                              Text("Leaf Captured", style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                            ],
                          )
                        : Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: const [
                              Icon(Icons.camera_alt_outlined, color: AppTheme.primaryGreen, size: 34),
                              SizedBox(height: 6),
                              Text("Snap Crop Leaf", style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                            ],
                          ),
                  ),
                ),
              ),
            ),
            const SizedBox(width: 12),
            // Hold to speak recorder card
            Expanded(
              child: InkWell(
                onTap: () {
                  diagController.setVoice(File("dummy_voice_request.wav"));
                },
                child: _buildCard(
                  child: Container(
                    height: 100,
                    alignment: Alignment.center,
                    child: diagController.voiceMemo != null
                        ? Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: const [
                              Icon(Icons.mic, color: AppTheme.primaryGreen, size: 34),
                              SizedBox(height: 6),
                              Text("Voice Note Loaded", style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                            ],
                          )
                        : Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: const [
                              Icon(Icons.mic_none_outlined, color: AppTheme.textMuted, size: 34),
                              SizedBox(height: 6),
                              Text("Hold & Speak", style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                            ],
                          ),
                  ),
                ),
              ),
            ),
          ],
        ),
        if (diagController.inputText.isNotEmpty) ...[
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: AppTheme.secondaryMint.withOpacity(0.3),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Row(
              children: [
                const Icon(Icons.translate, size: 16, color: AppTheme.primaryGreen),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Voice Transcription: "${diagController.inputText}"',
                    style: const TextStyle(fontSize: 11, color: AppTheme.primaryGreen, fontWeight: FontWeight.bold),
                  ),
                ),
              ],
            ),
          )
        ]
      ],
    );
  }

  // Budget Limits card
  Widget _buildBudgetConstraintSection() {
    return _buildCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Financial Budget Limit (PKR)',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark),
          ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _budgetController,
                  keyboardType: TextInputType.number,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                  decoration: InputDecoration(
                    hintText: "Enter budget limit",
                    filled: true,
                    fillColor: AppTheme.bgOffWhite,
                    contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: const BorderSide(color: AppTheme.secondaryMint),
                    ),
                    focusedBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: const BorderSide(color: AppTheme.primaryGreen),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: () {
                  setState(() {
                    _budgetController.text = "0";
                  });
                },
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppTheme.secondaryMint,
                  foregroundColor: AppTheme.primaryGreen,
                  elevation: 0,
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
                child: const Text('Safety Net (0)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
              ),
            ],
          ),
        ],
      ),
    );
  }

  // Run diagnostics trigger button
  Widget _buildActionButtons(DiagnosticsController diagController, BookingController bookController) {
    return ElevatedButton(
      onPressed: () async {
        final double budget = double.tryParse(_budgetController.text) ?? 1500.0;
        bookController.reset();
        await diagController.runDiagnosis(userBudget: budget);
      },
      style: ElevatedButton.styleFrom(
        backgroundColor: AppTheme.primaryGreen,
        foregroundColor: Colors.white,
        padding: const EdgeInsets.symmetric(vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(15)),
        elevation: 0.5,
      ),
      child: diagController.status == DiagnosticStatus.loading
          ? const SizedBox(
              height: 18,
              width: 18,
              child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
            )
          : const Text('🔍 Run AI Crop Diagnosis', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
    );
  }

  // Disease pathogen diagnostics cards with Outbreak contagion warnings
  Widget _buildDiagnosticResults(DiagnosticsController diagController, BookingController bookController) {
    if (diagController.status == DiagnosticStatus.clarificationNeeded) {
      return _buildCard(
        child: Column(
          children: [
            const Icon(Icons.help_outline, color: AppTheme.primaryGreen, size: 36),
            const SizedBox(height: 10),
            Text(
              diagController.clarificationQuestion,
              style: const TextStyle(fontWeight: FontWeight.bold, color: AppTheme.textDark, fontSize: 13),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceEvenly,
              children: [
                ElevatedButton(
                  onPressed: () {
                    diagController.setInputText("paton pe peela powder agaya hai");
                    diagController.runDiagnosis(userBudget: double.tryParse(_budgetController.text) ?? 1500.0);
                  },
                  child: const Text("Yellow Stripe / Rust"),
                ),
                ElevatedButton(
                  onPressed: () {
                    diagController.setInputText("paton pe safed keere");
                    diagController.runDiagnosis(userBudget: double.tryParse(_budgetController.text) ?? 1500.0);
                  },
                  child: const Text("Whitefly/Aphids"),
                ),
              ],
            )
          ],
        ),
      );
    }

    if (diagController.status != DiagnosticStatus.success || diagController.matchedDisease == null) {
      return const SizedBox.shrink();
    }

    final disease = diagController.matchedDisease!;
    return _buildCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                disease.diseaseName,
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: AppTheme.primaryGreen),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  color: Colors.red.shade50,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.red.shade200),
                ),
                child: Text(
                  'Urgency: ${disease.urgencyLevel}',
                  style: TextStyle(color: Colors.red.shade800, fontSize: 11, fontWeight: FontWeight.bold),
                ),
              )
            ],
          ),
          const SizedBox(height: 12),
          Text(
            'Symptoms: ${disease.symptomsUrdu}',
            style: const TextStyle(fontFamily: 'NotoNastaliqUrdu', fontSize: 13, color: AppTheme.textDark),
          ),
          const SizedBox(height: 8),
          Text('Causes: ${disease.causes}', style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
          
          // Spread Prevention Contagion warning panel
          const SizedBox(height: 12),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: Colors.orange.shade50,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.orange.shade200),
            ),
            child: Row(
              children: [
                Icon(Icons.warning_amber_rounded, color: Colors.orange.shade800, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    "Contagion Rate is ${disease.contagionRate}. Triggered geofenced SpreadPrevention WhatsApp alerts to 5 neighboring farms within 2.5km.",
                    style: TextStyle(fontSize: 11, color: Colors.orange.shade800, fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
          ),
          
          const SizedBox(height: 14),
          const Text('Recommended Treatment Plan:', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
          const SizedBox(height: 6),
          ...disease.treatments.map((treatment) => Padding(
                padding: const EdgeInsets.only(bottom: 4.0),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('• ', style: TextStyle(color: AppTheme.primaryGreen, fontWeight: FontWeight.bold)),
                    Expanded(child: Text(treatment, style: const TextStyle(fontSize: 12))),
                  ],
                ),
              )),
          const SizedBox(height: 16),
          ElevatedButton(
            onPressed: () {
              final double budget = double.tryParse(_budgetController.text) ?? 1500.0;
              bookController.findProviders(
                farmerLat: _farmerLatitude,
                farmerLon: _farmerLongitude,
                diseaseUrgency: disease.urgencyLevel,
                budget: budget,
              );
            },
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.secondaryMint,
              foregroundColor: AppTheme.primaryGreen,
              elevation: 0,
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            ),
            child: bookController.status == BookingStatus.matching
                ? const SizedBox(height: 16, width: 16, child: CircularProgressIndicator(color: AppTheme.primaryGreen))
                : const Text('🤝 Search Ranked Response Providers', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
          )
        ],
      ),
    );
  }

  // Doctor match cards
  Widget _buildMatchedProviders(DiagnosticsController diagController, BookingController bookController) {
    if (bookController.status == BookingStatus.idle || bookController.providers.isEmpty) {
      return const SizedBox.shrink();
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text(
          "Ranked Service Provider Matches",
          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark),
        ),
        const SizedBox(height: 10),
        ...bookController.providers.map((provider) {
          final isSelected = bookController.selectedProvider?.providerId == provider.providerId;
          return Padding(
            padding: const EdgeInsets.only(bottom: 10.0),
            child: InkWell(
              onTap: () {
                bookController.selectProvider(provider, diagController.matchedDisease?.urgencyLevel ?? "Medium");
              },
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: isSelected ? AppTheme.secondaryMint.withOpacity(0.3) : Colors.white,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(
                    color: isSelected ? AppTheme.primaryGreen : AppTheme.secondaryMint,
                    width: 1.5,
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          provider.name,
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: AppTheme.textDark),
                        ),
                        Row(
                          children: [
                            const Icon(Icons.star, color: Colors.orange, size: 14),
                            Text(' ${provider.rating}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                          ],
                        )
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(provider.role, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                    const SizedBox(height: 6),
                    Text('Skills: ${provider.skills.join(", ")}', style: const TextStyle(fontSize: 10)),
                    const SizedBox(height: 10),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          provider.standardFee == 0 ? 'Standard Fee: Free' : 'Standard Fee: PKR ${provider.standardFee}',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.primaryGreen),
                        ),
                        Text(
                          'On-Time: ${(provider.reliabilityScore * 100).toInt()}%',
                          style: const TextStyle(fontSize: 10, color: AppTheme.textMuted),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        }),
        if (bookController.selectedProvider != null) ...[
          const SizedBox(height: 16),
          _buildPricingInvoice(bookController),
        ],
      ],
    );
  }

  // Invoice dynamic details showing Safety Net NGO subsidies
  Widget _buildPricingInvoice(BookingController bookController) {
    return _buildCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            "🧾 Dynamic Service Receipt",
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark),
          ),
          const Divider(color: AppTheme.secondaryMint, height: 16),
          _buildReceiptRow("Standard Consultation Fee", "PKR ${bookController.visitFee}"),
          _buildReceiptRow("Geofenced Travel Costs (3.5 km)", "PKR ${bookController.distanceCost.toInt()}"),
          _buildReceiptRow("Urgency Surge Surcharge", "PKR ${bookController.surgeFee}"),
          _buildReceiptRow("Severity Pathogen Premium", "PKR ${bookController.severityPremium}"),
          if (bookController.safetyNetSubsidy > 0)
            _buildReceiptRow("Safety Net NGO Subsidy", "- PKR ${bookController.safetyNetSubsidy}", isGreen: true),
          const Divider(color: AppTheme.secondaryMint, height: 16),
          _buildReceiptRow("Grand Total Fare", "PKR ${bookController.totalPrice}", isBold: true),
          const SizedBox(height: 16),
          ElevatedButton(
            onPressed: () {
              bookController.confirmBooking();
            },
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.primaryGreen,
              foregroundColor: Colors.white,
              padding: const EdgeInsets.symmetric(vertical: 12),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
              elevation: 0,
            ),
            child: const Text('🚀 Confirm & Dispatch Crop Doctor', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
          )
        ],
      ),
    );
  }

  Widget _buildReceiptRow(String label, String value, {bool isBold = false, bool isGreen = false}) {
    Color valColor = isGreen ? Colors.green.shade700 : AppTheme.textDark;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3.0),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontWeight: isBold ? FontWeight.bold : FontWeight.normal, fontSize: 11)),
          Text(value,
              style: TextStyle(
                  fontWeight: isBold ? FontWeight.bold : FontWeight.normal, fontSize: 11, color: valColor)),
        ],
      ),
    );
  }

  // Antigravity drawer trigger bar
  Widget _buildBottomStatusBar(DiagnosticsController diagController, BookingController bookController) {
    if (diagController.activeTrace == null) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: const BoxDecoration(
        color: Colors.white,
        border: Border(top: BorderSide(color: AppTheme.secondaryMint)),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              const Icon(Icons.psychology, color: AppTheme.primaryGreen),
              const SizedBox(width: 8),
              Text(
                bookController.status == BookingStatus.completed
                    ? "Status: Crop Treated Successfully"
                    : bookController.status == BookingStatus.enRoute
                        ? "Status: Doctor En-Route"
                        : "Status: Diagnostic Trace Active",
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: AppTheme.textDark),
              ),
            ],
          ),
          ElevatedButton.icon(
            onPressed: () {
              _showAgentsMindDrawer(context, diagController.activeTrace!, bookController);
            },
            icon: const Icon(Icons.psychology_outlined, size: 14, color: Colors.white),
            label: const Text('Agent\'s Mind', style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 11)),
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.primaryGreen,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            ),
          )
        ],
      ),
    );
  }

  // Antigravity trace vertical timeline modal drawer
  void _showAgentsMindDrawer(BuildContext context, AgentTraceModel trace, BookingController bookController) {
    showModalBottomSheet(
      context: context,
      backgroundColor: Colors.transparent,
      isScrollControlled: true,
      builder: (context) {
        return Container(
          height: MediaQuery.of(context).size.height * 0.75,
          decoration: const BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.vertical(top: Radius.circular(30)),
            border: Border(
              top: BorderSide(color: AppTheme.secondaryMint, width: 2),
            ),
          ),
          child: Column(
            children: [
              const SizedBox(height: 12),
              Container(width: 40, height: 5, decoration: BoxDecoration(color: Colors.grey.shade300, borderRadius: BorderRadius.circular(10))),
              const SizedBox(height: 20),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20.0),
                child: Row(
                  children: const [
                    Icon(Icons.psychology, color: AppTheme.primaryGreen, size: 28),
                    SizedBox(width: 10),
                    Text('Google Antigravity Cognitive Mind',
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppTheme.textDark)),
                  ],
                ),
              ),
              const Divider(color: AppTheme.secondaryMint, height: 30),
              Expanded(
                child: ListView(
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  children: [
                    const Text('Active Task Workplan:', style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.textDark, fontSize: 13)),
                    const SizedBox(height: 10),
                    ...trace.tasks.map((task) => Padding(
                          padding: const EdgeInsets.only(bottom: 8.0),
                          child: Row(
                            children: [
                              Icon(
                                task.status == "COMPLETED" ? Icons.check_circle : Icons.radio_button_unchecked,
                                color: task.status == "COMPLETED" ? AppTheme.primaryGreen : AppTheme.textMuted,
                                size: 18,
                              ),
                              const SizedBox(width: 10),
                              Text('Step ${task.step}: ${task.action}',
                                  style: TextStyle(
                                      color: task.status == "COMPLETED" ? AppTheme.textDark : AppTheme.textMuted,
                                      fontSize: 11,
                                      fontWeight: task.status == "COMPLETED" ? FontWeight.bold : FontWeight.normal)),
                            ],
                          ),
                        )),
                    const Divider(color: AppTheme.secondaryMint, height: 30),
                    const Text('Antigravity step-by-step Reasoning Trace:',
                        style: TextStyle(fontWeight: FontWeight.bold, color: AppTheme.textDark, fontSize: 13)),
                    const SizedBox(height: 16),
                    ...trace.reasoningSteps.map((step) => _buildReasoningTimelineNode(step)),
                    if (bookController.status == BookingStatus.dispute) ...[
                      const Divider(color: AppTheme.secondaryMint, height: 30),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.red.shade50,
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(color: Colors.red.shade200),
                        ),
                        child: Text('🚨 Active Dispute Triggered:\n${bookController.disputeMessage}',
                            style: TextStyle(color: Colors.red.shade800, fontSize: 11, fontWeight: FontWeight.bold)),
                      ),
                    ],
                  ],
                ),
              )
            ],
          ),
        );
      },
    );
  }

  Widget _buildReasoningTimelineNode(ReasoningStep step) {
    Color iconColor = AppTheme.primaryGreen;
    IconData icon = Icons.remove_red_eye;
    
    if (step.type == "Inference") {
      iconColor = Colors.teal;
      icon = Icons.insights;
    } else if (step.type == "Decision") {
      iconColor = Colors.orange.shade800;
      icon = Icons.gavel;
    }

    return Padding(
      padding: const EdgeInsets.only(bottom: 16.0),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(color: iconColor.withOpacity(0.1), shape: BoxShape.circle),
            child: Icon(icon, color: iconColor, size: 18),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(step.type.toUpperCase(),
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 10, color: iconColor)),
                const SizedBox(height: 4),
                Text(step.content, style: const TextStyle(fontSize: 11, color: AppTheme.textDark)),
              ],
            ),
          )
        ],
      ),
    );
  }

  // Base card styling
  Widget _buildCard({required Widget child}) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: AppTheme.secondaryMint, width: 1.5),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withOpacity(0.015),
            blurRadius: 8,
            offset: const Offset(0, 4),
          )
        ],
      ),
      child: child,
    );
  }
}
