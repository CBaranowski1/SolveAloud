"""Check the fixed exam prompts and result recorder without obtaining any weights."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stem import graduate_check as exam


def packet(delta, finish=None, **fields):
    obj = {"choices":[{"delta":delta,"finish_reason":finish}], **fields}
    return b"data: " + json.dumps(obj).encode() + b"\n"


class GraduateTest(unittest.TestCase):
    def test_no_reading_or_answer_key_in_a_turn(self):
        rows = exam.bank()
        self.assertEqual({r['id'] for r in rows},
                         {'H1','H3','H4','H6','M1','M2','M3','X1'})
        self.assertEqual([sum(r["batch"]==b for r in rows) for b in "ab"], [4,4])
        with patch.object(exam.harness,'database',side_effect=AssertionError('accessed vault')):
            for r in rows:
                data, plan = exam.prepare(r, "unused")
                messages = data['messages']
                self.assertEqual([m['role'] for m in messages], ['system','user'])
                self.assertIn(r['question']+exam.STYLE, messages[1]['content'])
                self.assertNotIn(r['source'],str(data))
                self.assertNotIn(r['question'],messages[0]['content'])
                self.assertEqual(data["max_tokens"],plan["limit"])
                self.assertEqual(data["temperature"],0)
                self.assertTrue(all(n in messages[0]['content'] for n in plan["formulas"]))

    def test_changed_hypothesis_has_same_settings(self):
        rows = {r['id']: r for r in exam.bank()}
        first, other = (exam.prepare(rows[k], "unused") for k in ('H1','X1'))
        self.assertEqual(first[1],other[1])
        first[0]['messages'][1]['content'] = first[0]['messages'][1]['content'].replace('45','75')
        self.assertEqual(first[0],other[0])

    def test_parse_visible_answer_and_timings(self):
        events = [packet({'reasoning_content':'ignore'}), packet({'content':'First '}),
                  packet({'content':'step'},'stop',timings={'prompt_n':123,'extra':'ignore'}),
                  b'data: [DONE]']
        result = exam.read_stream(events,time.monotonic())
        self.assertEqual(result['finish'],'stop')
        self.assertEqual(result['answer'],'First step')
        self.assertEqual(result['timings'],{'prompt_n':123})
        self.assertNotIn('ignore',str(result))
        self.assertGreaterEqual(result['first_s'],0)

    def test_incomplete_or_hidden_work(self):
        for msg, end, done, expected in [
            ('abc','length',True,'length'), ('abc','stop',False,'interrupted'),
            ('abc',None,True,'interrupted'), ('<think>ignore</think>', 'stop',True,'non_display_content')
        ]:
            lines = [packet({'content':msg},end)] + ([b'data: [DONE]'] if done else [])
            result = exam.read_stream(lines,time.monotonic())
            self.assertEqual(result['finish'],expected)
            self.assertNotIn('ignore',str(result))

    def test_log_round_trip(self):
        answer = "π ∑ α ∞\n::notice:: synthetic\n##[example]\r" * 62
        stream = io.StringIO()
        with redirect_stdout(stream):
            exam.emit({'id':'H1','answer':answer,'finish':'stop'})
        report, *parts = stream.getvalue().splitlines()
        self.assertTrue(report.startswith('LUMEN_RESULT '))
        recovered = ''
        for part in parts:
            self.assertTrue(part.startswith('LUMEN_WORK '))
            self.assertNotIn('::',part)
            self.assertNotIn('##',part)
            ident, offset, work = json.loads(part.split(' ',1)[1])
            self.assertEqual(ident,'H1')
            self.assertEqual(len(recovered),offset)
            recovered += work
        self.assertEqual(recovered,answer)


if __name__ == '__main__':
    unittest.main()
