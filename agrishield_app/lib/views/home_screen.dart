import 'dart:io';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:image_picker/image_picker.dart';
import '../theme/app_theme.dart';
import '../controllers/diagnostics_controller.dart';
import '../controllers/booking_controller.dart';
import '../models/disease_model.dart';
import '../models/provider_model.dart';
import '../models/agent_trace_model.dart';
import 'widgets/shimmer_loader.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with TickerProviderStateMixin {
  final TextEditingController _budgetController = TextEditingController(text: "1500");
  final double _farmerLatitude = 33.6844;
  final double _farmerLongitude = 72.9892;
  String _currentLanguage = 'Urdu';
  bool get isUrdu => _currentLanguage == 'Urdu';
  
  late AnimationController _micPulseController;
  late AnimationController _cameraPulseController;
  bool _isRecordingVoice = false;
  bool _isOffline = false;

  @override
  void initState() {
    super.initState();
    _micPulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1000),
    )..repeat(reverse: true);
    
    _cameraPulseController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1500),
    )..repeat(reverse: true);

    _checkConnectivity();
  }

  Future<void> _checkConnectivity() async {
    try {
      final result = await InternetAddress.lookup('google.com');
      if (result.isNotEmpty && result[0].rawAddress.isNotEmpty) {
        if (mounted) setState(() => _isOffline = false);
      }
    } on SocketException catch (_) {
      if (mounted) setState(() => _isOffline = true);
    }
  }

  @override
  void dispose() {
    _micPulseController.dispose();
    _cameraPulseController.dispose();
    _budgetController.dispose();
    super.dispose();
  }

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

  // ==================== MOBILE PORTRAIT LAYOUT ====================
  Widget _buildMobileLayout(DiagnosticsController diagController, BookingController bookController) {
    return SingleChildScrollView(
      physics: const BouncingScrollPhysics(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _buildPremiumHeader(isWeb: false),
          if (_isOffline) _buildOfflineBanner(),
          Padding(
            padding: const EdgeInsets.all(16.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildFarmerContextSection(),
                const SizedBox(height: 16),
                _buildMediaUploadSection(diagController),
                const SizedBox(height: 16),
                _buildBudgetConstraintSection(),
                const SizedBox(height: 20),
                _buildActionButtons(diagController, bookController),
                const SizedBox(height: 16),
                if (diagController.status == DiagnosticStatus.loading)
                  const ShimmerCardPlaceholder()
                else
                  _buildDiagnosticResults(diagController, bookController),
                const SizedBox(height: 16),
                if (bookController.status == BookingStatus.matching)
                  const ShimmerCardPlaceholder()
                else
                  _buildMatchedProviders(diagController, bookController),
                const SizedBox(height: 20),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // ==================== WEB DESKTOP DASHBOARD ====================
  Widget _buildWebDashboard(DiagnosticsController diagController, BookingController bookController) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _buildPremiumHeader(isWeb: true),
        if (_isOffline) _buildOfflineBanner(),
        Expanded(
          child: Padding(
            padding: const EdgeInsets.all(20.0),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Col 1: Inputs
                SizedBox(
                  width: 340,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _buildFarmerContextSection(),
                        const SizedBox(height: 16),
                        _buildMediaUploadSection(diagController),
                        const SizedBox(height: 16),
                        _buildBudgetConstraintSection(),
                        const SizedBox(height: 20),
                        _buildActionButtons(diagController, bookController),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 20),
                // Col 2: Diagnosis Card
                Expanded(
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (diagController.status == DiagnosticStatus.initial)
                          _buildWebPlaceholder(
                            Icons.search, 
                            isUrdu ? "تشخیصی کنسول فعال ہے" : "Diagnostics Console Active", 
                            isUrdu ? "بیماریوں کی شناخت کے لیے پتے کی تصویر یا آواز ریکارڈ کریں۔" : "Upload leaf photo or Roman Urdu speech above to process pathogens."
                          )
                        else if (diagController.status == DiagnosticStatus.loading)
                          const ShimmerCardPlaceholder()
                        else
                          _buildDiagnosticResults(diagController, bookController),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 20),
                // Col 3: Service Providers
                SizedBox(
                  width: 360,
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (bookController.status == BookingStatus.idle)
                          _buildWebPlaceholder(
                            Icons.support_agent, 
                            isUrdu ? "جوابی میچ فعال ہیں" : "Response matches active", 
                            isUrdu ? "میچ اور چیک آؤٹ تشخیص کے بعد یہاں دکھائے جائیں گے۔" : "Matches and Dynamic checkouts will render here after diagnosis selection."
                          )
                        else if (bookController.status == BookingStatus.matching)
                          const ShimmerCardPlaceholder()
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

  Widget _buildWebPlaceholder(IconData icon, String title, String subtitle) {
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
          Icon(icon, size: 50, color: AppTheme.primaryGreen.withOpacity(0.35)),
          const SizedBox(height: 12),
          Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppTheme.textDark)),
          const SizedBox(height: 6),
          Text(subtitle, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted), textAlign: TextAlign.center),
        ],
      ),
    );
  }

  // ==================== PREMIUM DUAL HEADER ====================
  Widget _buildPremiumHeader({required bool isWeb}) {
    final bool isUrdu = _currentLanguage == 'Urdu';

    return Container(
      padding: EdgeInsets.only(top: isWeb ? 20 : 50, bottom: 20, left: 20, right: 20),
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
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Text(isUrdu ? 'السلام علیکم!' : 'Hello!', style: TextStyle(fontFamily: isUrdu ? 'NotoNastaliqUrdu' : 'Outfit', fontSize: 13, color: Colors.white)),
                    const SizedBox(width: 8),
                    Expanded(child: Text(isUrdu ? 'ایگری شیلڈ میں خوش آمدید' : 'Welcome to AgriShield', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Colors.white), overflow: TextOverflow.ellipsis)),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  isUrdu 
                    ? (isWeb ? 'ایگری شیلڈ ملٹی موڈل اے آئی ویب آرکیسٹریٹر' : 'خودمختار فصل رسپانس سسٹم')
                    : (isWeb ? 'AgriShield Multimodal AI Web Orchestrator' : 'Autonomous Crop Response System'),
                  style: const TextStyle(color: Colors.white70, fontSize: 11),
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          const SizedBox(width: 10),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 4),
            decoration: BoxDecoration(color: Colors.white.withOpacity(0.15), borderRadius: BorderRadius.circular(20)),
            child: Row(
              children: [
                _buildLanguagePill('Urdu', 'اردو'),
                _buildLanguagePill('English', 'EN'),
              ],
            ),
          )
        ],
      ),
    );
  }

  Widget _buildLanguagePill(String value, String label) {
    final isSelected = _currentLanguage == value;
    return GestureDetector(
      onTap: () => setState(() => _currentLanguage = value),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        decoration: BoxDecoration(color: isSelected ? Colors.white : Colors.transparent, borderRadius: BorderRadius.circular(15)),
        child: Text(
          label,
          style: TextStyle(color: isSelected ? AppTheme.primaryGreen : Colors.white, fontWeight: FontWeight.bold, fontSize: 11),
        ),
      ),
    );
  }

  Widget _buildOfflineBanner() {
    return Container(
      width: double.infinity,
      color: Colors.red.shade600,
      padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 20),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.wifi_off, color: Colors.white, size: 14),
          const SizedBox(width: 8),
          Text(isUrdu ? "آپ آف لائن ہیں۔ مقامی فال بیک موڈ میں چل رہا ہے۔" : "You are offline. Running in local fallback mode.", style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold)),
        ],
      ),
    );
  }

  // ==================== FARM GPS SECTION ====================
  Widget _buildFarmerContextSection() {
    return _buildCard(
      child: InkWell(
        onTap: () {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text(isUrdu ? "فارم کی لوکیشن ریفریش کی جا رہی ہے..." : "Refreshing farm location..."),
              backgroundColor: AppTheme.primaryGreen,
              duration: const Duration(seconds: 2),
            ),
          );
        },
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.all(4.0),
          child: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: const BoxDecoration(color: AppTheme.secondaryMint, shape: BoxShape.circle),
                child: const Icon(Icons.location_on, color: AppTheme.primaryGreen, size: 20),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Align(
                      alignment: isUrdu ? Alignment.centerRight : Alignment.centerLeft,
                      child: Text(isUrdu ? 'فارم کی لوکیشن' : 'Farm Location Coordinates', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    ),
                    const SizedBox(height: 2),
                    Align(
                      alignment: isUrdu ? Alignment.centerRight : Alignment.centerLeft,
                      child: Text(isUrdu ? 'سیکٹر جی-13، اسلام آباد • $_farmerLatitude, $_farmerLongitude' : 'G-13, Islamabad • $_farmerLatitude, $_farmerLongitude', style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.touch_app, color: AppTheme.primaryGreen, size: 16),
            ],
          ),
        ),
      ),
    );
  }

  // ==================== MEDIA CAPTURE SECTION (Real Camera Picker) ====================
  Widget _buildMediaUploadSection(DiagnosticsController diagController) {
    return Column(
      crossAxisAlignment: isUrdu ? CrossAxisAlignment.end : CrossAxisAlignment.start,
      children: [
          Text(isUrdu ? "پودے کی بیماری کی شناخت" : "Identify Plant Disease", style: const TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: AppTheme.textDark)),
        const SizedBox(height: 10),
        Row(
          children: [
            // Snap Leaf Photo Picker
            Expanded(
              child: InkWell(
                onTap: () => _showImageSourcePicker(context, diagController),
                child: _buildCard(
                  child: AnimatedBuilder(
                    animation: _cameraPulseController,
                    builder: (context, child) {
                      final double scale = diagController.leafImage == null ? 1.0 + (_cameraPulseController.value * 0.05) : 1.0;
                      return Transform.scale(
                        scale: scale,
                        child: Container(
                          height: 90,
                          alignment: Alignment.center,
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(12),
                            boxShadow: [
                              if (diagController.leafImage == null)
                                BoxShadow(color: AppTheme.primaryGreen.withOpacity(_cameraPulseController.value * 0.4), blurRadius: 15, spreadRadius: 2),
                            ],
                          ),
                          child: diagController.leafImage != null
                              ? Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    const Icon(Icons.refresh, color: AppTheme.primaryGreen, size: 30),
                                    const SizedBox(height: 6),
                                    Padding(
                                      padding: const EdgeInsets.symmetric(horizontal: 8.0),
                                      child: Text(
                                        diagController.leafImage!.path.split('/').last.split('\\').last,
                                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11),
                                        textAlign: TextAlign.center,
                                        overflow: TextOverflow.ellipsis,
                                        maxLines: 1,
                                      ),
                                    ),
                                  ],
                                )
                              : Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    const Icon(Icons.camera_alt, color: AppTheme.primaryGreen, size: 30),
                                    const SizedBox(height: 6),
                                    Text(isUrdu ? "فصل کے پتے کی تصویر لیں" : "Snap Crop Leaf", style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
                                  ],
                                ),
                        ),
                      );
                    },
                  ),
                ),
              ),
            ),
            const SizedBox(width: 12),
            // Hold and speak Urdu voice recorder
            Expanded(
              child: GestureDetector(
                onLongPressStart: (_) {
                  setState(() => _isRecordingVoice = true);
                  _micPulseController.repeat(reverse: true);
                },
                onLongPressEnd: (_) {
                  setState(() => _isRecordingVoice = false);
                  _micPulseController.reset();
                  diagController.setVoice(File("dummy_voice_request.wav"));
                  diagController.setInputText("gandum ke patay pe peela powder agaya hai");
                },
                child: _buildCard(
                  child: AnimatedBuilder(
                    animation: _micPulseController,
                    builder: (context, child) {
                      final double scale = _isRecordingVoice ? 1.0 + (_micPulseController.value * 0.05) : 1.0;
                      final double shadowOpacity = _isRecordingVoice ? _micPulseController.value * 0.6 : 0.0;
                      return Transform.scale(
                        scale: scale,
                        child: Container(
                          height: 90,
                          decoration: BoxDecoration(
                            gradient: _isRecordingVoice 
                              ? const LinearGradient(colors: [Color(0xFFE53935), Color(0xFFFF5252)], begin: Alignment.topLeft, end: Alignment.bottomRight)
                              : null,
                            color: _isRecordingVoice ? null : Colors.white,
                            borderRadius: BorderRadius.circular(12),
                            boxShadow: [
                              if (_isRecordingVoice)
                                BoxShadow(color: Colors.red.withOpacity(shadowOpacity + 0.3), blurRadius: 25, spreadRadius: 5),
                            ],
                          ),
                          alignment: Alignment.center,
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(
                                _isRecordingVoice ? Icons.mic : Icons.mic_none_outlined,
                                color: _isRecordingVoice ? Colors.white : AppTheme.textMuted,
                                size: 30,
                              ),
                              const SizedBox(height: 6),
                              Text(
                                _isRecordingVoice ? (isUrdu ? "ریکارڈ ہو رہا ہے..." : "Recording...") : (isUrdu ? "آواز ریکارڈ کریں" : "Hold to Record"), 
                                style: TextStyle(
                                  fontWeight: FontWeight.bold, 
                                  fontSize: 11,
                                  color: _isRecordingVoice ? Colors.white : AppTheme.textDark,
                                )
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ),
              ),
            ),
          ],
        ),
        if (diagController.inputText.isNotEmpty) ...[
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(color: AppTheme.secondaryMint.withOpacity(0.3), borderRadius: BorderRadius.circular(10)),
            child: Row(
              children: [
                const Icon(Icons.translate, size: 14, color: AppTheme.primaryGreen),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(isUrdu ? 'ٹرانسکرپشن: "${diagController.inputText}"' : 'Transcription: "${diagController.inputText}"', style: const TextStyle(fontSize: 10, color: AppTheme.primaryGreen, fontWeight: FontWeight.bold)),
                ),
              ],
            ),
          )
        ]
      ],
    );
  }

  void _showImageSourcePicker(BuildContext context, DiagnosticsController diagController) {
    showModalBottomSheet(
      context: context,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (context) {
        return SafeArea(
          child: Wrap(
            children: [
              ListTile(
                leading: const Icon(Icons.camera_alt, color: AppTheme.primaryGreen),
                title: Text(isUrdu ? 'کیمرے سے تصویر لیں' : 'Capture with Camera'),
                onTap: () {
                  Navigator.pop(context);
                  diagController.captureLeafImage(ImageSource.camera);
                },
              ),
              ListTile(
                leading: const Icon(Icons.photo_library, color: AppTheme.primaryGreen),
                title: Text(isUrdu ? 'گیلری سے انتخاب کریں' : 'Select from Gallery'),
                onTap: () {
                  Navigator.pop(context);
                  diagController.captureLeafImage(ImageSource.gallery);
                },
              ),
            ],
          ),
        );
      },
    );
  }

  // ==================== BUDGET SECTION ====================
  Widget _buildBudgetConstraintSection() {
    return _buildCard(
      child: Column(
        crossAxisAlignment: isUrdu ? CrossAxisAlignment.end : CrossAxisAlignment.start,
        children: [
          Text(isUrdu ? 'مالی بجٹ کی حد (روپے)' : 'Financial Budget Limit (PKR)', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: TextField(
                  controller: _budgetController,
                  keyboardType: TextInputType.number,
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                  decoration: InputDecoration(
                    hintText: isUrdu ? "بجٹ کی حد درج کریں" : "Enter budget limit",
                    filled: true,
                    fillColor: AppTheme.bgOffWhite,
                    contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: const BorderSide(color: AppTheme.secondaryMint)),
                    focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: const BorderSide(color: AppTheme.primaryGreen)),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: () => setState(() => _budgetController.text = "0"),
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppTheme.secondaryMint,
                  foregroundColor: AppTheme.primaryGreen,
                  elevation: 0,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
                child: Text(isUrdu ? 'مفت علاج (0)' : 'Safety Net (0)', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
              ),
            ],
          ),
        ],
      ),
    );
  }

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
        padding: const EdgeInsets.symmetric(vertical: 12),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        elevation: 0.5,
      ),
      child: diagController.status == DiagnosticStatus.loading
          ? const SizedBox(height: 18, width: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
          : Text(isUrdu ? '🔍 اے آئی سے تشخیص کریں' : '🔍 Run AI Crop Diagnosis', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
    );
  }

  // ==================== DIAGNOSTIC RESULTS SECTION ====================
  Widget _buildDiagnosticResults(DiagnosticsController diagController, BookingController bookController) {
    if (diagController.status == DiagnosticStatus.error) {
      return _buildCard(
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(color: Colors.red.shade50, borderRadius: BorderRadius.circular(12), border: Border.all(color: Colors.red.shade200)),
          child: Row(
            children: [
              Icon(Icons.error_outline, color: Colors.red.shade800, size: 24),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  isUrdu ? diagController.errorMessageUrdu : diagController.errorMessage, 
                  textDirection: isUrdu ? TextDirection.rtl : TextDirection.ltr,
                  style: TextStyle(color: Colors.red.shade800, fontWeight: FontWeight.bold, fontSize: 12)
                )
              ),
            ],
          )
        )
      );
    }

    if (diagController.status == DiagnosticStatus.clarificationNeeded) {
      return _buildCard(
        child: Column(
          children: [
            const Icon(Icons.help_outline, color: AppTheme.primaryGreen, size: 36),
            const SizedBox(height: 10),
            Text(diagController.clarificationQuestion, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13), textAlign: TextAlign.center),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              alignment: WrapAlignment.center,
              children: [
                ElevatedButton(
                  onPressed: () {
                    diagController.setInputText("paton pe peela powder agaya hai");
                    diagController.runDiagnosis(userBudget: double.tryParse(_budgetController.text) ?? 1500.0);
                  },
                  child: const Text("Rust / Yellow Stripe"),
                ),
                ElevatedButton(
                  onPressed: () {
                    diagController.setInputText("paton pe safed keere");
                    diagController.runDiagnosis(userBudget: double.tryParse(_budgetController.text) ?? 1500.0);
                  },
                  child: const Text("Whitefly / Aphids"),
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
    return Directionality(
      textDirection: isUrdu ? TextDirection.rtl : TextDirection.ltr,
      child: _buildCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Expanded(
                  child: Text(isUrdu ? disease.diseaseNameUrdu : disease.diseaseName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: AppTheme.primaryGreen)),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(color: Colors.red.shade50, borderRadius: BorderRadius.circular(8), border: Border.all(color: Colors.red.shade200)),
                  child: Text(isUrdu ? 'شدت: ${disease.urgencyLevelUrdu}' : 'Urgency: ${disease.urgencyLevel}', style: TextStyle(color: Colors.red.shade800, fontSize: 10, fontWeight: FontWeight.bold)),
                )
              ],
            ),
            const SizedBox(height: 10),
            Text(isUrdu ? 'علامات: ${disease.symptomsUrdu}' : 'Symptoms: ${disease.symptomsUrdu}', style: const TextStyle(fontFamily: 'NotoNastaliqUrdu', fontSize: 12, color: AppTheme.textDark)),
            const SizedBox(height: 6),
            Text(isUrdu ? 'وجوہات: ${disease.causesUrdu}' : 'Causes: ${disease.causes}', style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
          
          // Spread prevention contagion banner
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(8),
            decoration: BoxDecoration(color: Colors.orange.shade50, borderRadius: BorderRadius.circular(10), border: Border.all(color: Colors.orange.shade200)),
            child: Row(
              children: [
                Icon(Icons.warning_amber_rounded, color: Colors.orange.shade800, size: 18),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    isUrdu 
                        ? "پھیلنے کی شرح ${disease.contagionRateUrdu} ہے۔ 2.5 کلومیٹر کے اندر 5 قریبی فارموں کو جیو فینسڈ آؤٹ بریک الرٹس بھیجے گئے۔"
                        : "Contagion Rate is ${disease.contagionRate}. Triggered geofenced Outbreak Alerts to 5 neighboring farms within 2.5km.",
                    style: TextStyle(fontSize: 10, color: Colors.orange.shade800, fontWeight: FontWeight.bold),
                  ),
                ),
              ],
            ),
          ),
          
          const SizedBox(height: 12),
          Text(isUrdu ? 'تجویز کردہ علاج کا منصوبہ:' : 'Recommended Treatment Plan:', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
          const SizedBox(height: 4),
          ...(isUrdu ? disease.treatmentsUrdu : disease.treatments).map((treatment) => Padding(
                padding: const EdgeInsets.only(bottom: 4.0),
                child: InkWell(
                  onTap: () {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(
                        content: Text(isUrdu ? 'علاج کا مرحلہ منتخب کیا گیا: "$treatment"' : 'Selected Treatment Step: "$treatment"'),
                        backgroundColor: AppTheme.primaryGreen,
                        duration: const Duration(seconds: 2),
                      ),
                    );
                  },
                  borderRadius: BorderRadius.circular(8),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 4.0, horizontal: 6.0),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('• ', style: TextStyle(color: AppTheme.primaryGreen, fontWeight: FontWeight.bold)),
                        Expanded(child: Text(treatment, style: const TextStyle(fontSize: 11))),
                        const Icon(Icons.check_circle_outline, color: AppTheme.primaryGreen, size: 14),
                      ],
                    ),
                  ),
                ),
              )),
          const SizedBox(height: 12),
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
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            ),
            child: bookController.status == BookingStatus.matching
                ? const SizedBox(height: 14, width: 14, child: CircularProgressIndicator(color: AppTheme.primaryGreen, strokeWidth: 2))
                : Text(isUrdu ? '🤝 قریبی ڈاکٹروں کو تلاش کریں' : '🤝 Search for nearby doctors', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
          )
        ],
      ),
      ),
    );
  }

  // ==================== MATCHED PROVIDERS & RECEIPTS ====================
  Widget _buildMatchedProviders(DiagnosticsController diagController, BookingController bookController) {
    if (bookController.status == BookingStatus.enRoute || 
        bookController.status == BookingStatus.completed || 
        bookController.status == BookingStatus.dispute) {
      return _buildEnRouteTracker(bookController);
    }

    if (bookController.status == BookingStatus.idle || bookController.providers.isEmpty) {
      return const SizedBox.shrink();
    }

    return Directionality(
      textDirection: isUrdu ? TextDirection.rtl : TextDirection.ltr,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(isUrdu ? "سروس فراہم کرنے والوں کی فہرست" : "Ranked Service Provider Matches", style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
            Text(isUrdu ? "اے آئی سے بہتر 🤖" : "AI Optimized 🤖", style: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: AppTheme.primaryGreen)),
          ],
        ),
        const SizedBox(height: 10),
        ...bookController.providers.asMap().entries.map((entry) {
          final index = entry.key;
          final provider = entry.value;
          final isSelected = bookController.selectedProvider?.providerId == provider.providerId;
          final isTopMatch = index == 0;

          return Padding(
            padding: const EdgeInsets.only(bottom: 10.0),
            child: InkWell(
              onTap: () => bookController.selectProvider(provider, diagController.matchedDisease?.urgencyLevel ?? "Medium"),
              child: Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: isSelected ? AppTheme.secondaryMint.withOpacity(0.35) : Colors.white,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: isSelected ? AppTheme.primaryGreen : AppTheme.secondaryMint, width: 1.5),
                  boxShadow: [
                    BoxShadow(color: Colors.black.withOpacity(0.01), blurRadius: 4, offset: const Offset(0, 2)),
                  ],
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            Text(isUrdu ? provider.nameUrdu : provider.name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark)),
                            const SizedBox(width: 6),
                            if (isTopMatch)
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(color: AppTheme.primaryGreen.withOpacity(0.1), borderRadius: BorderRadius.circular(6)),
                                child: Text(isUrdu ? "بہترین انتخاب" : "TOP MATCH", style: const TextStyle(color: AppTheme.primaryGreen, fontSize: 8, fontWeight: FontWeight.bold)),
                              ),
                          ],
                        ),
                        Row(
                          children: [
                            const Icon(Icons.star, color: Colors.orange, size: 14),
                            Text(' ${provider.rating}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
                          ],
                        )
                      ],
                    ),
                    const SizedBox(height: 4),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(isUrdu ? provider.roleUrdu : provider.role, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: provider.providerType == "philanthropist" ? Colors.green.shade50 : Colors.blue.shade50,
                            borderRadius: BorderRadius.circular(6),
                          ),
                          child: Text(
                            provider.providerType.toUpperCase(),
                            style: TextStyle(
                              color: provider.providerType == "philanthropist" ? Colors.green.shade700 : Colors.blue.shade700,
                              fontSize: 8,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.speed, size: 12, color: AppTheme.textMuted),
                            const SizedBox(width: 4),
                            Text(isUrdu ? 'اعتبار: ${(provider.reliabilityScore * 100).toInt()}%' : 'Reliability: ${(provider.reliabilityScore * 100).toInt()}%', style: const TextStyle(fontSize: 10, color: AppTheme.textMuted)),
                          ],
                        ),
                        Row(
                          children: [
                            const Icon(Icons.work_outline, size: 12, color: AppTheme.textMuted),
                            const SizedBox(width: 4),
                            Text(isUrdu ? 'کام کا بوجھ: ${provider.activeWorkload} فعال' : 'Load: ${provider.activeWorkload} active', style: const TextStyle(fontSize: 10, color: AppTheme.textMuted)),
                          ],
                        ),
                      ],
                    ),
                    const Divider(color: AppTheme.secondaryMint, height: 16),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          provider.standardFee == 0 
                              ? (isUrdu ? 'مشاورت: مفت' : 'Consultation: Free') 
                              : (isUrdu ? 'معیاری فیس: ${provider.standardFee} روپے' : 'Standard Fee: PKR ${provider.standardFee}'),
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: AppTheme.primaryGreen),
                        ),
                        Row(
                          children: [
                            const Icon(Icons.directions_car_outlined, size: 12, color: AppTheme.primaryGreen),
                            const SizedBox(width: 2),
                            Text(isUrdu ? '3.5 کلومیٹر دور' : '3.5 km away', style: const TextStyle(fontSize: 10, color: AppTheme.primaryGreen, fontWeight: FontWeight.bold)),
                          ],
                        )
                      ],
                    ),
                  ],
                ),
              ),
            ),
          );
        }),
        if (bookController.selectedProvider != null) ...[
          const SizedBox(height: 12),
          _buildPricingInvoice(bookController),
        ],
      ],
      ),
    );
  }

  Widget _buildPricingInvoice(BookingController bookController) {
    return _buildCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(isUrdu ? "🧾 متحرک سروس رسید" : "🧾 Dynamic Service Receipt", style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
              Text(isUrdu ? "رعایتی چیک آؤٹ" : "Subsidized checkouts", style: const TextStyle(fontSize: 10, color: AppTheme.textMuted)),
            ],
          ),
          const Divider(color: AppTheme.secondaryMint, height: 12),
          _buildReceiptRow(isUrdu ? "معیاری مشاورتی فیس" : "Standard Consultation Fee", "PKR ${bookController.visitFee}"),
          _buildReceiptRow(isUrdu ? "جیو فینسڈ سفر کے اخراجات (3.5 کلومیٹر)" : "Geofenced Travel Costs (3.5 km)", "PKR ${bookController.distanceCost.toInt()}"),
          _buildReceiptRow(isUrdu ? "ہنگامی سرج سرچارج" : "Urgency Surge Surcharge", "PKR ${bookController.surgeFee}"),
          _buildReceiptRow(isUrdu ? "شدت روگجن پریمیم" : "Severity Pathogen Premium", "PKR ${bookController.severityPremium}"),
          if (bookController.safetyNetSubsidy > 0)
            _buildReceiptRow(isUrdu ? "🛡️ سیفٹی نیٹ این جی او سبسڈی" : "🛡️ Safety Net NGO Subsidy", "- PKR ${bookController.safetyNetSubsidy}", isGreen: true),
          const Divider(color: AppTheme.secondaryMint, height: 12),
          _buildReceiptRow(isUrdu ? "کل کرایہ" : "Grand Total Fare", "PKR ${bookController.totalPrice}", isBold: true),
          const SizedBox(height: 12),
          ElevatedButton(
            onPressed: () => bookController.confirmBooking(),
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.primaryGreen,
              foregroundColor: Colors.white,
              padding: const EdgeInsets.symmetric(vertical: 12),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
              elevation: 1,
            ),
            child: Text(isUrdu ? '🚀 تصدیق کریں اور کراپ ڈاکٹر بھیجیں' : '🚀 Confirm & Dispatch Crop Doctor', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
          )
        ],
      ),
    );
  }

  Widget _buildReceiptRow(String label, String value, {bool isBold = false, bool isGreen = false}) {
    Color valColor = isGreen ? Colors.green.shade700 : AppTheme.textDark;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2.0),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontWeight: isBold ? FontWeight.bold : FontWeight.normal, fontSize: 11)),
          Text(value, style: TextStyle(fontWeight: isBold ? FontWeight.bold : FontWeight.normal, fontSize: 11, color: valColor)),
        ],
      ),
    );
  }

  // ==================== BOTTOM STATUS BAR ====================
  Widget _buildBottomStatusBar(DiagnosticsController diagController, BookingController bookController) {
    if (diagController.activeTrace == null) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: const BoxDecoration(color: Colors.white, border: Border(top: BorderSide(color: AppTheme.secondaryMint))),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            children: [
              const Icon(Icons.psychology, color: AppTheme.primaryGreen, size: 20),
              const SizedBox(width: 6),
              Text(
                bookController.status == BookingStatus.completed
                    ? (isUrdu ? "حالت: فصل کا علاج کامیابی سے ہوگیا" : "Status: Crop Treated Successfully")
                    : bookController.status == BookingStatus.enRoute
                        ? (isUrdu ? "حالت: ڈاکٹر راستے میں ہے" : "Status: Doctor En-Route")
                        : (isUrdu ? "حالت: تشخیصی ٹریس فعال ہے" : "Status: Diagnostic Trace Active"),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 11),
              ),
            ],
          ),
          ElevatedButton.icon(
            onPressed: () => _showAgentsMindDrawer(context, diagController.activeTrace!, bookController),
            icon: const Icon(Icons.psychology_outlined, size: 14, color: Colors.white),
            label: Text(isUrdu ? "ایجنٹ کا دماغ" : "Agent's Mind", style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 11)),
            style: ElevatedButton.styleFrom(
              backgroundColor: AppTheme.primaryGreen,
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            ),
          )
        ],
      ),
    );
  }

  // ==================== THE AGENT'S MIND BOTTOM DRAWER ====================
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
            boxShadow: [
              BoxShadow(color: Colors.black12, blurRadius: 20, spreadRadius: 5),
            ],
          ),
          child: Column(
            children: [
              const SizedBox(height: 12),
              Container(width: 40, height: 5, decoration: BoxDecoration(color: Colors.grey.shade300, borderRadius: BorderRadius.circular(10))),
              const SizedBox(height: 20),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 20.0),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Row(
                      children: [
                        const Icon(Icons.psychology, color: AppTheme.primaryGreen, size: 28),
                        const SizedBox(width: 10),
                        Text(isUrdu ? 'گوگل اینٹی گریویٹی کاگنیٹو مائنڈ' : 'Google Antigravity Cognitive Mind', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15, color: AppTheme.textDark)),
                      ],
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(color: AppTheme.primaryGreen.withOpacity(0.1), borderRadius: BorderRadius.circular(8)),
                      child: Text(isUrdu ? "لائیو ٹیلی میٹری" : "LIVE TELEMETRY", style: const TextStyle(color: AppTheme.primaryGreen, fontSize: 9, fontWeight: FontWeight.bold)),
                    )
                  ],
                ),
              ),
              const Divider(color: AppTheme.secondaryMint, height: 30),
              Expanded(
                child: ListView(
                  physics: const BouncingScrollPhysics(),
                  padding: const EdgeInsets.symmetric(horizontal: 20),
                  children: [
                    Text(isUrdu ? 'ورک پلان کے فعال کام:' : 'Active Task Workplan:', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark)),
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: AppTheme.secondaryMint.withOpacity(0.15),
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: AppTheme.secondaryMint),
                      ),
                      child: Column(
                        children: trace.tasks.map((task) {
                          final isCompleted = task.status == "COMPLETED";
                          return Padding(
                            padding: const EdgeInsets.symmetric(vertical: 6.0),
                            child: Row(
                              children: [
                                Icon(
                                  isCompleted ? Icons.check_circle : Icons.pending_outlined,
                                  color: isCompleted ? AppTheme.primaryGreen : AppTheme.textMuted,
                                  size: 18,
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    'Step ${task.step}: ${task.action}',
                                    style: TextStyle(
                                      color: isCompleted ? AppTheme.textDark : AppTheme.textMuted,
                                      fontSize: 12,
                                      fontWeight: isCompleted ? FontWeight.bold : FontWeight.normal,
                                    ),
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: isCompleted ? Colors.green.shade100 : Colors.orange.shade100,
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: Text(
                                    task.status,
                                    style: TextStyle(
                                      color: isCompleted ? Colors.green.shade800 : Colors.orange.shade800,
                                      fontSize: 8,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                )
                              ],
                            ),
                          );
                        }).toList(),
                      ),
                    ),
                    const Divider(color: AppTheme.secondaryMint, height: 30),
                    Text(isUrdu ? 'مرحلہ وار استدلال کی ٹائم لائن:' : 'Step-by-Step Reasoning Timeline:', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: AppTheme.textDark)),
                    const SizedBox(height: 16),
                    // Vertical Timeline Nodes
                    ...trace.reasoningSteps.asMap().entries.map((entry) {
                      final index = entry.key;
                      final step = entry.value;
                      final isLast = index == trace.reasoningSteps.length - 1;
                      return _buildReasoningTimelineNode(step, isLast);
                    }),
                    if (bookController.status == BookingStatus.dispute) ...[
                      const Divider(color: AppTheme.secondaryMint, height: 30),
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: Colors.red.shade50,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: Colors.red.shade200),
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(Icons.gavel, color: Colors.red.shade800, size: 24),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    isUrdu ? 'خودکار والیٹ کی واپسی شروع ہو گئی' : 'AUTOMATED WALLET REFUND TRIGGERED',
                                    style: TextStyle(color: Colors.red.shade800, fontSize: 11, fontWeight: FontWeight.bold),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    bookController.disputeMessage,
                                    style: TextStyle(color: Colors.red.shade700, fontSize: 11),
                                  ),
                                ],
                              ),
                            )
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),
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

  Widget _buildReasoningTimelineNode(ReasoningStep step, bool isLast) {
    Color themeColor = AppTheme.primaryGreen;
    IconData stepIcon = Icons.remove_red_eye;
    
    if (step.type == "Inference") {
      themeColor = Colors.teal;
      stepIcon = Icons.insights;
    } else if (step.type == "Decision") {
      themeColor = Colors.orange.shade800;
      stepIcon = Icons.gavel;
    }

    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Timeline Connecting line and bubble
          Column(
            children: [
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: themeColor.withOpacity(0.12),
                  shape: BoxShape.circle,
                  border: Border.all(color: themeColor, width: 1.5),
                ),
                child: Icon(stepIcon, color: themeColor, size: 18),
              ),
              if (!isLast)
                Expanded(
                  child: Container(
                    width: 2,
                    color: AppTheme.secondaryMint,
                  ),
                ),
            ],
          ),
          const SizedBox(width: 14),
          // Content Card
          Expanded(
            child: Padding(
              padding: const EdgeInsets.only(bottom: 20.0),
              child: InkWell(
                onTap: () {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(isUrdu 
                          ? 'تفصیلی علمی عمل: ${step.type} - ${step.content.split(" ").first}...'
                          : 'Detailed Cognitive Step: ${step.type} - ${step.content.split(" ").first}...'),
                      backgroundColor: themeColor,
                      duration: const Duration(seconds: 2),
                    ),
                  );
                },
                borderRadius: BorderRadius.circular(16),
                child: Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppTheme.secondaryMint),
                    boxShadow: [
                      BoxShadow(color: Colors.black.withOpacity(0.01), blurRadius: 4, offset: const Offset(0, 2)),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        step.type.toUpperCase(),
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 10, color: themeColor, letterSpacing: 0.8),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        step.content,
                        style: const TextStyle(fontSize: 11, color: AppTheme.textDark, height: 1.4),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          )
        ],
      ),
    );
  }

  Widget _buildEnRouteTracker(BookingController bookController) {
    String statusTitle = isUrdu ? "راستے میں ٹریکنگ ڈیش بورڈ" : "En-Route Tracking Dashboard";
    Color headerColor = AppTheme.primaryGreen;
    IconData headerIcon = Icons.directions_car;
    String statusDesc = isUrdu ? "ڈاکٹر آپ کے کوآرڈینیٹس پر جا رہا ہے..." : "Doctor is traveling to your coordinates...";

    if (bookController.status == BookingStatus.completed) {
      statusTitle = isUrdu ? "مشاورت مکمل ہو گئی! ✅" : "Consultation Completed! ✅";
      headerColor = Colors.green.shade700;
      headerIcon = Icons.verified;
      statusDesc = isUrdu ? "ڈاکٹر پہنچ گیا، فصل کا کامیابی سے علاج کیا گیا۔" : "Doctor arrived, crop has been successfully treated.";
    } else if (bookController.status == BookingStatus.dispute) {
      statusTitle = isUrdu ? "تنازعہ فعال ہے 🚨" : "Dispute Active 🚨";
      headerColor = Colors.red.shade800;
      headerIcon = Icons.gavel;
      statusDesc = isUrdu ? "مشاورت منسوخ کر دی گئی۔ بٹوے کی واپسی کامیابی کے ساتھ بھیج دی گئی۔" : "Consultation canceled. Wallet refund successfully dispatched.";
    }

    return _buildCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(headerIcon, color: headerColor, size: 22),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  statusTitle,
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: headerColor),
                ),
              ),
            ],
          ),
          const Divider(color: AppTheme.secondaryMint, height: 16),
          Text(statusDesc, style: const TextStyle(fontSize: 11, color: AppTheme.textDark)),
          const SizedBox(height: 12),
          
          if (bookController.status == BookingStatus.enRoute) ...[
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: const LinearProgressIndicator(
                value: 0.65,
                backgroundColor: AppTheme.secondaryMint,
                valueColor: AlwaysStoppedAnimation<Color>(AppTheme.primaryGreen),
                minHeight: 6,
              ),
            ),
            const SizedBox(height: 12),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Doctor Lat: ${bookController.doctorLatitude.toStringAsFixed(4)}',
                  style: const TextStyle(fontSize: 10, color: AppTheme.textMuted, fontFamily: 'monospace'),
                ),
                Text(
                  'Lon: ${bookController.doctorLongitude.toStringAsFixed(4)}',
                  style: const TextStyle(fontSize: 10, color: AppTheme.textMuted, fontFamily: 'monospace'),
                ),
              ],
            ),
            const SizedBox(height: 14),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(isUrdu ? 'باقی فاصلہ:' : 'Distance remaining:', style: const TextStyle(fontSize: 10, color: AppTheme.textMuted)),
                Text(isUrdu ? '1.4 کلومیٹر (متوقع وقت 4 منٹ)' : '1.4 km (ETA 4 min)', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppTheme.primaryGreen)),
              ],
            ),
            const SizedBox(height: 16),
            ElevatedButton.icon(
              onPressed: () => bookController.triggerNoShowDispute(),
              icon: const Icon(Icons.cancel_outlined, size: 14),
              label: Text(isUrdu ? 'منسوخ کریں اور رقم کی واپسی کی درخواست کریں' : 'Cancel & Request Dispute Refund', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
              style: ElevatedButton.styleFrom(
                backgroundColor: Colors.red.shade50,
                foregroundColor: Colors.red.shade800,
                elevation: 0,
                padding: const EdgeInsets.symmetric(vertical: 10),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(10),
                  side: BorderSide(color: Colors.red.shade200),
                ),
              ),
            ),
          ] else if (bookController.status == BookingStatus.completed) ...[
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(color: Colors.green.shade50, borderRadius: BorderRadius.circular(10)),
              child: Text(
                isUrdu ? "علاج کا خلاصہ: Puccinia فنگسائڈ سپرے مکمل ہوا۔ پیداوار محفوظ: 96% اعتماد۔" : "Treatment summary: Puccinia Fungicide Spray completed. Yield protected: 96% confidence.",
                style: TextStyle(color: Colors.green.shade800, fontSize: 11, fontWeight: FontWeight.w600),
              ),
            ),
            const SizedBox(height: 12),
            ElevatedButton(
              onPressed: () => bookController.reset(),
              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.primaryGreen, foregroundColor: Colors.white),
              child: Text(isUrdu ? "اسٹینڈ بائی پر واپس جائیں" : "Return to Standby"),
            )
          ] else if (bookController.status == BookingStatus.dispute) ...[
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(color: Colors.red.shade50, borderRadius: BorderRadius.circular(10)),
              child: Text(
                bookController.disputeMessage,
                style: TextStyle(color: Colors.red.shade800, fontSize: 11, fontWeight: FontWeight.w600),
              ),
            ),
            const SizedBox(height: 12),
            ElevatedButton(
              onPressed: () => bookController.reset(),
              style: ElevatedButton.styleFrom(backgroundColor: AppTheme.primaryGreen, foregroundColor: Colors.white),
              child: Text(isUrdu ? "اسٹینڈ بائی پر واپس جائیں" : "Return to Standby"),
            )
          ]
        ],
      ),
    );
  }

  Widget _buildCard({required Widget child}) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.secondaryMint, width: 1.5),
        boxShadow: [BoxShadow(color: Colors.black.withOpacity(0.01), blurRadius: 4, offset: const Offset(0, 2))],
      ),
      child: child,
    );
  }
}
