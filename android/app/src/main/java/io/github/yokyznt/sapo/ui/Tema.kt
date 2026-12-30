package io.github.yokyznt.sapo.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.github.yokyznt.sapo.R

private val colores = darkColorScheme(
    primary = Color(0xFF58B368),
    onPrimary = Color(0xFF07210E),
    primaryContainer = Color(0xFF1D3A25),
    onPrimaryContainer = Color(0xFFD5F0DA),
    secondary = Color(0xFFA1A1AA),
    onSecondary = Color(0xFF0E0E10),
    secondaryContainer = Color(0xFF1D3A25),
    onSecondaryContainer = Color(0xFFD5F0DA),
    tertiary = Color(0xFFE5B567),
    onTertiary = Color(0xFF2A1C02),
    tertiaryContainer = Color(0xFF3A2C12),
    onTertiaryContainer = Color(0xFFF6E3BF),
    error = Color(0xFFFF8A80),
    onError = Color(0xFF3B0907),
    background = Color(0xFF0E0E10),
    onBackground = Color(0xFFEDEDEF),
    surface = Color(0xFF0E0E10),
    onSurface = Color(0xFFEDEDEF),
    surfaceVariant = Color(0xFF2A2A2F),
    onSurfaceVariant = Color(0xFFA1A1AA),
    surfaceContainerLowest = Color(0xFF0E0E10),
    surfaceContainerLow = Color(0xFF141416),
    surfaceContainer = Color(0xFF18181B),
    surfaceContainerHigh = Color(0xFF222226),
    surfaceContainerHighest = Color(0xFF2A2A2F),
    outline = Color(0xFF75757E),
    outlineVariant = Color(0xFF2A2A2F)
)

private val formas = Shapes(
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(14.dp),
    large = RoundedCornerShape(18.dp),
    extraLarge = RoundedCornerShape(24.dp)
)

@OptIn(ExperimentalTextApi::class)
private fun corte(peso: FontWeight) =
    Font(R.font.figtree, peso, variationSettings = FontVariation.Settings(FontVariation.weight(peso.weight)))

private val figtree = FontFamily(
    corte(FontWeight.Normal), corte(FontWeight.Medium), corte(FontWeight.SemiBold), corte(FontWeight.Bold)
)

private val base = Typography()

private fun TextStyle.de(sp: Int, linea: Int, peso: FontWeight) =
    copy(fontFamily = figtree, fontSize = sp.sp, lineHeight = linea.sp, fontWeight = peso, letterSpacing = 0.sp)

private val letras = Typography(
    headlineLarge = base.headlineLarge.de(30, 36, FontWeight.Bold),
    headlineMedium = base.headlineMedium.de(26, 32, FontWeight.Bold),
    headlineSmall = base.headlineSmall.de(22, 28, FontWeight.SemiBold),
    titleLarge = base.titleLarge.de(20, 26, FontWeight.SemiBold),
    titleMedium = base.titleMedium.de(17, 24, FontWeight.SemiBold),
    titleSmall = base.titleSmall.de(16, 22, FontWeight.Medium),
    bodyLarge = base.bodyLarge.de(16, 24, FontWeight.Normal),
    bodyMedium = base.bodyMedium.de(15, 22, FontWeight.Normal),
    bodySmall = base.bodySmall.de(14, 20, FontWeight.Normal),
    labelLarge = base.labelLarge.de(15, 20, FontWeight.SemiBold),
    labelMedium = base.labelMedium.de(13, 18, FontWeight.Medium),
    labelSmall = base.labelSmall.de(12, 16, FontWeight.Medium)
)

@Composable
fun SapoTema(contenido: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colores, shapes = formas, typography = letras, content = contenido)
}
