package study.solvealoud.quest;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognitionSupport;
import android.speech.RecognitionSupportCallback;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;

import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Main-thread, one-turn dictation and narration. The activity owns mic permission,
 * calls stop() when paused and close() when destroyed. Cancellation is silent.
 * No fallback to a cloud recognition service or network synthesis voice.
 */
public final class Voice {
    public interface Events { void event(String type, String detail); }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final Activity activity;
    private final Events events;
    private SpeechRecognizer recognizer;
    private TextToSpeech engine;
    private boolean initializing = true, ready, closed;
    private String reading;
    private String activeId;
    private int cursor;
    private long serial;
    private float rate;
    private final Map<String, int[]> queued = new HashMap<>();
    private Runnable deadline;

    public Voice(Activity activity, Events events) {
        this.activity = activity;
        this.events = events;
        try {
            // Some engines invoke the callback before their constructor returns.
            engine = new TextToSpeech(activity.getApplicationContext(),
                    result -> main.post(() -> initialized(result)));
        } catch (RuntimeException unavailable) {
            initializing = false;
        }
    }

    private void timeout(long millis, Runnable callback) {
        if (deadline != null) main.removeCallbacks(deadline);
        deadline = callback;
        if (callback != null) main.postDelayed(callback, millis);
    }

    public void listen() {
        if (closed) return;
        stop();
        try {
            if (Build.VERSION.SDK_INT < 31 || !SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)) {
                events.event("voiceError", "Local dictation needs Horizon OS v210 or later on Quest 3. You can type instead.");
                return;
            }
            // The default factory can choose cloud transcription on an online headset.
            recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(activity);
            Dictation session = new Dictation(recognizer);
            recognizer.setRecognitionListener(session);
            timeout(9000, () -> failMic("The microphone took too long to start. Try again."));
            if (Build.VERSION.SDK_INT >= 33) session.check();
            else session.begin();
        } catch (RuntimeException unavailable) {
            failMic("Local dictation could not start. Check microphone access or type your question.");
        }
    }

    private final class Dictation implements RecognitionListener {
        private final SpeechRecognizer source;
        private final Intent request = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-US")
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);

        Dictation(SpeechRecognizer source) { this.source = source; }

        @android.annotation.TargetApi(33)
        void check() {
            source.checkRecognitionSupport(request, activity.getMainExecutor(), new RecognitionSupportCallback() {
                @Override public void onSupportResult(RecognitionSupport support) {
                    if (recognizer != source) return;
                    for (String language : support.getInstalledOnDeviceLanguages()) {
                        if ("en".equalsIgnoreCase(language) || language.startsWith("en-")) {
                            begin();
                            return;
                        }
                    }
                    onError(SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE);
                }
                @Override public void onError(int code) {
                    if (code == SpeechRecognizer.ERROR_CANNOT_CHECK_SUPPORT) begin();
                    else Dictation.this.onError(code);
                }
            });
        }

        void begin() {
            if (recognizer != source) return;
            try { source.startListening(request); }
            catch (RuntimeException error) { onError(SpeechRecognizer.ERROR_CLIENT); }
        }

        @Override public void onReadyForSpeech(Bundle params) {
            if (recognizer != source) return;
            timeout(60000, () -> failMic("Dictation timed out. Try a shorter question."));
            events.event("listening", "");
        }

        private String best(Bundle result) {
            List<String> words = result == null ? null :
                    result.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            return (words == null || words.isEmpty() || words.get(0) == null) ? "" : words.get(0).trim();
        }

        @Override public void onPartialResults(Bundle result) {
            if (recognizer == source) events.event("partial", best(result));
        }

        @Override public void onResults(Bundle result) {
            if (recognizer != source) return;
            String transcript = best(result);
            if (transcript.isEmpty()) { onError(SpeechRecognizer.ERROR_NO_MATCH); return; }
            releaseMic(false);
            events.event("transcript", transcript);
        }

        @Override public void onError(int code) {
            if (recognizer != source) return;
            String message;
            switch (code) {
                case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS:
                    message = "Allow microphone access and check that the headset mic is unmuted."; break;
                case SpeechRecognizer.ERROR_RECOGNIZER_BUSY:
                case SpeechRecognizer.ERROR_AUDIO:
                    message = "The microphone may be busy. End other calls or dictation and try again."; break;
                case SpeechRecognizer.ERROR_NO_MATCH:
                case SpeechRecognizer.ERROR_SPEECH_TIMEOUT:
                    message = "I couldn't hear a question. Try again."; break;
                case SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE:
                case SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED:
                    message = "The local English speech model is unavailable. Update Horizon OS or type instead."; break;
                default:
                    message = "Local dictation stopped (" + code + "). Try again or type your question.";
            }
            releaseMic(false);
            events.event("voiceError", message);
        }

        @Override public void onBeginningOfSpeech() {}
        @Override public void onEndOfSpeech() {}
        @Override public void onRmsChanged(float level) {}
        @Override public void onBufferReceived(byte[] buffer) {}
        @Override public void onEvent(int type, Bundle extras) {}
    }

    private void failMic(String message) {
        releaseMic(true);
        events.event("voiceError", message);
    }

    private void releaseMic(boolean cancel) {
        timeout(0, null);
        SpeechRecognizer old = recognizer;
        recognizer = null; // Ignore any late callbacks from this session.
        if (old == null) return;
        if (cancel) {
            try { old.cancel(); } catch (RuntimeException ignored) {}
        }
        try { old.destroy(); } catch (RuntimeException ignored) {}
    }

    private void initialized(int status) {
        if (closed || !initializing) return;
        initializing = false;
        if (status == TextToSpeech.SUCCESS && engine != null) {
            try {
                Set<android.speech.tts.Voice> voices = engine.getVoices();
                android.speech.tts.Voice chosen = null;
                int best = Integer.MIN_VALUE;
                if (voices != null) for (android.speech.tts.Voice candidate : voices) {
                    if (candidate == null || candidate.getLocale() == null
                            || !Locale.ENGLISH.getLanguage().equals(candidate.getLocale().getLanguage())
                            || candidate.isNetworkConnectionRequired()
                            || (candidate.getFeatures() != null &&
                                candidate.getFeatures().contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED)))
                        continue;
                    int score = (Locale.US.equals(candidate.getLocale()) ? 1000 : 0)
                            + candidate.getQuality() - candidate.getLatency() / 2;
                    if (score > best) { chosen = candidate; best = score; }
                }
                ready = chosen != null && engine.setVoice(chosen) == TextToSpeech.SUCCESS
                        && engine.setOnUtteranceProgressListener(progress) == TextToSpeech.SUCCESS;
            } catch (RuntimeException unavailable) { ready = false; }
        }
        if (reading != null) startReading();
    }

    public void speak(String text, float speed) {
        if (closed) return;
        stop();
        if (text == null || text.trim().isEmpty()) { events.event("speechEnd", ""); return; }
        reading = text;
        cursor = 0;
        rate = Float.isFinite(speed) ? Math.min(2f, Math.max(0.5f, speed)) : 1f;
        if (initializing) {
            timeout(3500, this::fallback);
        } else startReading();
    }

    private void startReading() {
        try {
            if (ready && engine.setSpeechRate(rate) == TextToSpeech.SUCCESS) {
                timeout(6000, this::fallback);
                fillQueue();
                return;
            }
        } catch (RuntimeException unavailable) { /* Use the bundled voice. */ }
        fallback();
    }

    private void fallback() {
        stop();
        events.event("ttsUnavailable", "No local English system voice is available.");
    }

    // Use offsets into the original UTF-16 string so WebView can highlight it directly.
    static int phraseEnd(String text, int start) {
        int end = Math.min(start + 240, text.length()), space = -1;
        for (int i = start; i < end; i++) {
            char c = text.charAt(i);
            if (c == '\n') return i;
            if (Character.isWhitespace(c)) space = i;
            if (".!?;".indexOf(c) >= 0 && (i + 1 == text.length() || Character.isWhitespace(text.charAt(i + 1))))
                return i + 1;
        }
        if (end == text.length()) return end;
        if (space > start) return space;
        return Character.isHighSurrogate(text.charAt(end - 1)) ? end - 1 : end;
    }

    // Prepare just one phrase ahead. A book should not enqueue thousands of utterances.
    private void fillQueue() {
        while (queued.size() < 2) {
            while (cursor < reading.length() && Character.isWhitespace(reading.charAt(cursor))) cursor++;
            if (cursor == reading.length()) {
                if (queued.isEmpty()) {
                    timeout(0, null);
                    reading = null;
                    events.event("speechEnd", "");
                }
                return;
            }
            int start = cursor;
            cursor = phraseEnd(reading, start);
            String id = Long.toString(++serial);
            queued.put(id, new int[] {start, cursor});
            try {
                if (engine.speak(reading.substring(start, cursor), TextToSpeech.QUEUE_ADD,
                        null, id) == TextToSpeech.SUCCESS) continue;
            } catch (RuntimeException unavailable) { /* Handle below. */ }
            synthesisError(id);
            return;
        }
    }

    private void synthesisError(String id) {
        int[] range = queued.get(id);
        if (range == null) return;
        if (reading.substring(0, range[0]).trim().isEmpty()) { fallback(); return; }
        stop();
        events.event("speechError", "Narration was interrupted. Try reading this passage again.");
    }

    private void highlight(String id, int from, int to) {
        int[] span = queued.get(id);
        if (span == null) return;
        int start = span[0] + from, end = to < 0 ? span[1] : span[0] + to;
        if (start < span[0] || end > span[1] || end <= start) return;
        if (!id.equals(activeId)) {
            activeId = id;
            timeout(15000 + (long)((span[1] - span[0]) * 350 / rate), () -> synthesisError(id));
        }
        events.event("speaking", "{\"start\":" + start + ",\"end\":" + end + "}");
    }

    private final UtteranceProgressListener progress = new UtteranceProgressListener() {
        @Override public void onStart(String id) { main.post(() -> highlight(id, 0, -1)); }
        @Override public void onRangeStart(String id, int start, int end, int frame) {
            main.post(() -> highlight(id, start, end));
        }
        @Override public void onDone(String id) {
            main.post(() -> {
                if (queued.remove(id) == null) return;
                fillQueue();
                if (!queued.isEmpty() && !queued.containsKey(activeId)) {
                    String next = queued.keySet().iterator().next();
                    timeout(6000, () -> synthesisError(next));
                }
            });
        }
        @Override public void onStop(String id, boolean interrupted) { main.post(() -> synthesisError(id)); }
        @Override public void onError(String id) { main.post(() -> synthesisError(id)); }
    };

    public void stop() {
        releaseMic(true);
        reading = null;
        activeId = null;
        if (queued.isEmpty()) return;
        queued.clear();
        try { engine.stop(); } catch (RuntimeException ignored) {}
    }

    public void close() {
        if (closed) return;
        closed = true;
        stop();
        if (engine != null) {
            try { engine.shutdown(); } catch (RuntimeException ignored) {}
            engine = null;
        }
    }
}
