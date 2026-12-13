package study.solvealoud.quest;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.ImageFormat;
import android.graphics.Matrix;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.graphics.YuvImage;
import android.graphics.drawable.GradientDrawable;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Size;
import android.view.*;
import android.widget.*;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;

/** One user-initiated page scan. Nothing is written to disk. Use one instance per scan. */
public final class PageCamera implements TextureView.SurfaceTextureListener {
    public interface Result {
        /** Both arguments are null if the user cancels. Always called on the main thread. */
        void complete(byte[] jpeg, String error);
    }

    private static final int INK = 0xff101c28, MINT = 0xff91edcb;
    private static final int QUALITY = 98, BURST = 6;
    private static final String UNAVAILABLE =
            "Enable passthrough and camera access on your Quest, then retry or import a photo.";
    private static final CameraCharacteristics.Key<Integer> SOURCE =
            new CameraCharacteristics.Key<>("com.meta.extra_metadata.camera_source", int.class);
    private static final CameraCharacteristics.Key<Integer> POSITION =
            new CameraCharacteristics.Key<>("com.meta.extra_metadata.position", int.class);

    // A single application-scoped callback thread keeps late camera callbacks safe after dismiss.
    // Only the worker touches CameraDevice, CameraCaptureSession or ImageReader state.
    private static final Handler worker;
    static {
        HandlerThread thread = new HandlerThread("SolveAloud.PageCamera");
        thread.start();
        worker = new Handler(thread.getLooper());
    }
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Activity activity;
    private final Result result;
    private Dialog dialog;
    private FrameLayout holder;
    private TextureView preview;
    private Button snap, rotate;
    private TextView hint;
    private int viewRotation;
    private boolean firstFrame, busy;
    private volatile boolean closed, streaming, exposureSettled;
    private volatile Size previewSize, photoSize;
    private volatile int sensor;

    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader reader;
    private Surface surface;
    private int frameCount, rotation;
    private long lastSample;
    private double bestScore = -1;
    private Image winner;
    private Bitmap backup;
    private boolean sampling;
    private final Runnable timeout = () ->
            finish(null, "Camera timed out. Check passthrough and camera access, then try again.");

    public PageCamera(Activity activity, Result result) {
        this.activity = activity;
        this.result = result;
    }

    private int dp(int n) { return Math.round(n * activity.getResources().getDisplayMetrics().density); }

