package study.solvealoud.glasses

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.WindowManager
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import com.meta.wearable.dat.camera.Camera
import com.meta.wearable.dat.camera.addCamera
import com.meta.wearable.dat.camera.types.StreamConfiguration
import com.meta.wearable.dat.camera.types.StreamState
import com.meta.wearable.dat.camera.types.VideoQuality
import com.meta.wearable.dat.core.Wearables
import com.meta.wearable.dat.core.selectors.AutoDeviceSelector
import com.meta.wearable.dat.core.session.DeviceSession
import com.meta.wearable.dat.core.session.DeviceSessionState
import com.meta.wearable.dat.core.types.Permission
import com.meta.wearable.dat.core.types.PermissionStatus
import com.meta.wearable.dat.core.types.RegistrationState
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.first

class MainActivity : ComponentActivity() {
    private companion object { var initialized = false }
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var session: DeviceSession? = null
    private var camera: Camera? = null
    private var shot: Job? = null
    private var image: Bitmap? = null
    private var observing = false
    private var registered = false
    private var granted = false
    private var exporting = false
    private lateinit var status: TextView
    private lateinit var preview: ImageView
    private lateinit var connect: Button
    private lateinit var allow: Button
    private lateinit var capture: Button
    private lateinit var stop: Button
    private lateinit var save: Button
    private lateinit var discard: Button
    private lateinit var unlink: Button

