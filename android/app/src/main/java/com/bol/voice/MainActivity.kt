package com.bol.voice

import android.Manifest
import android.annotation.SuppressLint
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        webView = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            webViewClient = object : WebViewClient() {
                override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                    val path = request.url.path ?: return null
                    if (request.url.host != "appassets.androidplatform.net" || !path.startsWith("/assets/")) return null
                    val rel = path.removePrefix("/assets/")
                    return try {
                        val stream = assets.open(rel)
                        val mime = when {
                            rel.endsWith(".html") -> "text/html"
                            rel.endsWith(".png") -> "image/png"
                            else -> "application/octet-stream"
                        }
                        WebResourceResponse(mime, if (mime == "text/html") "utf-8" else null, stream)
                    } catch (_: Exception) { null }
                }
            }
            addJavascriptInterface(AppBridge(), "BolApp")
            loadUrl("https://appassets.androidplatform.net/assets/dashboard.html")
        }
        setContentView(webView)
    }

    override fun onResume() {
        super.onResume()
        webView.evaluateJavascript("window.refreshNativeState && window.refreshNativeState()", null)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        webView.evaluateJavascript("window.refreshNativeState && window.refreshNativeState()", null)
    }

    inner class AppBridge {
        @JavascriptInterface
        fun getState(): String {
            val prefs = getSharedPreferences(BolOverlayService.PREFS_NAME, MODE_PRIVATE)
            return JSONObject().apply {
                put("running", BolOverlayService.isRunning)
                put("hasMic", ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
                put("hasOverlay", Settings.canDrawOverlays(this@MainActivity))
                put("mode", prefs.getString(BolOverlayService.KEY_MODE, "auto") ?: "auto")
                put("lastError", prefs.getString(BolOverlayService.KEY_LAST_ERROR, "") ?: "")
            }.toString()
        }

        @JavascriptInterface
        fun toggleOverlay() {
            runOnUiThread {
                if (BolOverlayService.isRunning) {
                    stopService(Intent(this@MainActivity, BolOverlayService::class.java))
                    return@runOnUiThread
                }
                val hasMic = ContextCompat.checkSelfPermission(this@MainActivity, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                if (!hasMic) {
                    requestMic()
                    return@runOnUiThread
                }
                if (!Settings.canDrawOverlays(this@MainActivity)) {
                    requestOverlay()
                    return@runOnUiThread
                }
                ContextCompat.startForegroundService(this@MainActivity, Intent(this@MainActivity, BolOverlayService::class.java))
            }
        }

        @JavascriptInterface
        fun requestMic() {
            runOnUiThread {
                val perms = mutableListOf(Manifest.permission.RECORD_AUDIO)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) perms.add(Manifest.permission.POST_NOTIFICATIONS)
                ActivityCompat.requestPermissions(this@MainActivity, perms.toTypedArray(), 101)
            }
        }

        @JavascriptInterface
        fun requestOverlay() {
            runOnUiThread {
                Toast.makeText(this@MainActivity, "Allow 'Display over other apps' for BOL", Toast.LENGTH_LONG).show()
                startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            }
        }

        @JavascriptInterface
        fun setMode(mode: String) {
            getSharedPreferences(BolOverlayService.PREFS_NAME, MODE_PRIVATE)
                .edit().putString(BolOverlayService.KEY_MODE, mode).apply()
        }

        @JavascriptInterface
        fun getHistory(): String {
            return getSharedPreferences(BolOverlayService.PREFS_NAME, MODE_PRIVATE)
                .getString(BolOverlayService.KEY_HISTORY, "[]") ?: "[]"
        }

        @JavascriptInterface
        fun deleteHistory(id: Long, text: String, time: String) {
            val prefs = getSharedPreferences(BolOverlayService.PREFS_NAME, MODE_PRIVATE)
            val arr = try { JSONArray(prefs.getString(BolOverlayService.KEY_HISTORY, "[]")) } catch (_: Exception) { JSONArray() }
            val next = JSONArray()
            var removed = false
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                val objId = obj.optLong("id", -1L)
                val match = if (id > 0L && objId > 0L) (objId == id)
                else (obj.optString("text", "") == text && obj.optString("time", "") == time)
                if (match && !removed) {
                    removed = true
                    continue
                }
                next.put(obj)
            }
            prefs.edit().putString(BolOverlayService.KEY_HISTORY, next.toString()).commit()
        }

        @JavascriptInterface
        fun copyText(text: String) {
            runOnUiThread {
                val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                cm.setPrimaryClip(ClipData.newPlainText("BOL", text))
            }
        }

        @JavascriptInterface
        fun shareText(text: String) {
            runOnUiThread {
                val i = Intent(Intent.ACTION_SEND).apply {
                    type = "text/plain"
                    putExtra(Intent.EXTRA_TEXT, text)
                }
                startActivity(Intent.createChooser(i, "Share BOL transcript"))
            }
        }
    }
}