    private Button action(String text, boolean primary) {
        Button b = new Button(activity);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(17);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setPadding(dp(4), 0, dp(4), 0);
        b.setTextColor(primary ? INK : Color.WHITE);
        GradientDrawable background = new GradientDrawable();
        background.setCornerRadius(dp(14));
        background.setColor(primary ? MINT : 0xff273c4e);
        b.setBackground(new android.graphics.drawable.RippleDrawable(
                android.content.res.ColorStateList.valueOf(0x44ffffff), background, null));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, dp(54), primary ? 1.5f : 1);
        p.setMargins(dp(4), 0, dp(4), 0);
        b.setLayoutParams(p);
        return b;
    }

    /** Caller obtains camera permission before opening. Call close() in Activity.onPause(). */
    public void open() {
        if (Looper.myLooper() != Looper.getMainLooper()) { ui.post(this::open); return; }
        if (closed || dialog != null) return;
        if (activity.isFinishing() || activity.isDestroyed()) { close(); return; }
        dialog = new Dialog(activity, android.R.style.Theme_Material_NoActionBar_Fullscreen);
        dialog.setOnCancelListener(d -> close());
        dialog.setOnDismissListener(d -> close());
        dialog.setCanceledOnTouchOutside(false);
        LinearLayout root = new LinearLayout(activity);
        root.setBackgroundColor(INK);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(12), dp(10), dp(12), dp(12));
        hint = new TextView(activity);
        hint.setTextColor(Color.WHITE);
        hint.setGravity(Gravity.CENTER);
        hint.setTextSize(17);
        hint.setPadding(0, 0, 0, dp(10));
        hint.setText("Opening the headset camera…");
        root.addView(hint, -1, -2);
        holder = new FrameLayout(activity);
        preview = new TextureView(activity);
        preview.setSurfaceTextureListener(this);
        holder.addView(preview, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        holder.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> fitPreview());
        root.addView(holder, new LinearLayout.LayoutParams(-1, 0, 1));
        LinearLayout controls = new LinearLayout(activity);
        controls.setPadding(0, dp(12), 0, 0);
        Button cancel = action("Cancel", false);
        cancel.setOnClickListener(v -> close());
        controls.addView(cancel);
        rotate = action("Rotate", false);
        rotate.setOnClickListener(v -> {
            viewRotation = (viewRotation + 90) % 360;
            fitPreview();
        });
        controls.addView(rotate);
        snap = action("Capture page", true);
        snap.setEnabled(false);
        snap.setAlpha(0.48f);
        snap.setOnClickListener(v -> capture());
        controls.addView(snap);
        root.addView(controls, -1, -2);
        dialog.setContentView(root);
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED);
        dialog.show();
        dialog.getWindow().setLayout(-1, -1);
        ui.postDelayed(timeout, 12000);
    }

    public void close() { finish(null, null); }

    private void finish(byte[] data, String error) {
        if (Looper.myLooper() != Looper.getMainLooper()) { ui.post(() -> finish(data, error)); return; }
        if (closed) return;
        closed = true;
        ui.removeCallbacksAndMessages(null);
        worker.post(this::release);
        if (dialog != null && dialog.isShowing()) dialog.dismiss();
        result.complete(data, error);
    }

    private void release() {
        sampling = false;
        if (session != null) { session.close(); session = null; }
        if (device != null) { device.close(); device = null; }
        if (winner != null) { winner.close(); winner = null; }
        if (reader != null) { reader.close(); reader = null; }
        if (surface != null) { surface.release(); surface = null; }
        if (backup != null) { backup.recycle(); backup = null; }
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture, int w, int h) {
        viewRotation = (360 - preview.getDisplay().getRotation() * 90) % 360;
        worker.post(() -> connect(texture));
    }

    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) {
        // TextureView layout changes reset the default buffer size. Keep the camera stream
        // at its native resolution even when the user resizes the app panel.
        if (!closed && previewSize != null)
            t.setDefaultBufferSize(previewSize.getWidth(), previewSize.getHeight());
        fitPreview();
    }
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t) {
        // Avoid window changes during the view's own destruction callback.
        if (!closed) ui.post(this::close);
        return true;
    }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture t) {
        if (firstFrame || closed || !streaming) return;
        firstFrame = true;
        hint.setText("Adjusting exposure…");
        // Some headset versions omit AE_STATE. Allow a longer warm-up in that case.
        ui.postDelayed(() -> { if (exposureSettled) enableCapture(); }, 500);
        ui.postDelayed(this::enableCapture, 1200);
    }

    private void enableCapture() {
        if (closed || busy || snap.isEnabled()) return;
        ui.removeCallbacks(timeout);
        snap.setEnabled(true);
        snap.setAlpha(1);
        Size output = photoSize != null ? photoSize : previewSize;
        hint.setText("Fill the frame with one page and hold still.   " +
                output.getWidth() + " × " + output.getHeight());
    }

    // TextureView applies the sensor orientation. Rotate the view itself, leaving getBitmap()
    // in sensor-corrected coordinates, and apply the same manual rotation to the saved image.
    private void fitPreview() {
        if (closed || previewSize == null || holder.getWidth() == 0 || holder.getHeight() == 0) return;
        int w = previewSize.getWidth(), h = previewSize.getHeight();
        if (sensor % 180 != 0) { int swap = h; h = w; w = swap; }
        boolean sideways = viewRotation % 180 != 0;
        float scale = Math.min((float) holder.getWidth() / (sideways ? h : w),
                (float) holder.getHeight() / (sideways ? w : h));
        int width = Math.round(w * scale), height = Math.round(h * scale);
        preview.setRotation(viewRotation);
        if (preview.getLayoutParams().width != width || preview.getLayoutParams().height != height) {
            preview.setLayoutParams(new FrameLayout.LayoutParams(width, height, Gravity.CENTER));
        }
    }

    // Constrain aspect and pixel count to formats supported by the Quest page scanner.
    private static Size bestSize(Size[] sizes, Size match) {
        Size best = null;
        int largest = 0;
        if (sizes != null) for (Size s : sizes) {
            int w = s.getWidth(), h = s.getHeight();
            if (w < 20 || h < 20 || w > 2048 || h > 2048 || w % 2 != 0 || h % 2 != 0) continue;
            if (w != h && w * 3 != h * 4) continue;
            if (match != null && match.getHeight() * w != match.getWidth() * h) continue;
            if (w * h > largest) { largest = w * h; best = s; }
        }
        return best;
    }

    @SuppressLint("MissingPermission")
    private void connect(SurfaceTexture texture) {
        if (closed) return;
        try {
            CameraManager manager = (CameraManager) activity.getSystemService(Context.CAMERA_SERVICE);
            String selected = null;
            for (String id : manager.getCameraIdList()) {
                CameraCharacteristics c = manager.getCameraCharacteristics(id);
                Integer source, position;
                try { source = c.get(SOURCE); position = c.get(POSITION); }
                catch (IllegalArgumentException unknownTag) { continue; }
                // Never substitute an avatar or another unrelated camera.
                if (source == null || source != 0) continue;
                StreamConfigurationMap map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                if (map == null) continue;
                Size[] textures = map.getOutputSizes(SurfaceTexture.class);
                Size photo = bestSize(map.getOutputSizes(ImageFormat.YUV_420_888), null);
                Size live = bestSize(textures, photo);
                if (live == null) { live = bestSize(textures, null); photo = null; }
                if (live == null) continue;
                Integer degrees = c.get(CameraCharacteristics.SENSOR_ORIENTATION);
                sensor = degrees == null ? 0 : degrees;
                previewSize = live;
                photoSize = photo;
                selected = id;
                if (position != null && position == 0) break;
            }
            if (closed) return;
            if (selected == null) { finish(null, UNAVAILABLE); return; }
            texture.setDefaultBufferSize(previewSize.getWidth(), previewSize.getHeight());
            surface = new Surface(texture);
            ui.post(this::fitPreview);
            manager.openCamera(selected, new CameraDevice.StateCallback() {
                @Override public void onOpened(CameraDevice camera) {
                    if (closed) { camera.close(); return; }
                    device = camera;
                    configure(photoSize != null);
                }
                @Override public void onDisconnected(CameraDevice camera) {
                    camera.close();
                    finish(null, "The headset camera disconnected. Check passthrough, then retry.");
                }
                @Override public void onError(CameraDevice camera, int error) {
                    camera.close();
                    finish(null, error == ERROR_CAMERA_IN_USE || error == ERROR_MAX_CAMERAS_IN_USE
                            ? "The camera is busy. Close other camera apps and try again." : UNAVAILABLE);
                }
            }, worker);
        } catch (CameraAccessException | RuntimeException ex) { finish(null, UNAVAILABLE); }
    }

    @SuppressWarnings("deprecation")
    private void configure(boolean dual) {
        if (closed) return;
        try {
            List<Surface> targets = new ArrayList<>();
            targets.add(surface);
            if (dual) {
                reader = ImageReader.newInstance(photoSize.getWidth(), photoSize.getHeight(),
                        ImageFormat.YUV_420_888, 3);
                reader.setOnImageAvailableListener(this::onImage, worker);
                targets.add(reader.getSurface());
            } else {
                if (reader != null) { reader.close(); reader = null; }
                photoSize = null;
            }
            device.createCaptureSession(targets, new CameraCaptureSession.StateCallback() {
                @Override public void onConfigured(CameraCaptureSession s) {
                    if (closed) { s.close(); return; }
                    session = s;
                    try {
                        CaptureRequest.Builder request = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                        for (Surface output : targets) request.addTarget(output);
                        s.setRepeatingRequest(request.build(), new CameraCaptureSession.CaptureCallback() {
                            @Override public void onCaptureCompleted(CameraCaptureSession active,
                                    CaptureRequest req, TotalCaptureResult frame) {
                                Integer ae = frame.get(CaptureResult.CONTROL_AE_STATE);
                                exposureSettled = ae != null && (ae == CaptureResult.CONTROL_AE_STATE_CONVERGED
                                        || ae == CaptureResult.CONTROL_AE_STATE_LOCKED);
                            }
                        }, worker);
                        streaming = true;
                    } catch (CameraAccessException | RuntimeException ex) { onConfigureFailed(s); }
                }
                @Override public void onConfigureFailed(CameraCaptureSession s) {
                    s.close();
                    if (dual) configure(false);
                    else finish(null, UNAVAILABLE);
                }
            }, worker);
        } catch (CameraAccessException | RuntimeException ex) {
            if (dual) configure(false);
            else finish(null, UNAVAILABLE);
        }
    }

    private void capture() {
        if (busy || closed) return;
        busy = true;
        snap.setEnabled(false);
        rotate.setEnabled(false);
        snap.setText("Capturing…");
        hint.setText("Hold still while I select the sharpest frame.");
        ui.postDelayed(timeout, 6500);
        int angle = viewRotation;
        worker.post(() -> {
            if (closed) return;
            rotation = (sensor + angle) % 360;
            sampling = reader != null;
            if (sampling) {
                // An accepted dual-stream configuration may yield preview frames only.
                worker.postDelayed(() -> { if (sampling && !closed) startBackup(); }, 1050);
            } else startBackup();
        });
    }

    private void startBackup() {
        sampling = false;
        if (winner != null) { winner.close(); winner = null; }
        bestScore = -1;
        frameCount = 0;
        ui.post(this::sampleTexture);
    }

    // Score text edges using squared second differences, sampling the central 80% of the page.
    // Ignore small differences so low-light sensor noise has less influence on the ranking.
    private static double detail(ByteBuffer pixels, int row, int step, int w, int h) {
        long sum = 0;
        int base = pixels.position();
        for (int y = h / 10; y < h - h / 10; y += 4) {
            for (int x = w / 10; x < w - w / 10; x += 4) {
                int i = base + y * row + x * step;
                int edge = 4 * (pixels.get(i) & 255) - (pixels.get(i - step) & 255)
                        - (pixels.get(i + step) & 255) - (pixels.get(i - row) & 255)
                        - (pixels.get(i + row) & 255);
                if (Math.abs(edge) > 24) sum += edge * edge;
            }
        }
        return sum;
    }

    private void onImage(ImageReader stream) {
        if (closed || reader != stream) return;
        Image frame = null;
        try {
            frame = stream.acquireLatestImage();
            if (frame == null || !sampling) return;
            long now = SystemClock.elapsedRealtime();
            if (lastSample != 0 && now - lastSample < 32) return;
            lastSample = now;
            Image.Plane y = frame.getPlanes()[0];
            double score = detail(y.getBuffer(), y.getRowStride(), y.getPixelStride(),
                    frame.getWidth(), frame.getHeight());
            if (score > bestScore) {
                bestScore = score;
                if (winner != null) winner.close();
                winner = frame;
                frame = null;
            }
            if (++frameCount == BURST) {
                sampling = false;
                finish(jpeg(winner, rotation), null);
            }
        } catch (RuntimeException ex) {
            if (sampling || winner != null) startBackup();
            else finish(null, UNAVAILABLE);
        } catch (OutOfMemoryError ex) {
            finish(null, "Could not process this frame. Close other apps and try again.");
        } finally { if (frame != null) frame.close(); }
    }

    // Convert strided Y, U and V planes directly to rotated NV21. No intermediate JPEG.
    private static byte[] jpeg(Image frame, int degrees) {
        int w = frame.getWidth(), h = frame.getHeight();
        int width = degrees % 180 == 0 ? w : h;
        int height = degrees % 180 == 0 ? h : w;
        byte[] nv21 = new byte[w * h * 3 / 2];
        Image.Plane[] planes = frame.getPlanes();
        for (int i = 0; i < 3; i++) {
            Image.Plane p = planes[i];
            int scale = i == 0 ? 1 : 2;
            copyPlane(p.getBuffer(), p.getPixelStride(), p.getRowStride(), w / scale,
                    h / scale, nv21, i == 0 ? 0 : w * h + (2 - i), scale, degrees);
        }
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        if (!new YuvImage(nv21, ImageFormat.NV21, width, height, null)
                .compressToJpeg(new Rect(0, 0, width, height), QUALITY, bytes))
            throw new IllegalStateException("Could not encode the capture");
        return bytes.toByteArray();
    }

    private static void copyPlane(ByteBuffer src, int pixel, int row, int w, int h,
                                  byte[] dst, int offset, int step, int degrees) {
        int first = src.position();
        for (int y = 0; y < h; y++) {
            int from = first + y * row;
            if (degrees == 0 && pixel == 1 && step == 1) {
                src.position(from);
                src.get(dst, offset + y * w, w);
                continue;
            }
            int to, increment;
            switch (degrees) {
                case 90: to = h - 1 - y; increment = h; break;
                case 180: to = (h - y) * w - 1; increment = -1; break;
                case 270: to = (w - 1) * h + y; increment = -h; break;
                default: to = y * w; increment = 1;
            }
            to = offset + step * to;
            increment *= step;
            for (int x = 0; x < w; x++, to += increment, from += pixel) dst[to] = src.get(from);
        }
    }

    // Some camera HALs reject simultaneous YUV and preview streams. Sample the full-size
    // texture instead on those devices. Limit GPU readbacks and only keep the best bitmap.
    private void sampleTexture() {
        if (closed) return;
        try {
            int w = previewSize.getWidth(), h = previewSize.getHeight();
            Bitmap b = sensor % 180 == 0 ? preview.getBitmap(w, h) : preview.getBitmap(h, w);
            if (b == null) { finish(null, UNAVAILABLE); return; }
            int turn = viewRotation;
            worker.post(() -> scoreTexture(b, turn));
        } catch (RuntimeException | OutOfMemoryError ex) { finish(null, UNAVAILABLE); }
    }

    private void scoreTexture(Bitmap b, int turn) {
        if (closed) { b.recycle(); return; }
        try {
            int edge = Math.min(640, Math.min(b.getWidth(), b.getHeight()));
            int[] colors = new int[edge * edge];
            b.getPixels(colors, 0, edge, (b.getWidth() - edge) / 2, (b.getHeight() - edge) / 2, edge, edge);
            byte[] green = new byte[colors.length];
            for (int i = 0; i < colors.length; i++) green[i] = (byte) (colors[i] >> 8);
            double score = detail(ByteBuffer.wrap(green), edge, 1, edge, edge);
            if (score > bestScore) {
                if (backup != null) backup.recycle();
                backup = b;
                bestScore = score;
            } else b.recycle();
            if (++frameCount < 3) { ui.postDelayed(this::sampleTexture, 45); return; }
            Matrix m = new Matrix();
            m.setRotate(turn);
            Bitmap image = Bitmap.createBitmap(backup, 0, 0, backup.getWidth(), backup.getHeight(), m, true);
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            boolean encoded = image.compress(Bitmap.CompressFormat.JPEG, QUALITY, bytes);
            if (image != backup) image.recycle();
            if (encoded) finish(bytes.toByteArray(), null);
            else finish(null, UNAVAILABLE);
        } catch (RuntimeException | OutOfMemoryError ex) { finish(null, UNAVAILABLE); }
    }
}
