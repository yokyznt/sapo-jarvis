package io.github.yokyznt.sapo.ui

import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader

class PintorSapo {
    val silueta: Path = Path().apply {
        moveTo(20f, 152f)
        lineTo(20f, 144f)
        arcTo(RectF(20f, 70f, 168f, 218f), 180f, 39.002f)
        arcTo(RectF(34f, 40f, 120f, 126f), 160.395f, 182.008f)
        lineTo(138.012f, 70f)
        arcTo(RectF(136f, 40f, 222f, 126f), 197.597f, 182.008f)
        arcTo(RectF(88f, 70f, 236f, 218f), 320.998f, 39.002f)
        lineTo(236f, 152f)
        arcTo(RectF(88f, 78f, 236f, 226f), 0f, 90f)
        lineTo(94f, 226f)
        arcTo(RectF(20f, 78f, 168f, 226f), 90f, 90f)
        close()
    }

    private val sombra = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        shader = RadialGradient(128f, 227f, 94f, intArrayOf(0x32000000, 0x28000000, 0), floatArrayOf(0f, 0.8f, 1f), Shader.TileMode.CLAMP)
    }
    private val cuerpo = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        shader = LinearGradient(210.3f, 30f, 45.7f, 226f, 0xFFB9F58C.toInt(), 0xFF5FC03F.toInt(), Shader.TileMode.CLAMP)
    }
    private val borde = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeJoin = Paint.Join.ROUND
    }
    private val capasBorde = List(15) { (64 - 4 * it).toFloat() to 5 }
    private val brillo = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        shader = RadialGradient(178f, 99f, 44f, intArrayOf(0x5FFFFFFF, 0x4BFFFFFF, 0x00FFFFFF), floatArrayOf(0f, 0.45f, 1f), Shader.TileMode.CLAMP)
    }
    private val tinta = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFF1A1412.toInt() }
    private val blanco = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xFFFFFFFF.toInt() }
    private val cerrado = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = 0xFF1A1412.toInt()
        style = Paint.Style.STROKE
        strokeWidth = 8f
        strokeCap = Paint.Cap.ROUND
    }
    private val halo = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0x50F7A3A0 }
    private val cachete = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = 0xD2F7A3A0.toInt() }
    private val r = RectF()

    fun pintar(c: Canvas, parpado: Float = 1f, dormido: Boolean = false) {
        c.save()
        c.scale(1f, 0.16f, 128f, 227f)
        c.drawCircle(128f, 227f, 94f, sombra)
        c.restore()

        c.drawPath(silueta, cuerpo)
        c.save()
        c.clipPath(silueta)
        capasBorde.forEach { (ancho, alfa) ->
            borde.strokeWidth = ancho
            borde.color = (alfa shl 24) or 0x2F8A1C
            c.drawPath(silueta, borde)
        }
        c.scale(1f, 0.85f, 178f, 99f)
        c.drawCircle(178f, 99f, 44f, brillo)
        c.restore()

        listOf(80f, 176f).forEach { cx ->
            if (dormido || parpado < 0.3f) {
                r.set(cx - 22f, 80f - 22f, cx + 22f, 80f + 22f)
                c.drawArc(r, 32f, 116f, false, cerrado)
            } else {
                c.save()
                c.scale(1f, parpado.coerceIn(0.25f, 1.05f), cx, 91f)
                r.set(cx - 19.5f, 62.5f, cx + 19.5f, 119.5f)
                c.drawRoundRect(r, 19.5f, 19.5f, tinta)
                c.drawCircle(cx + 5.5f, 78f, 7.5f, blanco)
                c.drawCircle(cx - 2.5f, 88.5f, 3f, blanco)
                c.restore()
            }
        }

        listOf(60f, 196f).forEach { cx ->
            r.set(cx - 22f, 128f, cx + 22f, 154f)
            c.drawOval(r, halo)
            r.set(cx - 20f, 130f, cx + 20f, 152f)
            c.drawOval(r, cachete)
        }
    }
}
