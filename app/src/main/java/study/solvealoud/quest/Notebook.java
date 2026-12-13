package study.solvealoud.quest;

import android.app.Activity;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import org.json.JSONTokener;

import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpRetryException;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.SocketTimeoutException;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Ordered reading updates over the paired PC's USB tunnel. The most recent edit must arrive last. */
public final class Notebook {
    private static final String ENDPOINT = "http://127.0.0.1:18931/v1/reading";
    private static final int MAX_BYTES = 16 * 1024 * 1024;
    private static final String CODE = "Check the 12-digit pairing code shown on your computer.";
    private static final String LARGE = "This reading exceeds 16 MiB. Split it into smaller readings.";
    private static final String INVALID = "The reading could not be sent. Check the title and pages, then try again.";
    private static final String TIMED_OUT = "The computer did not confirm the update within 30 seconds. Try syncing again.";
    private static final String NO_REPLY = "The computer did not confirm the update. Check USB and try syncing again.";

    private final Activity activity;
    private final Voice.Events events;
    private final ExecutorService queue = Executors.newSingleThreadExecutor();
    private final ScheduledExecutorService watchdog = Executors.newSingleThreadScheduledExecutor();
    private volatile HttpURLConnection active;
    private volatile boolean closed;

    public Notebook(Activity activity, Voice.Events events) {
        this.activity = activity;
        this.events = events;
    }

    /** Call on the UI thread. The operation ID identifies the callback, independently of the book ID. */
    public void sync(String id, String pairing, String bookJson) {
        if (closed) return;
        String label = id == null || id.length() > 256 ? "" : id;
        queue.execute(() -> send(label, pairing, bookJson));
    }

    public void close() {
        if (closed) return;
        closed = true;
        queue.shutdownNow();
        HttpURLConnection connection = active;
        if (connection != null) watchdog.execute(() -> disconnect(connection));
        watchdog.shutdown();
    }

    private static void disconnect(HttpURLConnection connection) {
        try { connection.disconnect(); } catch (RuntimeException ignored) {}
    }

    private void report(String id, boolean ok, String message) {
        if (closed) return;
        String detail = "{\"id\":" + JSONObject.quote(id) + ",\"text\":" + JSONObject.quote(message) + "}";
        activity.runOnUiThread(() -> { if (!closed) events.event(ok ? "synced" : "syncError", detail); });
    }

    // Forward only a text notebook or a deletion. No UI settings, images or conversations.
    private static boolean valid(String json) throws JSONException {
        JSONTokener tokens = new JSONTokener(json);
        Object value = tokens.nextValue();
        if (!(value instanceof JSONObject) || tokens.nextClean() != 0) return false;
        JSONObject book = (JSONObject) value;
        if (!(book.opt("id") instanceof String) || book.getString("id").trim().isEmpty()) return false;
        if (book.has("deleted")) return book.length() == 2 && Boolean.TRUE.equals(book.opt("deleted"));
        JSONArray pages = book.optJSONArray("pages");
        if (book.length() != 3 || !(book.opt("title") instanceof String) || pages == null) return false;
        for (int i = 0; i < pages.length(); i++) if (!(pages.opt(i) instanceof String)) return false;
        return true;
    }

    private static String status(int code) {
        if (code == 401 || code == 403) return CODE;
        if (code == 413) return LARGE;
        if (code == 400 || code == 422) return INVALID;
        if (code >= 300 && code < 400) return "The computer requested a redirect. The tutor only uses its USB connection.";
        return "The computer could not confirm the update (HTTP " + code + "). Try syncing again.";
    }

    private static String confirmation(HttpURLConnection connection) throws IOException, JSONException {
        StringBuilder data = new StringBuilder();
        try (InputStreamReader input = new InputStreamReader(connection.getInputStream(),
                StandardCharsets.UTF_8.newDecoder())) {
            char[] chars = new char[1024];
            int n;
            while ((n = input.read(chars)) != -1) {
                if (data.length() + n > 8192) throw new IOException("Oversized confirmation");
                data.append(chars, 0, n);
            }
        }
        Object text = new JSONObject(data.toString()).opt("text");
        if (!(text instanceof String) || ((String) text).trim().isEmpty()) throw new IOException("Missing receipt");
        return (String) text;
    }

    private void send(String id, String pairing, String json) {
        if (closed) return;
        boolean success = false;
        String message = NO_REPLY;
        AtomicBoolean settled = new AtomicBoolean();
        ScheduledFuture<?> deadline = null;
        try {
            if (pairing == null || !pairing.matches("[0-9]{12}")) { message = CODE; return; }
            if (json == null) { message = INVALID; return; }
            if (json.length() > MAX_BYTES) { message = LARGE; return; }
            byte[] body = json.getBytes(StandardCharsets.UTF_8);
            if (body.length > MAX_BYTES) { message = LARGE; return; }
            if (!valid(json)) { message = INVALID; return; }
            HttpURLConnection conn = (HttpURLConnection) URI.create(ENDPOINT).toURL().openConnection(Proxy.NO_PROXY);
            active = conn;
            if (closed) return;
            conn.setInstanceFollowRedirects(false);
            conn.setUseCaches(false);
            conn.setConnectTimeout(30000);
            conn.setReadTimeout(30000);
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setFixedLengthStreamingMode(body.length);
            conn.setRequestProperty("Authorization", "Bearer " + pairing);
            conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            conn.setRequestProperty("Accept", "application/json");
            conn.setRequestProperty("Accept-Encoding", "identity");
            conn.setRequestProperty("Connection", "close");
            // HttpURLConnection has no write timeout. Also bound the whole transfer.
            deadline = watchdog.schedule(() -> {
                if (settled.compareAndSet(false, true)) {
                    report(id, false, TIMED_OUT);
                    disconnect(conn);
                }
            }, 30, TimeUnit.SECONDS);
            try (OutputStream stream = conn.getOutputStream()) {
                if (closed || settled.get()) return;
                stream.write(body);
            }
            int code = conn.getResponseCode();
            if (code != HttpURLConnection.HTTP_OK) { message = status(code); return; }
            message = confirmation(conn);
            success = true;
        } catch (HttpRetryException e) { message = status(e.responseCode()); }
        catch (SocketTimeoutException e) { message = TIMED_OUT; }
        catch (JSONException e) { message = active == null ? INVALID : NO_REPLY; }
        catch (IOException | RuntimeException e) { message = NO_REPLY; }
        finally {
            if (deadline != null) deadline.cancel(false);
            if (settled.compareAndSet(false, true)) report(id, success, message);
            if (active != null) disconnect(active);
            active = null;
        }
    }
}
