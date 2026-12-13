"""Playwright reader -> simulated Quest transport -> real PC bridge and SQLite -> local SSE fixture.

Run python3 tests/integration_test.py after restoring the app assets. The only
substitutes are the Android adapter and the language model. All listeners bind
to ephemeral loopback ports and the reading lives in a temporary test archive.
"""
from contextlib import ExitStack, contextmanager
from functools import partial
import http.client
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import harness
import answer_review

TITLE = "Practice motion notebook"
FIRST = "Speed is the distance traveled per unit of time.\n\nv = d / t"
SECOND = "A cyclist travels 36 meters in 9 seconds. Find the average speed."
EXPLANATION = ["Divide distance ", "by elapsed time. ", "$36 ÷ 9 = 4$ m/s [p. 2]"]
PRACTICE = ["What distance ", "would the cyclist travel in 5 seconds?"]
RECOVER = "Explain the role of electrons in an atom."
EMPTY = "Explain photosynthesis."


class Assets(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != harness.ROUTE or self.headers.get("Authorization") != self.server.expected:
            self.send_error(403)
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(request)
        instruction = request["messages"][0]["content"]
        parts = PRACTICE if harness.GUIDANCE["quiz"] in instruction else EXPLANATION
        more = harness.GUIDANCE["continue"] in instruction
        student = request["messages"][1]["content"].rpartition("Student request:")[2].strip()
        cut = student.startswith("Find the directional derivative")
        if instruction == answer_review.REVIEW_PROMPT:
            cut = False
            assert request['json_schema'] == answer_review.SCHEMA
            parts = [json.dumps({'status':'agree','detail':'The units are consistent.'})]
        elif cut:
            parts = ["Start by computing the gradient."]
        elif more:
            parts = ["Now take its dot product with the unit direction."]
        elif student == RECOVER:
            parts = ["FINAL:"] if request["max_tokens"] == 2048 else ["Electrons carry negative charge."]
        elif student == EMPTY:
            parts = []
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if request["chat_template_kwargs"]["enable_thinking"]:
            self.wfile.write(b'data: {"choices":[{"delta":{"reasoning_content":"private fixture"}}]}\n\n')
        for text in parts:
            packet = {"choices": [{"delta": {"content": text}}]}
            self.wfile.write(("data: " + json.dumps(packet, ensure_ascii=False) + "\n\n").encode())
            self.wfile.flush()
        if cut:
            self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n')
        else:
            self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n')
        self.wfile.write(b"data: [DONE]\n\n")


@contextmanager
def serving(handler):
    with ThreadingHTTPServer((harness.HOST, 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


class Quest:
    """Mirror Notebook and Computer request shapes. Forward each SSE delta separately."""
    def __init__(self, port, timeout=5, *, legacy=False):
        self.port = port
        self.timeout = timeout
        self.reader = "lumen" if legacy else "solvealoud"
        self.open_streams = {}
        self.statuses = []
        self.tasks = []

    def close(self):
        for connection, response in self.open_streams.values():
            response.close()
            connection.close()
        self.open_streams.clear()

    def start(self, q):
        if q["op"] == "sync":
            path, body = "/v1/reading", q["book"]
        else:
            assert q["op"] == "ask"
            self.tasks.append((q["task"], q["readingId"], q["page"]))
            question = q["question"]
            if self.reader == "lumen":
                # Also exercise the previous signed client's wire contract when
                # only current app assets are available in a fresh checkout.
                question = question.replace("[[SOLVEALOUD_REQUEST]]", "[[LUMEN_REQUEST]]", 1)
                assert "[[LUMEN_REQUEST]]" in question
            else:
                assert "[[SOLVEALOUD_REQUEST]]" in question
            path = harness.ROUTE
            body = {"model": harness.MODEL, "stream": True,
                    "messages": [{"role": "system", "content": q["system"]},
                                 {"role": "user", "content": question}],
                    self.reader: {"id": q["readingId"], "page": q["page"], "task": q["task"]}}
        conn = http.client.HTTPConnection(harness.HOST, self.port, timeout=self.timeout)
        try:
            conn.request("POST", path, json.dumps(body).encode(),
                         {"Authorization": "Bearer " + q["pair"], "Content-Type": "application/json"})
            reply = conn.getresponse()
            self.statuses.append(reply.status)
            if reply.status != 200 or q["op"] == "sync":
                return {"ok": reply.status == 200, "text": json.loads(reply.read())["text"]}
            assert reply.getheader("Content-Type") == "text/event-stream"
            self.open_streams[q["id"]] = conn, reply
            return {"ok": True}
        finally:
            if q["id"] not in self.open_streams:
                conn.close()

    def delta(self, ticket):
        connection, response = self.open_streams[ticket]
        for line in response:
            if not line.startswith(b"data: "):
                continue
            if line.strip() == b"data: [DONE]":
                # Read through EOF before allowing the next request.
                response.read()
                connection.close()
                del self.open_streams[ticket]
                return None
            event = json.loads(line[6:])
            assert "error" not in event, "Inference stream returned an error"
            if "solvealoud_plan" in event or "lumen_plan" in event:
                assert set(event) == {self.reader + "_plan"}
                return {"plan":event[self.reader + "_plan"]}
            if not event.get("choices"):
                continue  # Usage metadata
            choice = event["choices"][0]
            if choice.get("finish_reason") == "length":
                response.read()
                connection.close()
                del self.open_streams[ticket]
                return {"incomplete":True}
            assert choice.get("finish_reason") in (None, "stop"), "Incomplete model response"
            text = (choice.get("delta") or {}).get("content")
            if isinstance(text, str) and text:
                return text
        raise AssertionError("Stream closed without [DONE]")


ADAPTER = """
window.events = [];
window.Quest = {async command(raw) {
  const q = JSON.parse(raw);
  if (q.op === 'listen') {
    onQuest('listening', '');
    onQuest('transcript', 'Why divide distance by time?');
    return;
  }
  if (q.op === 'speak') {
    window.spokenReply = q.text;
    return;
  }
  if (q.op !== 'sync' && q.op !== 'ask') return;
  const emit = (type, text) => {
    onQuest(type, JSON.stringify({id:q.id, text}));
    events.push({type, text, rendered:document.querySelector('#thread .msg:last-child .reply')?.innerText});
  };
  const reply = await beginRequest(q);
  if (q.op === 'sync') return emit(reply.ok ? 'synced' : 'syncError', reply.text);
  if (!reply.ok) return emit('aiError', reply.text);
  let text = '';
  for (;;) {
    const part = await nextDelta(q.id);
    if (part === null) return emit('done', text);
    if (part.plan) {emit('plan', JSON.stringify(part.plan));continue;}
    if (part.incomplete) return emit('incomplete',text);
    text += part;
    emit('delta', part);
  }
}};
"""


def run(*, legacy=False):
    code = str(10**11 + secrets.randbelow(9 * 10**11))
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {"SOLVEALOUD_HOME": folder}))
        assets = stack.enter_context(serving(partial(Assets, directory=ROOT / "app/src/main/assets")))
        model = stack.enter_context(serving(Model))
        engine_key = secrets.token_hex(24)
        model.expected, model.requests = "Bearer " + engine_key, []
        bridge = harness.start_bridge(code, port=0, engine=model.server_port, engine_key=engine_key)
        stack.callback(bridge.shutdown)
        quest = Quest(bridge.server_port, legacy=legacy)
        stack.callback(quest.close)
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": 1200, "height": 800})
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.expose_function("beginRequest", quest.start)
        page.expose_function("nextDelta", quest.delta)
        page.add_init_script(ADAPTER)
        page.goto("http://127.0.0.1:%d/" % assets.server_port)
        page.wait_for_selector("#text h1")

        def click(name):
            page.click("#" + name)

        def until(expression):
            # wait_for_function evaluates strings through eval, blocked by app CSP.
            for _ in range(120):
                if errors:
                    raise AssertionError(errors)
                if page.evaluate(expression):
                    return
                page.wait_for_timeout(50)
            raise AssertionError((expression, errors, quest.statuses))

        def pair(value):
            click("mode")
            page.fill("#pair", value)
            click("apply")

        def ask(task, parts):
            # The cyclist exercise and spoken follow-up are quantitative.
            reviewed = task in ('verify', 'explain', 'ask')
            if reviewed:
                parts = ['Qwen’s second pass agreed. No formal check.\n\n' + ''.join(parts)
                         + '\n\nCross-check: The units are consistent.']
            page.evaluate("events.length = 0")
            if task in ("guide", "verify", "translate"):
                click("more")
                if task == "translate":
                    page.fill("#lang", "Spanish")
            click("mic" if task == "ask" else task)
            until("events.some(e => e.type === 'done')")
            trace = page.evaluate("events.filter(e => ['delta','done'].includes(e.type))")
            assert [e["type"] for e in trace] == ["delta"] * len(parts) + ["done"]
            assert [e["text"] for e in trace[:-1]] == parts
            if not reviewed:
                assert trace[0]["rendered"].strip() == parts[0].strip()
            assert trace[-1]["text"] == "".join(parts)
            assert page.evaluate("doc.chat.at(-1).a") == "".join(parts)
            assert quest.tasks[-1] == (task, key, 2)
            request = model.requests[-2 if reviewed else -1]
            assert request["stream"] and request["model"] == harness.MODEL
            assert harness.GUIDANCE[task] in request["messages"][0]["content"]
            prompt = request["messages"][1]["content"]
            assert "[p. 2]" in prompt and SECOND in prompt
            if task == "translate":
                assert FIRST not in prompt and "Spanish" in prompt
            else:
                assert "[p. 1]" in prompt and FIRST in prompt
            return prompt

        click("add")
        page.fill("#name", TITLE)
        page.fill("#paste", FIRST)
        click("savePaste")
        until("doc.title === " + json.dumps(TITLE))
        key = page.evaluate("doc.id")
        pair("0" * 12)
        until("events.some(e => e.type === 'syncError')")
        assert quest.statuses == [401] and not harness.load(key)
        pair(code)
        until("syncState === 'online'")
        assert harness.load(key) == [FIRST]

        click("add")
        page.check("#append")
        page.fill("#paste", SECOND)
        click("savePaste")
        until("doc.index === 1 && syncState === 'online'")
        assert harness.load(key) == [FIRST, SECOND]
        click("more")
        click("plan")
        page.select_option("#planLevel", "auto")
        click("planSave")
        page.wait_for_selector("#modal", state="hidden")
        prior = ask("explain", EXPLANATION)
        assert "Define unfamiliar terms" not in prior
        page.locator(".feedback .stuck").last.click()
        following = ask("explain", EXPLANATION)
        assert "Define unfamiliar terms" in following
        assert "".join(EXPLANATION) in following
        ask("quiz", PRACTICE)
        assert "Why divide distance by time?" in ask("ask", EXPLANATION)
        assert "Divide distance" in page.evaluate("window.spokenReply")
        click("talkstop")
        ask("summary", EXPLANATION)
        ask("guide", EXPLANATION)
        page.fill("#question", "I calculated 5 m/s. Check my arithmetic.")
        assert "5 m/s" in ask("verify", EXPLANATION)
        assert model.requests[-2]["chat_template_kwargs"]["enable_thinking"]
        ask("translate", EXPLANATION)
        assert len(model.requests) == 12 and not quest.open_streams

        click("more")
        click("cards")
        page.wait_for_selector(".fc")
        before = page.evaluate("cardStats().due")
        assert before >= 2
        click("fc-reveal")
        assert page.inner_text(".fc-answer").strip()
        click("fc-good")
        assert page.evaluate("cardStats().due") == before - 1
        click("close")
        assert len(model.requests) == 12 and harness.load(key) == [FIRST, SECOND]

        # Simple calculations must stay on the headset even when paired.
        start_count = len(quest.tasks)
        page.fill("#question", "What is 18 divided by 24?")
        click("send")
        until("doc.chat.at(-1).label === 'Calculator · on device'")
        assert '3/4' in page.locator('.reply').last.inner_text()
        assert len(quest.tasks) == start_count and len(model.requests) == 12

        # Make both attempts hit a length stop, then resume through the real bridge.
        page.fill("#question", "Find the directional derivative of f(x,y)=xy at (2,1) toward (5,5).")
        click("send")
        until("doc.chat.at(-1).partial === true")
        assert model.requests[-2]["max_tokens"] == 4096
        assert model.requests[-1]["max_tokens"] == 6144
        assert model.requests[-2]["messages"][1] == model.requests[-1]["messages"][1]
        assert "∇f" in model.requests[-1]["messages"][0]["content"]
        page.locator(".mathPlan summary").last.click()
        assert "Calculus III" in page.locator(".mathPlan").last.inner_text()
        assert "∇f" in page.locator(".mathNotes").last.inner_text()
        assert "computing the gradient" in page.locator(".reply").last.inner_text()
        click("prev")
        page.get_by_role("button",name="Continue answer",exact=True).click()
        until("doc.chat.at(-1).a.includes('dot product')")
        assert model.requests[-1]["messages"][0]["content"] == answer_review.REVIEW_PROMPT
        assert model.requests[-2]["max_tokens"] >= 6144
        assert quest.tasks[-1] == ("continue",key,2)
        assert "Find the directional derivative" in model.requests[-1]["messages"][1]["content"]
        assert "computing the gradient" in model.requests[-1]["messages"][1]["content"]
        assert page.evaluate("doc.chat.at(-2).continued===true && doc.index===1")
        assert len(model.requests) == 16 and not quest.open_streams

        # One complete, reviewed replacement should appear as one answer.
        page.evaluate("events.length = 0")
        page.fill("#question", RECOVER)
        click("send")
        until("events.some(e => e.type === 'done')")
        recovered = page.evaluate("doc.chat.at(-1)")
        assert recovered["q"] == RECOVER and not recovered.get("partial")
        assert recovered["a"].count("Electrons carry negative charge.") == 1
        assert "second pass agreed" in recovered["a"] and "FINAL:" not in recovered["a"]
        assert len(model.requests) == 19 and not quest.open_streams

        # Two empty streams must leave a readable message and a working action.
        page.evaluate("events.length = 0")
        page.fill("#question", EMPTY)
        click("send")
        until("events.some(e => e.type === 'incomplete')")
        assert page.evaluate("doc.chat.at(-1).partial === true")
        assert "automatic retry" in page.locator(".reply").last.inner_text()
        assert page.get_by_role("button", name="Continue answer", exact=True).is_visible()
        assert len(model.requests) == 21 and not quest.open_streams
        click("library")
        page.fill("#find", TITLE)
        page.get_by_label("Delete reading").click()
        click("yes")
        until("events.some(e => e.type === 'synced' && e.text === 'Computer copy removed.')")
        assert not harness.load(key)
        assert all(code == 200 for code in quest.statuses[1:])
        assert not errors, errors
        print(f"Passed {quest.reader} reader, pairing rejection, SQLite sync, page retrieval, SSE, adaptive feedback, quiz, voice events, summary, guide, verification, translation, cards, on-device arithmetic, formula notes, automatic retry, empty replies, continuation and deletion.")


if __name__ == "__main__":
    run()
    run(legacy=True)
