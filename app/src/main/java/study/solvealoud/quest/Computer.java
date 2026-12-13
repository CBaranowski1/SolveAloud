package study.solvealoud.quest;

import android.app.Activity;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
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
import java.util.concurrent.Future;

/** ADB reverse USB connection to the paired computer. No user-supplied URLs, proxies or redirects. */
public final class Computer {
    private static final String ENDPOINT = "http://127.0.0.1:18931/v1/chat/completions";
    private static final String MODEL = "OBLITERATUS/Qwen4-35B-A3B-OBLITERATED";
    private static final String CODE = "Enter the 12-digit pairing code shown on your computer.";
    private static final String TOO_LONG = "This passage is too long. Select a smaller section and try again.";
    private static final String INTERRUPTED =
            "The reply was interrupted. Check your USB connection and try again.";
    private static final String BAD_REPLY =
            "The computer returned an unreadable reply. Restart the tutor on your computer and try again.";

    private final Activity activity;
    private final Voice.Events events;
    private final ExecutorService io = Executors.newFixedThreadPool(2);
    private final ExecutorService cleanup = Executors.newSingleThreadExecutor();
    private volatile Turn current;
    private boolean closed;

    public Computer(Activity activity, Voice.Events events) {
        this.activity = activity;
        this.events = events;
    }

    /** Start one new turn, silently superseding any earlier one. Public methods run on the UI thread. */
    public void ask(String id, String pairing, String system, String user) {
        ask(id, pairing, system, user, null, 0, null);
    }

    /** The paired PC can retrieve a reading by ID and select context for the current page and task. */
    public void ask(String id, String pairing, String system, String user, String readingId, int page, String task) {
        if (closed) return;
        cancel();
        Turn turn = new Turn(id);
        current = turn;
        if (pairing == null || !pairing.matches("[0-9]{12}")) turn.error(CODE);
        else if (user == null) turn.error("Ask a question or select a passage first.");
        else if (system == null || system.length() > 100000 || user.length() > 100000 - system.length())
            turn.error(TOO_LONG);
        else if (user.trim().isEmpty()) turn.error("Ask a question or select a passage first.");
        else if ((readingId != null && readingId.length() > 256) || (task != null && task.length() > 128))
            turn.error("Choose a reading and task again.");
        else turn.task = io.submit(() -> turn.run(pairing, system, user, readingId, page, task));
    }

    public void cancel() {
        Turn old = current;
        current = null; // Suppress even events that have already been queued for UI delivery.
        if (old == null) return;
        if (old.task != null) old.task.cancel(true);
        HttpURLConnection connection = old.connection;
        if (connection != null) cleanup.execute(() -> disconnect(connection));
    }

    public void close() {
        if (closed) return;
        closed = true;
        cancel();
        io.shutdownNow();
        cleanup.shutdown();
    }

    private static void disconnect(HttpURLConnection connection) {
        try { connection.disconnect(); } catch (RuntimeException ignored) {}
    }

    private static String statusMessage(int code) {
        if (code == 401 || code == 403) return "Pairing failed. " + CODE;
        if (code == 400 || code == 413 || code == 422) return TOO_LONG;
        if (code == 429 || code == 503) return "The computer model is loading or busy. Try again shortly.";
        if (code >= 300 && code < 400) return "The computer requested a redirect. The tutor only uses its USB connection.";
        return "Your computer couldn't answer (HTTP " + code + "). Check that the tutor model is running.";
    }

    private static byte[] request(String system, String user, String readingId, int page, String task)
            throws JSONException {
        JSONArray messages = new JSONArray()
                .put(new JSONObject().put("role", "system").put("content", system))
                .put(new JSONObject().put("role", "user").put("content", user));
        // Only the computer knows the selected model's context and the retrieved page count.
        JSONObject body = new JSONObject().put("model", MODEL).put("messages", messages)
                .put("stream", true)
                .put("chat_template_kwargs", new JSONObject().put("enable_thinking", false));
        if ((readingId != null && !readingId.isEmpty()) || (task != null && !task.isEmpty())) {
            body.put("solvealoud", new JSONObject().put("id", readingId == null ? "" : readingId)
                    .put("page", page).put("task", task == null ? "" : task));
        }
        return body.toString().getBytes(StandardCharsets.UTF_8);
    }

