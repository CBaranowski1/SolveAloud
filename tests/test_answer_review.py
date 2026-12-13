"""Exercise the normal Quest route including trusted checks and model fallback."""
from contextlib import ExitStack
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import answer_review as review
import harness
import lean_check
import sympy_check


def wire(*parts, finish='stop'):
    def packet(content):
        return b'data: '+json.dumps({'choices':[content]}).encode()+b'\r\n\r\n'
    return (b': comment\r\n\r\n' + packet({'delta':{'reasoning_content':'hidden'}})
            + b''.join(packet({'delta':{'content':p}}) for p in parts)
            + packet({'delta':{},'finish_reason':finish}) + b'data: [DONE]\r\n\r\n')


class Reviewer(unittest.TestCase):
    def test_timing_notification_does_not_receive_content_or_reasoning(self):
        ticks = []
        answer = review.collect(BytesIO(wire(' ', 'first', ' ', 'second')), lambda: None,
                                on_text=lambda: ticks.append(True))
        self.assertEqual(answer, ('first second', False))
        self.assertEqual(ticks, [True, True])

    def test_only_visible_content(self):
        response = wire('<thi','nk>hidden</thi','nk>visible ','<analysis>hidden</analysis>answer')
        self.assertEqual(review.collect(BytesIO(response),lambda:None),('visible answer',False))
        for broken in (wire('<think>hidden'),wire('4',finish=None),wire('4<think>hidden'), wire('unbalanced</think>no'),
                       wire('bad',finish='tool_calls'), wire('bad')[:-18],
                       wire('a'*45001), wire('🚲'*23000), b'data: {"error":true}\n',
                       b'data: .....',wire('<|im_start|>assistant')):
            with self.subTest(prefix=broken[:45]),self.assertRaises(ValueError):
                review.collect(BytesIO(broken),lambda:None)

    def test_implicit_reasoning_tag_is_never_exposed(self):
        self.assertEqual(review.visible('hidden</think>answer',True), 'answer')
        self.assertEqual(review.visible('<think>hidden</think>answer',True),'answer')
        self.assertEqual(review.visible('answer',True,True),'answer')
        for text in ('hidden','<think>hidden','hidden</think>','hidden<think>more</think>answer'):
            with self.assertRaises(ValueError):
                review.visible(text,True)

    def test_no_review_of_summaries_or_ambiguous_formal_input(self):
        for task in ('summary','quiz','guide','translate'):
            self.assertIsNone(review.select(task,'Solve x=4','','',{'topics':['math']}))
        for task in ('ask','explain'):
            self.assertIsNone(review.select(task,'Explain this page step by step.','','One story.',{'topics':[]}))
        def select(q):
            return harness._prepare_turn({'messages':[{'content':q}]})[2]
        self.assertEqual(select('Solve x=4').tools,(sympy_check,))
        q = '[[SOLVEALOUD_REQUEST]]Selected passage:\nDifferentiate x^3\nTeaching preference: patient\nStudent request:\nExplain this selected passage in plain language. Include any assumptions.'
        self.assertEqual(select(q).problem,'Differentiate x^3')
        self.assertFalse(select('[[SOLVEALOUD_REQUEST]]'+q).tools)
        self.assertFalse(select(q+'Student request: Solve x=4').tools)

    def test_no_certification_of_student_answers_as_problems(self):
        prior = 'Student: Solve 2*x=8. Tutor: What do you think?'
        for value in ('42', '1/5', 'Verify x=4', 'Check this solution and correct any errors. 42'):
            with self.subTest(value=value):
                self.assertFalse(review.select('verify',value,'','',{'topics':[]},prior=prior).tools)
        self.assertIsNone(review.select('ask','42','','',{'topics':[]}))
        self.assertEqual(review.select('ask','Compute 2/5','','',{'topics':[]},prior=prior).tools,(sympy_check,))

    def test_specific_result_guidance_and_continuation(self):
        def preflight(q):
            return review.select('ask',q,'','',{'topics':[]})
        self.assertNotIn('true or false',preflight('Differentiate x^3').guidance)
        self.assertIn('real roots',preflight('Solve x^2=9').guidance)
        self.assertIn('true or false',preflight('For all integers n, n^3-n is divisible by 6').guidance)
        previous = 'Original problem: Differentiate x^3\nLast visible steps of the incomplete answer:\nUse the power rule.'
        item = review.select('continue','Continue the previous answer.','','',{'topics':[]},prior=previous)
        self.assertEqual(item.tools,(sympy_check,))
        self.assertIsNone(preflight('Discuss the real-world consequences of this choice.'))

    def test_formal_conflict_fails_closed(self):
        with patch.object(sympy_check,'check',return_value={'status':'verified'}), \
                patch.object(lean_check,'check',return_value={'status':'contradicted'}):
            self.assertIn('checks disagree',review.decide(
                review.Review('p',(sympy_check,lean_check)), 'do not expose',None))

    def test_bad_review_is_never_certified(self):
        for result in ('', '{"status":"verified","detail":"ok"}', '[]', 'null',
                       '{"status":"agree","detail":"<think>hidden</think>"}',
                       '{"status":"agree","detail":" "}', '{"status":"agree","detail":"ok","extra":1}'):
            with self.subTest(result=result):
                message = review.decide(review.Review('p',()),'draft',lambda:result)
                self.assertTrue(message.startswith('Unverified.'))
                self.assertNotIn('hidden',message)


