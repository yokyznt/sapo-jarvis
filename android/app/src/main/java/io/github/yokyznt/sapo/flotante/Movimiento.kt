package io.github.yokyznt.sapo.flotante

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Rect
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.TypedValue
import android.view.Choreographer
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.VelocityTracker
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowInsets
import android.view.WindowManager
import android.view.animation.DecelerateInterpolator
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.roundToInt

class Movimiento(
    private val ctx: Context,
    private val wm: WindowManager,
    private val vista: View,
    private var tam: Int,
    private val alMover: (Ancla) -> Unit,
    private val alAgarrar: () -> Unit,
    private val alArrastrar: () -> Unit,
    private val alMantener: () -> Unit
) {
    private val mano = Handler(Looper.getMainLooper())
    private val coreo = Choreographer.getInstance()
    private val holgura = ViewConfiguration.get(ctx).scaledTouchSlop
    private val maxVuelo = ViewConfiguration.get(ctx).scaledMaximumFlingVelocity.toFloat()
    private var derecha = true
    private var vuelo: Vuelo? = null
    private var pegado: ValueAnimator? = null
    private var rastreo: VelocityTracker? = null
    private var bajaX = 0f
    private var bajaY = 0f
    private var inicioX = 0
    private var inicioY = 0
    private var arrastrando = false
    private var largo = false

    var puesto = false
        private set

    private val params = WindowManager.LayoutParams(
        tam,
        tam,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        title = "Sapito"
        val a = area()
        x = a.right - tam
        y = a.top + (a.height() * 0.35f).roundToInt()
    }

    private val toqueLargo = Runnable {
        largo = true
        vista.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
        alMantener()
    }

    init {
        vista.setOnTouchListener { _, e -> tocando(e) }
    }

    fun poner(): Boolean {
        if (puesto) return true
        acomodar()
        puesto = runCatching { wm.addView(vista, params) }.isSuccess
        return puesto
    }

    fun quitar() {
        mano.removeCallbacksAndMessages(null)
        vuelo = null
        pegado?.cancel()
        rastreo?.recycle()
        rastreo = null
        if (puesto) runCatching { wm.removeView(vista) }
        puesto = false
    }

    fun tamano(nuevo: Int) {
        val centroX = params.x + tam / 2
        val centroY = params.y + tam / 2
        tam = nuevo
        params.width = tam
        params.height = tam
        params.x = centroX - tam / 2
        params.y = centroY - tam / 2
        acomodar()
    }

    fun acomodar() {
        val a = area()
        mover(if (derecha) a.right - tam else a.left, params.y, a)
    }

    private fun area(): Rect {
        if (Build.VERSION.SDK_INT >= 30) {
            val m = wm.currentWindowMetrics
            val i = m.windowInsets.getInsetsIgnoringVisibility(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
            return Rect(i.left, i.top, m.bounds.width() - i.right, m.bounds.height() - i.bottom)
        }
        val dm = ctx.resources.displayMetrics
        return Rect(0, TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, 24f, dm).roundToInt(), dm.widthPixels, dm.heightPixels)
    }

    private fun mover(x: Int, y: Int, a: Rect) {
        params.x = x.coerceIn(a.left, max(a.left, a.right - tam))
        params.y = y.coerceIn(a.top, max(a.top, a.bottom - tam))
        if (puesto) runCatching { wm.updateViewLayout(vista, params) }
        alMover(Ancla(params.x, params.y, tam, a))
    }

    private fun soltar() {
        mano.removeCallbacks(toqueLargo)
        vista.animate().scaleX(1f).scaleY(1f).setDuration(140).start()
    }

    private fun tocando(e: MotionEvent): Boolean {
        val copia = MotionEvent.obtain(e).apply { setLocation(e.rawX, e.rawY) }
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                alAgarrar()
                vuelo = null
                pegado?.cancel()
                rastreo?.recycle()
                rastreo = VelocityTracker.obtain().also { it.addMovement(copia) }
                bajaX = e.rawX
                bajaY = e.rawY
                inicioX = params.x
                inicioY = params.y
                arrastrando = false
                largo = false
                mano.postDelayed(toqueLargo, ViewConfiguration.getLongPressTimeout().toLong())
                vista.animate().scaleX(0.92f).scaleY(0.92f).setDuration(90).start()
            }
            MotionEvent.ACTION_MOVE -> {
                rastreo?.addMovement(copia)
                val dx = e.rawX - bajaX
                val dy = e.rawY - bajaY
                if (!arrastrando && !largo && hypot(dx, dy) > holgura) {
                    arrastrando = true
                    mano.removeCallbacks(toqueLargo)
                    alArrastrar()
                }
                if (arrastrando) mover(inicioX + dx.roundToInt(), inicioY + dy.roundToInt(), area())
            }
            MotionEvent.ACTION_UP -> {
                rastreo?.addMovement(copia)
                soltar()
                if (arrastrando) {
                    val r = rastreo
                    r?.computeCurrentVelocity(1000, maxVuelo)
                    val vx = r?.xVelocity ?: 0f
                    val vy = r?.yVelocity ?: 0f
                    if (hypot(vx, vy) > 700f) aventar(vx, vy) else pegar()
                } else if (!largo) vista.performClick()
                rastreo?.recycle()
                rastreo = null
            }
            MotionEvent.ACTION_CANCEL -> {
                soltar()
                rastreo?.recycle()
                rastreo = null
                if (arrastrando) pegar()
            }
        }
        copia.recycle()
        return true
    }

    private fun aventar(vx: Float, vy: Float) {
        val v = Vuelo(vx.coerceIn(-6000f, 6000f), vy.coerceIn(-6000f, 6000f))
        vuelo = v
        coreo.postFrameCallback(v)
    }

    private inner class Vuelo(private var vx: Float, private var vy: Float) : Choreographer.FrameCallback {
        private var antes = 0L
        private var x = params.x.toFloat()
        private var y = params.y.toFloat()
        private val a = area()

        override fun doFrame(t: Long) {
            if (vuelo !== this || !puesto) return
            if (antes != 0L) paso(((t - antes) / 1_000_000_000f).coerceIn(0f, 0.034f))
            antes = t
            if (hypot(vx, vy) < 260f) {
                vuelo = null
                pegar()
            } else coreo.postFrameCallback(this)
        }

        private fun paso(dt: Float) {
            x += vx * dt
            y += vy * dt
            val maxX = (a.right - tam).toFloat()
            val maxY = (a.bottom - tam).toFloat()
            if (x < a.left || x > maxX) {
                x = x.coerceIn(a.left.toFloat(), max(a.left.toFloat(), maxX))
                vx = -vx * REBOTE
            }
            if (y < a.top || y > maxY) {
                y = y.coerceIn(a.top.toFloat(), max(a.top.toFloat(), maxY))
                vy = -vy * REBOTE
            }
            val f = exp(-FRICCION * dt)
            vx *= f
            vy *= f
            mover(x.roundToInt(), y.roundToInt(), a)
        }
    }

    private fun pegar() {
        val a = area()
        derecha = params.x + tam / 2 >= a.centerX()
        pegado?.cancel()
        pegado = ValueAnimator.ofInt(params.x, if (derecha) a.right - tam else a.left).apply {
            duration = 260
            interpolator = DecelerateInterpolator(1.6f)
            addUpdateListener { mover(it.animatedValue as Int, params.y, a) }
            start()
        }
    }

    companion object {
        private const val REBOTE = 0.55f
        private const val FRICCION = 2.4f
    }
}
