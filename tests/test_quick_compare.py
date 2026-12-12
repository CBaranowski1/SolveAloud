"""Guard the separation between the numeric CI diagnostic and the release decision."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stem'))
import quick_compare as qc


class QuickCompare(unittest.TestCase):
    def test_parse_only_completed_numeric_results(self):
        for value, finish, expected in (('-1.5','eos','-1.5'), ('2','length',None),
                                        ('FINAL: 3','eos',None), ('1+2','eos',None)):
            body = json.dumps({'content':value,'stop_type':finish})
            with patch.object(qc.tutor,'request',return_value=(200,body)) as call:
                self.assertEqual(qc.predict('key','Calculate.'),expected)
                payload = call.call_args[0][2]
                self.assertEqual(call.call_args[0][0],'/completion')
                self.assertIn('Calculate.',payload['prompt'])
                self.assertEqual(payload['n_predict'],24)
                self.assertTrue(payload['prompt'].endswith('<think>\n\n</think>\n\n'))

    def test_never_writes_launch_approval(self):
        rows, _ = qc.ev.load_questions()
        correct = [str(row['expected']) for row in rows]
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'sample'
            f.write_bytes(b'test')
            out = f.with_name('quick-comparison.json')
            args = ['quick_compare','--model',str(f),'--server',str(f),
                    '--adapter',str(f),'--out',str(out)]
            with patch.object(sys,'argv',args), patch.object(qc.tutor,'verify'), \
                    patch.object(qc.tutor,'PORT',qc.tutor.PORT), patch('builtins.print'), \
                    patch.object(qc,'run_pass',side_effect=[[None]*45,correct]), \
                    patch.object(qc.ev,'write_json') as write:
                qc.main()
                report = json.loads(out.read_text(encoding='utf-8'))
                self.assertEqual(report['candidate']['correct'],45)
                self.assertEqual(report['baseline']['invalid'],45)
                self.assertNotIn('passed',report)
                write.assert_not_called()
                with self.assertRaises(qc.ev.Problem):
                    qc.main()