    private final class Turn {
        final String id;
        final Answer answer = new Answer();
        volatile HttpURLConnection connection;
        Future<?> task;
        boolean complete, truncated, planSent;
        int emitted;
        long lastUpdate;

        Turn(String id) { this.id = id == null || id.length() > 256 ? "" : id; }

        private void send(String type, String text) {
            if (current != this) return;
            String detail = "{\"id\":" + JSONObject.quote(id) + ",\"text\":" + JSONObject.quote(text) + "}";
            activity.runOnUiThread(() -> {
                if (current != this) return;
                if (!"delta".equals(type) && !"plan".equals(type)) current = null;
                events.event(type, detail);
            });
        }

        void error(String text) { send("aiError", text); }

        void run(String pairing, String system, String user, String readingId, int page, String task) {
            boolean connected = false;
            try {
                byte[] body = request(system, user, readingId, page, task);
                if (body.length > 384 * 1024) { error(TOO_LONG); return; }
                HttpURLConnection conn = (HttpURLConnection) URI.create(ENDPOINT).toURL().openConnection(Proxy.NO_PROXY);
                connection = conn;
                if (current != this) return;
                conn.setInstanceFollowRedirects(false);
                conn.setUseCaches(false);
                boolean verify = "verify".equals(task);
                conn.setConnectTimeout(verify ? 10000 : 5000);
                // Any task can become a deep problem after the PC retrieves the reading.
                conn.setReadTimeout(300000);
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setFixedLengthStreamingMode(body.length);
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                conn.setRequestProperty("Authorization", "Bearer " + pairing);
                conn.setRequestProperty("Accept", "text/event-stream");
                conn.setRequestProperty("Accept-Encoding", "identity");
                conn.setRequestProperty("Connection", "close");
                try (OutputStream output = conn.getOutputStream()) {
                    if (current != this) return;
                    output.write(body);
                }
                int code = conn.getResponseCode();
                if (code != HttpURLConnection.HTTP_OK) { error(statusMessage(code)); return; }
                connected = true;
                try (BufferedReader input = new BufferedReader(new InputStreamReader(
                        conn.getInputStream(), StandardCharsets.UTF_8.newDecoder()))) {
                    readEvents(input);
                }
                if (current != this) return;
                if (!complete && !truncated) { error(INTERRUPTED); return; }
                answer.finish(truncated);
                if (!answer.hasVisibleText()) {
                    error("The model returned no answer. Try a more specific question.");
                    return;
                }
                flush(true);
                send(truncated ? "incomplete" : "done", answer.text.toString());
            } catch (HttpRetryException e) { error(statusMessage(e.responseCode())); }
            catch (SocketTimeoutException e) { error("The computer took too long. Check the model and try a shorter passage."); }
            catch (JSONException | RuntimeException e) { error(BAD_REPLY); }
            catch (IOException e) {
                error(connected ? INTERRUPTED :
                        "Can't reach the computer. Reconnect USB, then restart the tutor on your computer.");
            } finally {
                if (connection != null) disconnect(connection);
                connection = null;
            }
        }

        // Read bounded SSE records including comments, split UTF-8, CRLF, and multiple data fields.
        private void readEvents(BufferedReader input) throws IOException, JSONException {
            StringBuilder line = new StringBuilder(), data = new StringBuilder();
            boolean cr = false;
            for (int total = 0; current == this; total++) {
                if (total >= 4194304 || line.length() > 131072 || data.length() > 131072)
                    throw new JSONException("Oversized stream");
                int ch = input.read();
                if ((total == 0 && ch == 0xfeff) || (cr && ch == '\n')) { cr = false; continue; }
                cr = ch == '\r';
                if (ch != -1 && ch != '\n' && !cr) { line.append((char) ch); continue; }
                if (line.length() == 0 || ch == -1) {
                    if (ch == -1 && line.length() != 0) appendField(line, data);
                    if (data.length() > 0 && record(data.toString().trim())) return;
                    data.setLength(0);
                    if (ch == -1) return;
                } else appendField(line, data);
                line.setLength(0);
            }
        }

