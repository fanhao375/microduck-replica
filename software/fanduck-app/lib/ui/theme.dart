import 'package:material_ui/material_ui.dart';

/// 配色照 duckbuddy-ui-preview 原型（08yunduck/duckbuddy-ui-preview/index.html 的 :root）：
/// 纸白底 #F6F2EB、深棕字 #2A211B、暖灰字 #73675D、桃色 #FBE2CF、橙 #DD570B、琥珀 #F2AD32、线 #EAE3D9。
class Q {
  static const bg = Color(0xFFF6F2EB);
  static const card = Color(0xFFFFFFFF);
  static const ink = Color(0xFF2A211B);
  static const accent = Color(0xFF2A211B);
  static const accent2 = Color(0xFFF2AD32);
  static const ink2 = Color(0xFF73675D);
  static const inkm = Color(0xFF534638);
  static const ink3 = Color(0xFFA89C90);
  static const line = Color(0xFFEAE3D9);
  static const field = Color(0xFFECE4D8);
  static const field2 = Color(0xFFE4DACF);
  static const border = Color(0xFFD7CBBC);
  static const accentInk = Color(0xFFB4480A);
  static const accentSoft = Color(0xFFFBE2CF);
  static const accentSofter = Color(0xFFFFF5E9);
  static const warnSoft = Color(0xFFFDF0DC);
  static const warnInk = Color(0xFF86522E);
  static const ok = Color(0xFF4F8A4B);
  static const okSoft = Color(0xFFE1EBD8);
  static const okInk = Color(0xFF486043);
  static const danger = Color(0xFFC8324B);
  static const dangerInk = Color(0xFFA8283F);
  static const solid = Color(0xFF2A211B);
  static const video = Color(0xFF443E37);
  static const video2 = Color(0xFF6B625A);
  static const navOnBg = Color(0xFFF6F2EB);
  static const orange = Color(0xFFDD570B);

  // 摇杆（照原型 .stick / .left .knob / .right .knob）
  static const stickPad = Color(0xFFECE4D8);
  static const stickCross = Color(0xFFD7CBBC);
  static const stickLeft = Color(0xFFDD570B);
  static const stickRight = Color(0xFFF2AD32);
  // 底栏（照原型 .nav：深棕底、选中是纸白、没选中的字 #E8DED5）
  static const navBg = Color(0xFF2A211B);
  static const navOff = Color(0xFFE8DED5);

  static const pageGradient = LinearGradient(
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
    colors: [Color(0xFFF6F2EB), Color(0xFFF6F2EB)],
    stops: [0, 0.4],
  );

  static ThemeData theme() {
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: accent,
        primary: accent,
        surface: bg,
      ),
      scaffoldBackgroundColor: bg,
      fontFamily: 'Rubik',
      fontFamilyFallback: const [
        'HarmonyOS Sans SC',
        'PingFang SC',
        'Noto Sans SC',
        'Noto Sans CJK SC',
        'sans-serif',
      ],
      splashFactory: InkSparkle.splashFactory,
    );
    return base.copyWith(
      textTheme: base.textTheme.apply(bodyColor: ink, displayColor: ink),
      dialogTheme: DialogThemeData(
        backgroundColor: card,
        titleTextStyle: base.textTheme.titleLarge!.copyWith(fontSize: 19, fontWeight: FontWeight.w700, color: ink, height: 1.3),
      ),
      snackBarTheme: const SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: card,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 14,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: line),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: line),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: accent, width: 1.5),
        ),
        hintStyle: const TextStyle(color: ink3),
      ),
    );
  }
}

const tTitle = TextStyle(
  fontSize: 30,
  fontWeight: FontWeight.w700,
  color: Q.ink,
  height: 1.2,
);
const tH2 = TextStyle(
  fontSize: 24,
  fontWeight: FontWeight.w700,
  color: Q.ink,
  height: 1.25,
);
const tSection = TextStyle(
  fontSize: 15,
  fontWeight: FontWeight.w600,
  color: Q.ink,
);
const tBody = TextStyle(fontSize: 14, color: Q.ink2, height: 1.5);
const tItem = TextStyle(
  fontSize: 16,
  fontWeight: FontWeight.w600,
  color: Q.ink,
);
const tSmall = TextStyle(fontSize: 12.5, color: Q.ink2, height: 1.4);
