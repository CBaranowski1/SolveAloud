"""Host-side mock for Computer.java and Notebook.java, no model or real headset needed.

Use a JDK with javac (or --ecj PATH) and an Android org.json jar, e.g.
com.vaadin.external.google:android-json:0.0.20131108.vaadin1.
Run python3 tests/computer_smoke.py PATH_TO_ANDROID_JSON_JAR with port 18931 free.
This test never contacts a remote host or sends real reading material.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'OBLITERATUS/Qwen4-35B-A3B-OBLITERATED'
SEEN = []
ERRORS = []
STUB = """
package android.app;
import java.util.concurrent.*;
public class Activity {
    public final Thread main = Thread.currentThread();
    public final BlockingQueue<Runnable> queue = new LinkedBlockingQueue<>();
    public void runOnUiThread(Runnable r) {
        if (Thread.currentThread() == main) r.run(); else queue.add(r);
    }
}
"""
HARNESS = r"""
package study.solvealoud.quest;
import android.app.Activity;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;
class Voice { public interface Events { void event(String type, String detail); } }
public class MockTurn {
    static final Activity ui = new Activity();
    static final String code = "012345678901";
    static boolean done;
    static String slot;
    static final StringBuilder text = new StringBuilder();
    static final Computer model = new Computer(ui, (type, data) -> {
        try {
            JSONObject json = new JSONObject(data);
            String value = json.getString("text");
            if (ui.main != Thread.currentThread() || !slot.equals(json.getString("id"))
                || value.contains("HIDDEN") || done) throw new AssertionError(data);
            if (type.equals("plan")) {
                if (text.length() != 0 || !slot.equals("planning")) throw new AssertionError("Unexpected plan");
                new JSONObject(value);
            } else if (type.equals("delta")) text.append(value);
            else {
                done = true;
                if ((type.equals("done") || type.equals("incomplete")) && !text.toString().equals(value))
                    throw new AssertionError("Deltas: " + text);
            }
            System.out.println(type + " " + data);
        } catch (Exception e) { throw new AssertionError(e); }
    });
    static void ask(String name, String key, String question) throws Exception {
        done = false;
        slot = name;
        text.setLength(0);
        if (name.equals("verify") || name.equals("summary") || name.equals("continue"))
            model.ask(name, key, "Study \u03b2", question, "bayes", 2, name);
        else model.ask(name, key, "Study \u03b2", question);
        while (!done) {
            Runnable next = ui.queue.poll(4, TimeUnit.SECONDS);
            if (next == null) throw new AssertionError("Timeout waiting for " + name);
            next.run();
        }
    }
    static void testNotebook() throws Exception {
        final int[] count = {0};
        Notebook notebook = new Notebook(ui, (kind, data) -> {
            if (ui.main != Thread.currentThread()) throw new AssertionError("Not the UI thread");
            count[0]++;
            System.out.println(kind + " " + data);
        });
        try {
            String book = "{ \"id\":\"book\", \"title\":\"Δ\", \"pages\":[\"β 🧠\",\"Page two\"] }";
            notebook.sync("bookCode", "01234567890\uff11", book);
            notebook.sync("bookExtra", code, book.replace("{ ", "{ \"chat\":[], "));
            notebook.sync("bookFalse", code, "{\"id\":\"book\",\"deleted\":false}");
            notebook.sync("bookLarge", code, new String(new char[8400000]).replace('\0', 'β'));
            notebook.sync("bookSave", code, book);
            notebook.sync("bookDelete", code, "{\"id\":\"book\",\"deleted\":true}");
            notebook.sync("bookAuth", code, book.replace("book", "auth"));
            notebook.sync("bookRedirect", code, book.replace("book", "redirect"));
            notebook.sync("bookNoReceipt", code, book.replace("book", "missing"));
            while (count[0] < 9) {
                Runnable next = ui.queue.poll(6, TimeUnit.SECONDS);
                if (next == null) throw new AssertionError("Timeout waiting for notebook");
                next.run();
            }
        } finally { notebook.close(); }
    }
    public static void main(String[] unused) throws Exception {
        try {
            ask("badCode", "01234567890\uff11", "Should never reach server");
            ask("big", code, new String(new char[100001]).replace('\0', 'X'));
            for (String key : new String[]{"normal","finished","auth","redirect","missing","bad","length","empty","overflow",
                    "lengthOpen","lengthTag","lengthEmpty","lengthSpace","lengthHidden","filtered","lengthError",
                    "continue","planning","lengthSplit"})
                ask(key, code, key);
            slot = "cancel";
            done = false;
            model.ask("cancel", code, "Study \u03b2", "cancel");
            if (ui.queue.poll(4, TimeUnit.SECONDS) == null) throw new AssertionError("Expected initial delta");
            model.cancel();
            ask("after", code, "after");
            ask("verify", code, "verify");
            ask("summary", code, "summary");
            Thread.sleep(500);
            for (Runnable next; (next = ui.queue.poll()) != null;) next.run();
            testNotebook();
        } finally { model.close(); }
    }
}
"""


def frame(text, finish=None):
    choice = {'delta': {'reasoning_content': 'HIDDEN', 'content': text}, 'finish_reason': finish}
    return 'data: ' + json.dumps({'choices': [choice]}, ensure_ascii=False) + '\r\n\r\n'


PLAN = {'level': 'Advanced', 'limit': 6144, 'topics': ['Calculus III / flux'], 'formulas': ['example']}


def packet(payload):
    return 'data: ' + json.dumps(payload) + '\n\n'


class Server(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            assert self.headers['Authorization'] == 'Bearer 012345678901'
            wire = self.rfile.read(int(self.headers['Content-Length']))
            req = json.loads(wire)
            if self.path == '/v1/reading':
                assert self.headers['Accept'] == 'application/json'
                if req.get('deleted'):
                    assert req == {'id': 'book', 'deleted': True}
                    SEEN.append('delete')
                else:
                    mode = req['id']
                    SEEN.append('save-' + mode)
                    assert wire == ('{ "id":"' + mode + '", "title":"Δ", "pages":["β 🧠","Page two"] }').encode()
                status = {'redirect': 307, 'auth': 401}.get(req['id'], 200)
                self.send_response(status)
                if status == 307:
                    self.send_header('Location', '/forbidden')
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                if status == 200 and req['id'] != 'missing':
                    receipt = 'Deleted.' if req.get('deleted') else 'Saved on computer.'
                    self.wfile.write(json.dumps({'text': receipt}).encode())
                return
            assert self.path == '/v1/chat/completions'
            assert self.headers['Accept'] == 'text/event-stream'
            assert req['stream'] is True and req['model'] == MODEL
            assert req['chat_template_kwargs']['enable_thinking'] is False
            assert req['messages'][0] == {'role': 'system', 'content': 'Study β'}
            assert req['messages'][1]['role'] == 'user'
            mode = req['messages'][1]['content']
            assert 'max_tokens' not in req and 'max_completion_tokens' not in req
            if mode in ('verify', 'summary', 'continue'):
                assert req['solvealoud'] == {'id': 'bayes', 'page': 2, 'task': mode}
            else:
                assert 'solvealoud' not in req
            SEEN.append(mode)
            self.send_response({'auth': 401, 'redirect': 307}.get(mode, 200))
            self.send_header('Content-Type', 'text/event-stream')
            if mode == 'redirect':
                self.send_header('Location', '/forbidden')
            self.end_headers()
            if mode in ('auth', 'redirect'):
                return
            if mode == 'normal':
                data = '\ufeff: keepalive\r\n\r\ndata: {"choices":\r\ndata: []}\r\n\r\n'
                for token in ('<th', 'ink>HIDDEN', '</thi', 'nk>', 'A <', ' B\n', 'β 🧠', '<THINK>', 'HIDDEN', '</think>', ' → x'):
                    data += frame(token)
                data += 'data: [DONE]\n\n'
                for byte in data.encode():
                    self.wfile.write(bytes([byte]))
                return
            if mode == 'cancel':
                self.wfile.write(frame('start').encode())
                time.sleep(.25)
                self.wfile.write(frame('late', 'stop').encode())
                return
            if mode == 'planning':
                data = (packet({'solvealoud_plan': {'level': 'x' * 6100}})
                        + packet({'solvealoud_plan': {'level': 'HIDDEN'}, 'choices': []})
                        + packet({'solvealoud_plan': PLAN})
                        + packet({'solvealoud_plan': {'level': 'HIDDEN'}})
                        + frame('Visible ') + frame('answer.', 'stop'))
                self.wfile.write(data.encode())
                return
            data = {
                'missing': frame('unfinished'),
                'bad': 'data: {broken\n\n',
                'length': frame('A < B: <th') + frame('ink>HIDDEN</thi') + frame('nk>β 🧠', 'length'),
                'lengthOpen': frame('Visible') + frame('<think>HIDDEN', 'length'),
                'lengthTag': frame('Visible<th', 'length'),
                'lengthEmpty': frame(None, 'length'),
                'lengthSpace': frame(' \n\t\u00a0\u200b', 'length'),
                'lengthHidden': frame('<think>HIDDEN</think>', 'length'),
                'filtered': frame('Unfinished', 'content_filter'),
                'lengthError': frame('Unfinished') + packet({'error': 'failed', 'choices': [{'finish_reason': 'length'}]}),
                'lengthSplit': packet({'choices': [{'delta': {'content': 'Visible\ud83e'}, 'finish_reason': 'length'}]}),
                'empty': frame('<think>HIDDEN</think>', 'stop'),
                'overflow': 'data: ' + 'x' * 140000 + '\n\n',
            }.get(mode, frame('ok', 'stop'))
            self.wfile.write(data.encode())
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            ERRORS.append(repr(exc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('json_jar')
    parser.add_argument('--ecj')
    args = parser.parse_args()
    compiler = ['java', '-jar', args.ecj, '-8', '-proc:none'] if args.ecj else ['javac']
    source = ROOT / 'app/src/main/java/study/solvealoud/quest'
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / 'Activity.java').write_text(STUB, encoding='utf-8')
        (base / 'MockTurn.java').write_text(HARNESS, encoding='utf-8')
        subprocess.run(compiler + ['-encoding', 'UTF-8', '-cp', args.json_jar, '-d', tmp,
                                    str(source / 'Computer.java'), str(source / 'Notebook.java'),
                                    str(base / 'Activity.java'), str(base / 'MockTurn.java')], check=True)
        with ThreadingHTTPServer(('127.0.0.1', 18931), Server) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                from os import pathsep
                result = subprocess.run(['java', '-cp', tmp + pathsep + args.json_jar, 'study.solvealoud.quest.MockTurn'],
                                        stdout=subprocess.PIPE, encoding='utf-8', timeout=30, check=True)
            finally:
                server.shutdown()
    assert not ERRORS, ERRORS
    assert SEEN == ['normal', 'finished', 'auth', 'redirect', 'missing', 'bad', 'length', 'empty',
                    'overflow', 'lengthOpen', 'lengthTag', 'lengthEmpty', 'lengthSpace', 'lengthHidden',
                    'filtered', 'lengthError', 'continue', 'planning', 'lengthSplit',
                    'cancel', 'after', 'verify', 'summary', 'save-book', 'delete',
                    'save-auth', 'save-redirect', 'save-missing'], SEEN
    terminal = {}
    plans = []
    for line in result.stdout.splitlines():
        kind, data = line.split(' ', 1)
        record = json.loads(data)
        if kind == 'plan':
            plans.append((record['id'], json.loads(record['text'])))
        elif kind != 'delta':
            terminal[record['id']] = (kind, record['text'])
    assert terminal['normal'] == ('done', 'A < B\nβ 🧠 → x'), terminal
    assert terminal['finished'] == terminal['after'] == ('done', 'ok')
    assert 'pairing' in terminal['auth'][1].lower()
    assert 'redirect' in terminal['redirect'][1].lower()
    assert 'cancel' not in terminal
    assert terminal['length'] == ('incomplete', 'A < B: β 🧠')
    for mode in ('lengthOpen', 'lengthTag', 'lengthSplit'):
        assert terminal[mode] == ('incomplete', 'Visible'), mode
    assert plans == [('planning', PLAN)]
    assert terminal['planning'] == ('done', 'Visible answer.')
    for mode in ('badCode', 'big', 'auth', 'redirect', 'missing', 'bad', 'empty', 'overflow',
                 'lengthEmpty', 'lengthSpace', 'lengthHidden', 'filtered', 'lengthError'):
        assert terminal[mode][0] == 'aiError', mode
    assert terminal['verify'] == terminal['summary'] == terminal['continue'] == ('done', 'ok')
    assert terminal['bookSave'] == ('synced', 'Saved on computer.')
    assert terminal['bookDelete'] == ('synced', 'Deleted.')
    assert '16 MiB' in terminal['bookLarge'][1]
    for mode in ('bookCode', 'bookExtra', 'bookFalse', 'bookLarge', 'bookAuth', 'bookRedirect', 'bookNoReceipt'):
        assert terminal[mode][0] == 'syncError', mode
    print('Passed 25 computer-mode checks and 9 ordered notebook checks.')


if __name__ == '__main__':
    main()