        private void appendField(StringBuilder line, StringBuilder data) {
            if (line.indexOf("data:") != 0) return;
            if (data.length() > 0) data.append('\n');
            data.append(line, 5, line.length());
        }

        private boolean record(String data) throws JSONException {
            if (data.isEmpty()) return false;
            if ("[DONE]".equals(data)) { complete = true; return true; }
            JSONObject event = new JSONObject(data);
            if (!event.isNull("error")) throw new JSONException("Error from model");
            // A standalone, bounded planning record describes the turn and never ends it.
            if (!planSent && event.length() == 1 && data.length() <= 6000
                    && event.optJSONObject("solvealoud_plan") != null) {
                String plan = event.getJSONObject("solvealoud_plan").toString();
                if (plan != null && plan.length() <= 6000) {
                    planSent = true;
                    send("plan", plan);
                }
                return false;
            }
            JSONArray choices = event.optJSONArray("choices");
            if (choices == null || choices.length() == 0) return false; // Usage metadata.
            JSONObject first = choices.getJSONObject(0);
            JSONObject delta = first.optJSONObject("delta");
            // Only user-visible content is eligible. Never forward separate reasoning fields.
            if (delta != null && delta.opt("content") instanceof String) {
                answer.add(delta.getString("content"));
                flush(false);
            }
            if (!first.isNull("finish_reason")) {
                String reason = first.getString("finish_reason");
                if ("length".equals(reason)) { truncated = true; return true; }
                if (!"stop".equals(reason)) throw new JSONException("Incomplete response");
                complete = true;
                return true;
            }
            return false;
        }

        private void flush(boolean force) {
            int end = answer.text.length();
            if (end != 0 && Character.isHighSurrogate(answer.text.charAt(end - 1))) end--;
            long now = System.nanoTime();
            if (end <= emitted || (!force && emitted > 0 && now - lastUpdate < 32000000L)) return;
            send("delta", answer.text.substring(emitted, end));
            emitted = end;
            lastUpdate = now;
        }
    }

    /** Hold only prefixes of control tags so inequalities and other math stay readable. */
    private static final class Answer {
        private static final String OPEN = "<think>", CLOSE = "</think>";
        final StringBuilder text = new StringBuilder();
        final StringBuilder prefix = new StringBuilder();
        int hidden;

        void add(String fragment) throws JSONException {
            for (int i = 0; i < fragment.length(); i++) {
                char c = fragment.charAt(i);
                if (prefix.length() == 0 && c != '<') {
                    if (hidden == 0) text.append(c);
                } else {
                    prefix.append(c);
                    while (prefix.length() != 0) {
                        String tag = prefix.toString();
                        if (OPEN.equalsIgnoreCase(tag)) { hidden++; prefix.setLength(0); }
                        else if (CLOSE.equalsIgnoreCase(tag)) { if (hidden > 0) hidden--; prefix.setLength(0); }
                        else if (OPEN.regionMatches(true, 0, tag, 0, tag.length())
                                || CLOSE.regionMatches(true, 0, tag, 0, tag.length())) break;
                        else {
                            if (hidden == 0) text.append(prefix.charAt(0));
                            prefix.deleteCharAt(0);
                        }
                    }
                }
                if (text.length() > 49152) throw new JSONException("Oversized answer");
            }
        }

        void finish(boolean truncated) throws JSONException {
            // A length limit can bisect a hidden block, a tag or a Unicode character.
            // In that case keep only the visible text that was safe to stream.
            if (!truncated) {
                if (hidden != 0) throw new JSONException("Unclosed tag");
                text.append(prefix);
            }
            if (text.length() > 0 && Character.isHighSurrogate(text.charAt(text.length() - 1))) {
                if (!truncated) throw new JSONException("Split character");
                text.setLength(text.length() - 1);
            }
        }

        boolean hasVisibleText() {
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)
                        && !Character.isISOControl(c) && Character.getType(c) != Character.FORMAT)
                    return true;
            }
            return false;
        }
    }
}
