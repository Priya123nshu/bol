package com.bol.voice

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.util.Base64
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.zip.GZIPInputStream
import kotlin.math.abs

class BolOverlayService : Service() {

    companion object {
        @Volatile
        var isRunning: Boolean = false
        private const val CHANNEL_ID = "bol_overlay_channel"
        private const val NOTIF_ID = 1001
        const val PREFS_NAME = "bol_prefs"
        const val KEY_MODE = "lang_mode"
        const val KEY_HISTORY = "history_json"
        const val KEY_LAST_ERROR = "last_error"
    }

    private lateinit var wm: WindowManager
    private var overlayView: View? = null
    private lateinit var actionBtn: TextView
    private lateinit var statusTxt: TextView
    private lateinit var pillLayout: LinearLayout
    private var webView: WebView? = null

    private val mainHandler = Handler(Looper.getMainLooper())
    @Volatile private var engineReady = false
    @Volatile private var isRecording = false
    private var recordThread: Thread? = null
    private var audioBuffer = ByteArrayOutputStream()

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        isRunning = true
        wm = getSystemService(WINDOW_SERVICE) as WindowManager
        startForegroundNotif()
        createFloatingBubble()
        initHeadlessEngine()
    }

    private fun startForegroundNotif() {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        val ch = NotificationChannel(CHANNEL_ID, "BOL Floating Mic", NotificationManager.IMPORTANCE_LOW)
        nm.createNotificationChannel(ch)

        val openIntent = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val notif: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("BOL Floating Mic Active")
            .setContentText("Tap the floating BOL button over any app to dictate")
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentIntent(openIntent)
            .setOngoing(true)
            .build()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    @SuppressLint("ClickableViewAccessibility")
    private fun createFloatingBubble() {
        pillLayout = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(7), dp(10), dp(7))
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#FFFFFF"))
                cornerRadius = dp(999).toFloat()
                setStroke(dp(2), Color.parseColor("#2563EB"))
            }
            elevation = dp(10).toFloat()
        }

        actionBtn = TextView(this).apply {
            text = "🎙 BOL"
            setTextColor(Color.WHITE)
            textSize = 14f
            setPadding(dp(14), dp(7), dp(14), dp(7))
            background = GradientDrawable().apply {
                setColor(Color.parseColor("#2563EB"))
                cornerRadius = dp(999).toFloat()
            }
        }

        statusTxt = TextView(this).apply {
            text = "Loading…"
            setTextColor(Color.parseColor("#334155"))
            textSize = 12.5f
            setPadding(dp(9), 0, dp(9), 0)
        }

        val closeBtn = TextView(this).apply {
            text = "✕"
            setTextColor(Color.parseColor("#64748B"))
            textSize = 14f
            setPadding(dp(8), dp(4), dp(6), dp(4))
            setOnClickListener { stopSelf() }
        }

        pillLayout.addView(actionBtn)
        pillLayout.addView(statusTxt)
        pillLayout.addView(closeBtn)

        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(24)
            y = dp(180)
        }

        var initX = 0
        var initY = 0
        var touchX = 0f
        var touchY = 0f
        var moved = false

        val dragOrTap = View.OnTouchListener { v, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    initX = params.x
                    initY = params.y
                    touchX = ev.rawX
                    touchY = ev.rawY
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - touchX).toInt()
                    val dy = (ev.rawY - touchY).toInt()
                    if (abs(dx) > 10 || abs(dy) > 10) moved = true
                    if (moved) {
                        params.x = initX + dx
                        params.y = initY + dy
                        wm.updateViewLayout(pillLayout, params)
                    }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved && v === actionBtn) {
                        toggleRecord()
                    }
                    true
                }
                else -> false
            }
        }

        pillLayout.setOnTouchListener(dragOrTap)
        actionBtn.setOnTouchListener(dragOrTap)

        overlayView = pillLayout
        wm.addView(pillLayout, params)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun initHeadlessEngine() {
        getSharedPreferences(PREFS_NAME, MODE_PRIVATE).edit().remove(KEY_LAST_ERROR).apply()

        webView = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(1, 1)
            alpha = 0.01f
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = object : WebViewClient() {
                override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                    val path = request.url.path ?: return null
                    if (!path.startsWith("/assets/")) return null
                    val rel = path.removePrefix("/assets/")
                    return try {
                        val rawStream = assets.open(rel)
                        val mime = when {
                            rel.endsWith(".html") -> "text/html"
                            rel.endsWith(".wasm") -> "application/wasm"
                            else -> "application/octet-stream"
                        }
                        WebResourceResponse(
                            mime,
                            if (mime == "text/html") "utf-8" else null,
                            200,
                            "OK",
                            mapOf("Access-Control-Allow-Origin" to "*"),
                            rawStream
                        )
                    } catch (e: Exception) {
                        null
                    }
                }
            }
            addJavascriptInterface(EngineBridge(), "BolBridge")
        }
        // Attach 1x1 WebView to the overlay window so Android WebView never suspends JS/fetch
        pillLayout.addView(webView)
        webView?.loadUrl("https://appassets.androidplatform.net/assets/engine.html")
    }

    private fun buzz(ms: Long = 28) {
        try {
            val vib = getSystemService(VIBRATOR_SERVICE) as Vibrator
            vib.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE))
        } catch (_: Exception) {}
    }

    @SuppressLint("MissingPermission")
    private fun toggleRecord() {
        if (!engineReady) {
            statusTxt.text = "Loading…"
            return
        }
        if (!isRecording) {
            startRecording()
        } else {
            stopRecordingAndTranscribe()
        }
    }

    @SuppressLint("MissingPermission")
    private fun startRecording() {
        isRecording = true
        audioBuffer = ByteArrayOutputStream()
        buzz(25)
        actionBtn.text = "■ Stop"
        (actionBtn.background as GradientDrawable).setColor(Color.parseColor("#FF5238"))
        (pillLayout.background as GradientDrawable).setStroke(dp(2), Color.parseColor("#FF5238"))
        statusTxt.text = "Listening…"

        val minBuf = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val recorder = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            16000,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            maxOf(minBuf * 2, 6400)
        )

        recordThread = Thread {
            val buf = ByteArray(3200)
            try {
                recorder.startRecording()
                while (isRecording) {
                    val read = recorder.read(buf, 0, buf.size)
                    if (read > 0) {
                        synchronized(audioBuffer) { audioBuffer.write(buf, 0, read) }
                    }
                }
            } finally {
                try { recorder.stop() } catch (_: Exception) {}
                try { recorder.release() } catch (_: Exception) {}
            }
        }.apply { start() }
    }

    private fun stopRecordingAndTranscribe() {
        isRecording = false
        buzz(18)
        actionBtn.text = "…"
        (actionBtn.background as GradientDrawable).setColor(Color.parseColor("#D97706"))
        (pillLayout.background as GradientDrawable).setStroke(dp(2), Color.parseColor("#D97706"))
        statusTxt.text = "Thinking…"

        Thread {
            try { recordThread?.join(1200) } catch (_: Exception) {}
            val pcmBytes = synchronized(audioBuffer) { audioBuffer.toByteArray() }
            if (pcmBytes.size < 6400) {
                mainHandler.post { resetIdle("Too short") }
                return@Thread
            }
            val b64 = Base64.encodeToString(pcmBytes, Base64.NO_WRAP)
            val mode = getSharedPreferences(PREFS_NAME, MODE_PRIVATE).getString(KEY_MODE, "auto") ?: "auto"
            mainHandler.post {
                webView?.evaluateJavascript("window.transcribePcm('$b64', '$mode')", null)
            }
        }.start()
    }

    private fun resetIdle(msg: String = "Ready") {
        actionBtn.text = "🎙 BOL"
        (actionBtn.background as GradientDrawable).setColor(Color.parseColor("#2563EB"))
        (pillLayout.background as GradientDrawable).setStroke(dp(2), Color.parseColor("#2563EB"))
        statusTxt.text = msg
        if (msg != "Ready") {
            mainHandler.postDelayed({
                if (!isRecording && engineReady) statusTxt.text = "Ready"
            }, 1800)
        }
    }

    private fun saveHistory(text: String, lang: String, audioSec: Double, fillers: Int) {
        val prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
        val arr = try { JSONArray(prefs.getString(KEY_HISTORY, "[]")) } catch (_: Exception) { JSONArray() }
        val now = Date()
        val words = text.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.size
        val wpm = if (audioSec >= 0.4 && words > 0) minOf(320, Math.round(words / (audioSec / 60.0)).toInt()) else 0
        val cal = java.util.Calendar.getInstance()
        val item = JSONObject().apply {
            put("id", System.currentTimeMillis())
            put("date", SimpleDateFormat("yyyy-MM-dd", Locale.US).format(now))
            put("time", SimpleDateFormat("hh:mm a", Locale.getDefault()).format(now))
            put("hour", cal.get(java.util.Calendar.HOUR_OF_DAY))
            put("lang", lang)
            put("words", words)
            put("audio_sec", Math.round(audioSec * 100.0) / 100.0)
            put("wpm", wpm)
            put("fillers", fillers)
            put("text", text)
        }
        val next = JSONArray()
        next.put(item)
        for (i in 0 until minOf(arr.length(), 299)) next.put(arr.get(i))
        prefs.edit().putString(KEY_HISTORY, next.toString()).apply()
    }

    inner class EngineBridge {
        @JavascriptInterface
        fun onReady(ms: Int) {
            engineReady = true
            mainHandler.post { resetIdle("Ready") }
        }

        @JavascriptInterface
        fun onResult(text: String, lang: String, ms: Int, audioSec: Double, fillers: Int) {
            mainHandler.post {
                val clean = text.trim()
                if (clean.isEmpty()) {
                    resetIdle("No speech")
                    return@post
                }
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("BOL", clean))
                saveHistory(clean, lang, audioSec, fillers)

                resetIdle("✓ Copied ($lang)")
            }
        }

        @JavascriptInterface
        fun onError(msg: String) {
            getSharedPreferences(PREFS_NAME, MODE_PRIVATE).edit().putString(KEY_LAST_ERROR, msg).apply()
            mainHandler.post {
                val shortMsg = msg.replace("\n", " ").take(26)
                resetIdle(shortMsg.ifEmpty { "Error" })
            }
        }
    }

    override fun onDestroy() {
        isRunning = false
        isRecording = false
        overlayView?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        webView?.destroy()
        super.onDestroy()
    }
}
