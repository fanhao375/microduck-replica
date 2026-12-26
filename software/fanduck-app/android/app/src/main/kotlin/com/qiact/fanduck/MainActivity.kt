package com.qiact.fanduck

import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.media.ToneGenerator
import androidx.core.content.FileProvider
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.File

/** 单独起个名字：别的插件也带 FileProvider，重名会合不到一起 */
class UpdateFileProvider : FileProvider()

class MainActivity : FlutterActivity() {
    private var tones: ToneGenerator? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "microduck/ble")
            .setMethodCallHandler { call, result ->
                if (call.method == "removeBond") {
                    result.success(removeBond(call.argument<String>("mac")))
                } else {
                    result.notImplemented()
                }
            }
        // App 更新：打开系统的安装界面。没允许过「安装未知应用」时，系统自己会带人去开
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "fanduck/app")
            .setMethodCallHandler { call, result ->
                if (call.method == "install") {
                    try {
                        val apk = File(call.argument<String>("path")!!)
                        val uri = FileProvider.getUriForFile(this, "$packageName.update", apk)
                        startActivity(
                            Intent(Intent.ACTION_VIEW)
                                .setDataAndType(uri, "application/vnd.android.package-archive")
                                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        )
                        result.success(null)
                    } catch (e: Exception) {
                        result.error("install", e.message, null)
                    }
                } else {
                    result.notImplemented()
                }
            }
        // 「嘀」一声：两只手抱着它校准时看不了屏幕，做好一步靠听。响不了就算了，不影响校准
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "fanduck/beep")
            .setMethodCallHandler { call, result ->
                try {
                    val t = tones ?: ToneGenerator(AudioManager.STREAM_MUSIC, 90).also { tones = it }
                    when (call.method) {
                        "step" -> t.startTone(ToneGenerator.TONE_PROP_BEEP, 120)
                        "done" -> t.startTone(ToneGenerator.TONE_PROP_ACK, 260)
                        "wrong" -> t.startTone(ToneGenerator.TONE_PROP_NACK, 320)
                    }
                } catch (e: RuntimeException) {
                    tones = null
                }
                result.success(null)
            }
    }

    override fun onDestroy() {
        tones?.release()
        tones = null
        super.onDestroy()
    }

    // 「忘记」：删掉手机系统里和这只 microduck 的蓝牙配对。本来就没配对也算成功。
    // removeBond 不在公开接口里，只能反射调用；调不了（没权限、系统不让）返回 false，由 App 提示去系统设置里删。
    private fun removeBond(mac: String?): Boolean {
        if (mac == null) return false
        return try {
            val adapter = (getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager).adapter
                ?: return false
            val device = adapter.getRemoteDevice(mac)
            if (device.bondState == BluetoothDevice.BOND_NONE) return true
            device.javaClass.getMethod("removeBond").invoke(device) as? Boolean ?: false
        } catch (e: Exception) {
            false
        }
    }
}