class Engine(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path != harness.ROUTE or self.headers.get('Authorization') != self.server.expected:
            self.send_error(401)
            return
        self.server.calls.append(body)
        if not self.server.replies:
            self.send_error(503)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.server.replies.pop(0))


class Transport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.dict(os.environ, {'SOLVEALOUD_HOME':folder}))
        cls.model = stack.enter_context(ThreadingHTTPServer((harness.HOST,0),Engine))
        Thread(target=cls.model.serve_forever,daemon=True).start()
        stack.callback(cls.model.shutdown)
        key = secrets.token_hex(24)
        cls.code = str(10**11+secrets.randbelow(9*10**11))
        cls.model.expected = 'Bearer '+key
        cls.bridge = harness.start_bridge(cls.code,0,cls.model.server_port,engine_key=key)
        stack.callback(cls.bridge.shutdown)

    def ask(self, q, *replies):
        self.model.calls = []
        self.model.replies = list(replies)
        conn = http.client.HTTPConnection(harness.HOST,self.bridge.server_port,timeout=30)
        try:
            request = {'solvealoud':{'task':'ask'},'messages':[{'content':q}]}
            conn.request('POST',harness.ROUTE,json.dumps(request),{'Authorization':'Bearer '+self.code})
            with conn.getresponse() as res:
                self.assertEqual(res.status,200)
                raw = res.read()
        finally:
            conn.close()
        self.assertNotIn(b'hidden',raw)
        self.assertNotIn(b'REJECTED',raw)
        self.assertTrue(raw.endswith(b'data: [DONE]\n\n'))
        events = [json.loads(l[6:]) for l in raw.splitlines() if l.startswith(b'data: {')]
        self.assertIn('solvealoud_plan',events[0])
        self.finish = events[-1]['choices'][0].get('finish_reason')
        return ''.join(e['choices'][0]['delta'].get('content','') for e in events[1:])

    @unittest.skipUnless(find_spec('sympy'),'Optional SymPy runtime')
    def test_fast_answer_without_any_model_generation(self):
        message = self.ask('What is the derivative of sin(2x) at 0? Just the answer.')
        self.assertIn('At x = 0 this gives 2.',message)
        self.assertEqual(self.model.calls,[])
        self.assertIn('SymPy calculation',self.ask('Answer only: Solve x^2=36'))
        self.assertEqual(self.model.calls,[])

    @unittest.skipUnless(find_spec('sympy'),'Optional SymPy runtime')
    def test_real_symbolic_correction_on_wire(self):
        q = 'Differentiate x^3'
        message = self.ask(q,wire('REJECTED\nFI','NAL: 2*x'))
        self.assertIn('3*x^2',message.replace('**','^').replace(' ',''))
        self.assertEqual(len(self.model.calls),1)
        self.assertIn('FINAL:',self.model.calls[0]['messages'][0]['content'])
        message = self.ask(q,wire('Use the power rule.\nFINAL: 3*x^2'))
        self.assertIn('SymPy confirmed',message)
        self.assertIn('written steps',message)
        message = self.ask(q,wire('FINAL: true\nREJECTED\nFINAL: true'))
        self.assertIn('SymPy calculated',message)
        self.assertIn('3*x^2',message)
        self.assertEqual(len(self.model.calls),1)

    @unittest.skipUnless(lean_check.executable(),'Optional Lean runtime')
    def test_real_lean_on_wire(self):
        q = 'For all integers n, n^3-n is divisible by 6'
        self.assertIn('Lean 4 proved',self.ask('Just the answer: '+q))
        self.assertEqual(self.model.calls,[])
        self.assertIn('Lean 4 proved',self.ask(q,wire('FINAL: true')))
        self.assertIn('Lean 4 proved',self.ask(q,wire('REJECTED\nFINAL: false')))
        self.assertIn('Lean 4 proved',self.ask(q,wire('FINAL: true\nREJECTED')))
        self.assertEqual(len(self.model.calls),1)

    def test_fresh_review_and_failure_paths(self):
        q = 'Prove a real analysis theorem about uniform convergence.'
        def opinion(status):
            return wire(json.dumps({'status':status,'detail':'Check the supremum.'}))
        self.assertIn('withheld',self.ask(q,wire('REJECTED'),opinion('issue')))
        self.assertEqual(len(self.model.calls),2)
        check = self.model.calls[1]
        self.assertEqual(check['messages'][0]['content'],review.REVIEW_PROMPT)
        self.assertEqual(len(check['messages']),2)
        self.assertIn(q,check['messages'][1]['content'])
        self.assertFalse(check['chat_template_kwargs']['enable_thinking'])
        self.assertIn('No formal check',self.ask(q,wire('result'),opinion('agree')))
        self.assertIn('inconclusive',self.ask(q,wire('result'),opinion('uncertain')))
        self.assertIn('Unverified',self.ask(q,wire('result')))
        self.assertIn('Unverified',self.ask(q,wire('result'),wire('bad')))
        self.assertIn('Incomplete',self.ask(q,wire('visible',finish='length')))
        self.assertEqual(self.finish,'length')
        self.assertEqual(len(self.model.calls),2)
        self.assertIn('retry',self.ask(q,wire('<think>hidden')))
        self.assertEqual(self.finish,'length')
        self.assertEqual(len(self.model.calls),2)
