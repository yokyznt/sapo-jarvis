package io.github.yokyznt.sapo.flotante

import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.content.res.ColorStateList
import android.os.Handler
import android.os.Looper
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.res.ResourcesCompat
import io.github.yokyznt.sapo.R
import io.github.yokyznt.sapo.core.Opcion
import io.github.yokyznt.sapo.core.Pregunta
import kotlin.math.max
import kotlin.math.min

data class Ancla(val x: Int, val y: Int, val tam: Int, val area: Rect)

class Burbuja(private val ctx: Context, private val wm: WindowManager) {
    private val mano = Handler(Looper.getMainLooper())
    private val letra = runCatching { ResourcesCompat.getFont(ctx, R.font.figtree) }.getOrNull()

    private fun dp(v: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, ctx.resources.displayMetrics).toInt()

    private fun TextView.vestir(tinta: Int, sp: Float, peso: Int) {
        setTextColor(tinta)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, sp)
        typeface = letra
        fontVariationSettings = "'wght' $peso"
        ellipsize = TextUtils.TruncateAt.END
    }

    private fun fondo(color: Int, radio: Float, orilla: Int? = null) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radio).toFloat()
        if (orilla != null) setStroke(dp(1f), orilla)
    }

    private val oido = TextView(ctx).apply {
        vestir(APAGADA, 13f, 400)
        maxLines = 2
        setPadding(0, 0, 0, dp(4f))
    }
    private val texto = TextView(ctx).apply {
        vestir(TINTA, 15f, 500)
        maxLines = 14
    }
    private val borrador = TextView(ctx).apply {
        vestir(TINTA, 15f, 400)
        maxLines = 10
        background = fondo(CONTROL, 12f)
        setPadding(dp(12f), dp(10f), dp(12f), dp(10f))
    }
    private val detalle = TextView(ctx).apply {
        vestir(APAGADA, 12f, 400)
        maxLines = 2
        setPadding(0, dp(6f), 0, 0)
    }
    private val botones = LinearLayout(ctx)
    private val raiz = LinearLayout(ctx).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(16f), dp(12f), dp(16f), dp(12f))
        background = fondo(TARJETA, 18f, ORILLA)
        elevation = dp(8f).toFloat()
        val lleno = { arriba: Float ->
            LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(arriba) }
        }
        addView(oido)
        addView(texto)
        addView(borrador, lleno(10f))
        addView(detalle)
        addView(botones, lleno(10f))
        setOnClickListener { if (botones.childCount == 0) esconder() }
    }

    private val params = WindowManager.LayoutParams(
        WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        title = "Sapito burbuja"
    }

    private var etiquetas: List<String> = emptyList()
    private var acciones: List<() -> Unit> = emptyList()
    private var puesta = false
    private var ancla: Ancla? = null
    private val ocultar = Runnable { esconder() }

    val visible get() = puesta
    val pregunta get() = puesta && botones.childCount > 0

    fun mostrar(oyo: String, dice: String, dura: Long?) = poner(oyo, dice, "", "", emptyList(), dura)

    fun preguntar(p: Pregunta, elegir: (Opcion) -> Unit) =
        poner("", p.texto, p.borrador, p.detalle, p.opciones.map { o -> o.nombre to { elegir(o) } }, null)

    fun menu(opciones: List<Pair<String, () -> Unit>>) = poner(
        "", "¿Qué hago?", "", "",
        opciones.map { (nombre, accion) ->
            nombre to {
                esconder()
                accion()
            }
        },
        8_000
    )

    private fun poner(oyo: String, dice: String, escrito: String, abajo: String, opciones: List<Pair<String, () -> Unit>>, dura: Long?) {
        mano.removeCallbacks(ocultar)
        oido.pon(if (oyo.isEmpty()) "" else "«$oyo»")
        texto.pon(dice)
        borrador.pon(escrito)
        detalle.pon(abajo)
        acciones = opciones.map { it.second }
        val nuevas = opciones.map { it.first }
        if (nuevas != etiquetas) {
            etiquetas = nuevas
            botones.removeAllViews()
            nuevas.forEachIndexed { i, nombre -> botones.addView(boton(nombre, i), medida(i)) }
        }
        botones.visibility = if (nuevas.isEmpty()) View.GONE else View.VISIBLE
        colocar()
        if (!puesta) puesta = runCatching { wm.addView(raiz, params) }.isSuccess
        else runCatching { wm.updateViewLayout(raiz, params) }
        if (dura != null) mano.postDelayed(ocultar, dura)
    }

    private fun TextView.pon(t: String) {
        text = t
        visibility = if (t.isEmpty()) View.GONE else View.VISIBLE
    }

    private fun medida(i: Int) =
        LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(48f)).apply {
            weight = 1f
            if (i > 0) marginStart = dp(8f)
        }

    private fun boton(nombre: String, i: Int) = Button(ctx, null, 0).apply {
        val principal = i == 0
        text = nombre
        vestir(if (principal) SOBRE_VERDE else TINTA, 15f, 600)
        isAllCaps = false
        maxLines = 1
        minWidth = 0
        gravity = Gravity.CENTER
        setPadding(dp(12f), 0, dp(12f), 0)
        background = RippleDrawable(ColorStateList.valueOf(0x33FFFFFF), fondo(if (principal) VERDE else CONTROL, 14f), null)
        isClickable = true
        isFocusable = true
        setOnClickListener { acciones.getOrNull(i)?.invoke() }
    }

    fun seguir(a: Ancla) {
        ancla = a
        if (!puesta) return
        colocar()
        runCatching { wm.updateViewLayout(raiz, params) }
    }

    private fun colocar() {
        val a = ancla ?: return
        val hueco = dp(8f)
        val izquierda = a.x + a.tam / 2 < a.area.centerX()
        val disponible = if (izquierda) a.area.right - (a.x + a.tam) - hueco * 2 else a.x - a.area.left - hueco * 2
        val ancho = min(dp(300f), max(dp(180f), disponible))
        raiz.measure(
            View.MeasureSpec.makeMeasureSpec(ancho, if (botones.childCount > 0) View.MeasureSpec.EXACTLY else View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED)
        )
        val bw = raiz.measuredWidth
        val bh = raiz.measuredHeight
        params.width = bw
        params.x = (if (izquierda) a.x + a.tam + hueco else a.x - bw - hueco).coerceIn(a.area.left, max(a.area.left, a.area.right - bw))
        params.y = (a.y + a.tam / 2 - bh / 2).coerceIn(a.area.top, max(a.area.top, a.area.bottom - bh))
    }

    fun esconder() {
        mano.removeCallbacks(ocultar)
        if (!puesta) return
        runCatching { wm.removeView(raiz) }
        puesta = false
    }

    companion object {
        private const val TINTA = 0xFFEDEDEF.toInt()
        private const val APAGADA = 0xFFA1A1AA.toInt()
        private const val TARJETA = 0xFF18181B.toInt()
        private const val CONTROL = 0xFF2A2A2F.toInt()
        private const val ORILLA = 0xFF34343A.toInt()
        private const val VERDE = 0xFF58B368.toInt()
        private const val SOBRE_VERDE = 0xFF07210E.toInt()
    }
}
