"""Protect independent answers, prompt integrity and scoring for both math modes."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'stem'))
import math_check as check


class MathScreen(unittest.TestCase):
    def test_bank_and_inference_payload(self):
        rows = check.questions()
        self.assertEqual(len(rows),32)
        self.assertEqual(len({row['topic'] for row in rows[:8]}),8)
        for row in rows:
            for direct in (False,True):
                p = check.payload(row['question'],192,direct)
                self.assertEqual(p['messages'][1],{'role':'user','content':row['question']})
                self.assertEqual(len(p['messages']),2)
                self.assertNotIn(row['solution'],str(p))
                self.assertEqual('json_schema' in p,direct)
                self.assertEqual(p['max_tokens'],16 if direct else 192)
                self.assertFalse(p['chat_template_kwargs']['enable_thinking'])

    def test_adaptive_prompts_do_not_contain_solutions(self):
        for row in check.questions():
            data, plan = check.adaptive_payload(row['question'],'unused')
            self.assertEqual(plan['topics'][0].split(' / ')[0],row['topic'])
            self.assertNotIn(row['solution'],str(data))
            self.assertIn(row['question'],data['messages'][1]['content'])
            self.assertEqual(data['max_tokens'],plan['limit'])

    def test_direct_json(self):
        self.assertEqual(check.parse_direct('{"answer": -48}'),-48)
        for output in ('{"answer": 0.3}','{"answer":"2"}','{"answer": 2, "answer":3}','{"answer":1} actually 3'):
            self.assertIsNone(check.parse_direct(output))

    def test_strict_integer(self):
        self.assertEqual(check.parse("Work\nFINAL: −4"),-4)
        for output in ('Potential 5','FINAL: 5.0','FINAL: 5 units','FINAL: 5\nCorrection','',None):
            self.assertIsNone(check.parse(output))
        rows = [{'topic':'X','correct':ok,'got':v} for ok,v in [(True,0),(False,None),(False,4)]]
        rows.append({'topic':'X','got':None,'finish':'length','correct':False})
        self.assertEqual(check.summary(rows)['X'],{'correct':1,'count':4,'incorrect':1,'truncated':1,'invalid':1})