    private val bluetooth = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) initialize() else show("Bluetooth access is needed to connect your glasses.")
    }
    private val requestCamera = registerForActivityResult(Wearables.RequestPermissionContract()) {
        granted = it.getOrDefault(PermissionStatus.Denied) == PermissionStatus.Granted
        show(if (granted) "Camera permitted. Aim at one page and tap Capture."
            else "Glasses camera access was declined. No photo taken.")
    }
    private val chooseFile = registerForActivityResult(ActivityResultContracts.CreateDocument("image/jpeg")) {
        val snapshot = image
        if (it == null || snapshot == null || !exporting || it.scheme != "content") {
            exporting = false
            show("Export cancelled. An empty file may remain in the selected location.")
        } else export(it, snapshot)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        val margin = (20 * resources.displayMetrics.density).toInt()
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(margin, margin, margin, margin)
        }
        val scroll = ScrollView(this).apply {
            setBackgroundColor(Color.rgb(16, 38, 48))
            addView(column)
            setOnApplyWindowInsetsListener { view, all ->
                val i = all.getInsets(android.view.WindowInsets.Type.systemBars() or
                    android.view.WindowInsets.Type.displayCutout())
                view.setPadding(i.left, i.top, i.right, i.bottom)
                all
            }
        }
        fun text(message: String, size: Int) = TextView(this).apply {
            text = message
            textSize = size.toFloat()
            setTextColor(Color.WHITE)
            setPadding(0, margin / 3, 0, margin / 2)
            column.addView(this)
        }
        fun action(title: String, run: () -> Unit) = Button(this).apply {
            text = title
            isAllCaps = false
            filterTouchesWhenObscured = true
            setOnClickListener {
                try { run() } catch (_: Exception) {
                    exporting = false
                    show("Action unavailable. Check Meta AI, Bluetooth and your phone settings.")
                }
            }
            column.addView(this)
        }
        text("SolveAloud Glasses", 28)
        text("Capture one page from your paired glasses. A short camera stream opens only when you tap Capture. No audio recording or automatic upload.", 16)
        status = text("", 17).apply {
            setTextColor(Color.rgb(153, 236, 202))
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        connect = action("Connect with Meta AI") {
            if (!canConnect()) bluetooth.launch(Manifest.permission.BLUETOOTH_CONNECT)
            else if (!observing) initialize()
            else Wearables.startRegistration(this)
        }
        allow = action("Allow glasses camera in Meta AI") {
            requestCamera.launch(Permission.CAMERA)
        }
        capture = action("Capture one page") { takePhoto() }
        stop = action("Stop camera") { cancelShot() }
        preview = ImageView(this).apply {
            adjustViewBounds = true
            contentDescription = "Captured page"
            column.addView(this)
        }
        save = action("Save JPEG…") {
            exporting = true
            show("Choose on-device storage for a local copy. A cloud folder uploads your image.")
            chooseFile.launch("SolveAloud-page-" + System.currentTimeMillis() + ".jpg")
        }
        discard = action("Discard preview") {
            clearImage()
            show("Preview discarded.")
        }
        unlink = action("Disconnect from Meta AI") { Wearables.startUnregistration(this) }
        text("Keep private details and bystanders out of view. Choose a local folder, then copy the JPEG to your PC by USB. Saved files remain until you delete them.", 15)
        setContentView(scroll)
        show("Pair your glasses in Meta AI first. Enable Developer Mode for this test app.")
        // Callback intents may be spoofed. Only SDK state can establish registration.
        if (canConnect()) initialize()
    }

    private fun canConnect() = checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) ==
        PackageManager.PERMISSION_GRANTED

    private fun initialize() {
        if (observing) return
        try {
            if (!initialized) {
                Wearables.initialize(applicationContext).getOrThrow()
                initialized = true
            }
        } catch (_: Exception) {
            show("Could not initialize. Install or update Meta AI and try again.")
            return
        }
        observing = true
        scope.launch {
            Wearables.registrationState.collect { state ->
                registered = state == RegistrationState.REGISTERED
                if (!registered) {
                    granted = false
                    cancelShot()
                }
                show(when (state) {
                    RegistrationState.REGISTERED -> "Connected. Allow camera access before capturing."
                    RegistrationState.AVAILABLE -> "Tap Connect with Meta AI to finish registration."
                    RegistrationState.REGISTERING -> "Complete registration in Meta AI."
                    RegistrationState.UNREGISTERING -> "Disconnecting…"
                    else -> "Check that Meta AI is installed and your glasses are paired."
                })
            }
        }
    }

    private fun show(message: String) {
        status.text = message
        val busy = shot != null
        val hasImage = image != null
        fun View.visible(value: Boolean) { visibility = if (value) View.VISIBLE else View.GONE }
        connect.visible(!registered && !hasImage)
        allow.visible(registered && !granted && !hasImage && !busy)
        capture.visible(registered && granted && !hasImage && !busy)
        stop.visible(busy)
        unlink.visible(registered && !hasImage && !busy)
        preview.visible(hasImage)
        discard.visible(hasImage && !exporting)
        save.visible(hasImage && !exporting)
    }

    private fun clearImage() {
        preview.setImageDrawable(null)
        image = null
    }

    private fun releaseCamera() {
        val oldCamera = camera
        val oldSession = session
        camera = null
        session = null
        runCatching { oldCamera?.close() }
        runCatching { oldSession?.stop() }
    }

    private fun cancelShot() {
        val running = shot ?: return
        shot = null
        running.cancel()
        releaseCamera()
        show("Capture stopped. No file saved.")
    }

    private fun takePhoto() {
        if (shot != null || !registered || !granted || image != null || !hasWindowFocus()) return
        val task = scope.launch(start = CoroutineStart.LAZY) {
            var message = "Capture failed. Check the glasses connection and camera permission."
            try {
                val photo = withTimeout(30000) {
                    show("Checking glasses and permission…")
                    val permission = Wearables.checkPermissionStatus(Permission.CAMERA).getOrThrow()
                    if (permission != PermissionStatus.Granted) {
                        granted = false
                        error("Permission missing")
                    }
                    val selector = AutoDeviceSelector()
                    selector.activeDeviceFlow().first { it != null }
                    ensureActive()
                    val link = Wearables.createSession(selector).getOrThrow()
                    session = link
                    try {
                        link.start()
                        link.state.first { it == DeviceSessionState.STARTED }
                        ensureActive()
                        show("Camera active. Hold the page steady…")
                        val active = link.addCamera(StreamConfiguration(
                            videoQuality = VideoQuality.MEDIUM, frameRate = 24, compressVideo = true
                        )).getOrThrow()
                        camera = active
                        val stream = active.stream
                        stream.start().getOrThrow()
                        stream.state.first { it == StreamState.STARTED }
                        stream.videoStream.first()
                        ensureActive()
                        stream.capturePhoto().getOrThrow()
                    } finally {
                        if (session === link) releaseCamera()
                    }
                }
                show("Camera stopped. Preparing preview…")
                val frame = withContext(Dispatchers.Default) { makePreview(photo) }
                ensureActive()
                image = frame
                preview.setImageBitmap(frame)
                message = "Check the page before saving. Choose local device storage to keep it offline."
            } catch (_: TimeoutCancellationException) {
                message = "Capture timed out. Check your glasses and try again."
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                granted = false
            } catch (_: OutOfMemoryError) {
                message = "The photo was too large to preview. Try again after freeing memory."
            } finally {
                if (shot === coroutineContext[Job]) {
                    releaseCamera()
                    shot = null
                    show(message)
                }
            }
        }
        shot = task
        task.start()
    }

    private fun export(destination: Uri, snapshot: Bitmap) {
        scope.launch {
            val result = try {
                withContext(Dispatchers.IO) {
                    val data = jpegBytes(snapshot)
                    ensureActive()
                    requireNotNull(contentResolver.openOutputStream(destination, "wt")).use { it.write(data) }
                }
                clearImage()
                "JPEG saved. Copy it to your PC and use Send-Photo-to-Quest.cmd."
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                "Save failed. Check free space and remove any partial file."
            } catch (_: OutOfMemoryError) {
                "Not enough memory to export this photo."
            }
            exporting = false
            show(result)
        }
    }

    override fun onPause() {
        cancelShot()
        super.onPause()
    }

    override fun onDestroy() {
        cancelShot()
        scope.cancel()
        clearImage()
        super.onDestroy()
    }
}
