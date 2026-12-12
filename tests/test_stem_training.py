"""Offline checks for the frozen model trainer and the adapter release gate."""
import ctypes as C
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock

HERE = Path(__file__).resolve().parents[1] / 'stem'
sys.path.insert(0, str(HERE))
import evaluate as ev
import curriculum
import verified_examples as verified

try:
    import numpy as np
except ModuleNotFoundError:
    np = None
else:
    import features
    import fit_head as trainer


class ReleaseTests(unittest.TestCase):
    def test_regression_cannot_hide_inside_improved_domain(self):
        rows, _ = ev.load_questions()
        good = [str(row['expected']) for row in rows]
        prior = good.copy()
        prior[:3] = [None] * 3
        proposed = good.copy()
        proposed[3] = None
        result = ev.compare(rows, prior, proposed)
        self.assertEqual(result['delta_correct'], 2)
        self.assertEqual(min(result['domain_deltas'].values()), 0)
        self.assertEqual(result['lost_ids'], [4])
        self.assertEqual(result['gained_ids'], [1, 2, 3])
        self.assertFalse(result['passed'])

    def test_invalid_prediction_rejected_on_report_replay(self):
        rows, _ = ev.load_questions()
        for prediction in ('NaN', '144.00\n', '1e999999', '144\nFINAL: 144', True, 144):
            with self.subTest(prediction=prediction), self.assertRaises(ev.Problem):
                ev.score(rows[:1], [prediction])


@unittest.skipIf(np is None, 'NumPy is installed by the desktop runtime')
class TrainerTests(unittest.TestCase):
    def setUp(self):
        self.rows = [json.loads(line) for line in (HERE / 'train.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_checked_focus_and_pilot_have_disjoint_families(self):
        for limit, sizes in [(0, (60, 12)), (12, (10, 2)), (10, (8, 2))]:
            train, dev = trainer.split_examples(self.rows, 'verified', limit)
            self.assertEqual((len(train), len(dev)), sizes)
            train_families = set(map(verified.family, train))
            dev_families = set(map(verified.family, dev))
            self.assertFalse(train_families & dev_families)
            self.assertEqual(dev_families, {'heat_modes', 'covariance'})
            if limit != 10:
                self.assertEqual(train_families | dev_families, set(verified.FAMILIES))
        self.rows[-1]['answer'] = 'an unchecked replacement'
        with self.assertRaisesRegex(ValueError, 'Restore'):
            trainer.split_examples(self.rows, 'verified', 12)

    def test_all_families_remain_disjoint_when_focus_or_limit_changes(self):
        existing = list(curriculum.TRAIN)
        index = curriculum.family_index()
        self.assertEqual(len(index), 457)
        self.assertEqual(curriculum.TRAIN, existing)
        train, dev = trainer.split_examples(self.rows)
        self.assertEqual((len(train), len(dev)), (397, 60))
        fitted = {index[row['question']] for row in train}
        reserved = {index[row['question']] for row in dev}
        self.assertFalse(fitted & reserved)
        for limit, focus in [(10, 'all'), (200, 'all'), (12, 'verified'), (72, 'verified')]:
            selected, held = trainer.split_examples(self.rows, focus, limit)
            self.assertEqual(len(selected) + len(held), limit)
            self.assertTrue(all(index[row['question']] in fitted for row in selected))
            self.assertTrue(all(index[row['question']] in reserved for row in held))

    def test_reserved_questions_rejected_before_subsetting(self):
        heldout, _ = ev.load_questions()
        math = json.loads((HERE / 'math_levels.json').read_text(encoding='utf-8'))
        for query in (heldout[0]['question'], heldout[0]['question'].replace('3x', '17x'),
                      math[1]['question'], trainer.PROBES[0][0], self.rows[0]['question']):
            row = {'question': '  ' + query.upper().replace(' ', '   ') + '   ', 'answer': 'unchecked'}
            with self.assertRaisesRegex(ValueError, 'reserved'):
                trainer.split_examples(self.rows + [row], 'verified', 12)
        with self.assertRaises(ValueError):
            trainer.split_examples(self.rows, limit=-1)

    def test_fit_is_repeatable_and_does_not_train_development_tokens(self):
        def sample(a, b):
            return (np.ones((40, 4), dtype=np.float32),
                    np.tile(np.array([a, b], dtype=np.int32), (40, 1)),
                    np.zeros((40, 2), dtype=np.float32))

        def fit():
            return trainer.fit([sample(0, 1)], [sample(0, 1), sample(2, 3)], 5, rank=2)

        A, B, report = fit()
        A2, B2, report2 = fit()
        np.testing.assert_array_equal(A, A2)
        np.testing.assert_array_equal(B, B2)
        self.assertEqual(report, report2)
        self.assertTrue(np.any(B[:2]))
        self.assertFalse(np.any(B[2:]))
        self.assertLess(report['epochs'][report['chosen_epoch']]['sampled_loss'],
                        report['epochs'][0]['sampled_loss'])
        self.assertEqual(report['epochs'][0]['next_token_top1'], 0)
        self.assertEqual(report['train_tokens'], 40)
        self.assertEqual(report['validation_tokens'], 80)

    def test_gguf_metadata_matrix_order_and_alignment(self):
        A = np.arange(6, dtype=np.float32).reshape(2, 3)
        B = np.arange(10, dtype=np.float32).reshape(5, 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'adapter.gguf'
            trainer.gguf(path, 'qwen4exp', A, B)
            with path.open('rb') as stream:
                def read(fmt):
                    return struct.unpack('<' + fmt, stream.read(struct.calcsize('<' + fmt)))

                def string():
                    return stream.read(read('Q')[0]).decode()

                self.assertEqual(read('4sIQQ'), (b'GGUF', 3, 2, 5))
                meta = {}
                for _ in range(5):
                    key = string()
                    kind, = read('I')
                    meta[key] = string() if kind == 8 else read('f')[0]
                self.assertEqual(meta['general.architecture'], 'qwen4exp')
                self.assertEqual(meta['adapter.lora.alpha'], 2)
                self.assertEqual(meta['adapter.type'], 'lora')
                self.assertEqual(string(), 'output.weight.lora_a')
                self.assertEqual(read('IQQIQ'), (2, 3, 2, 0, 0))
                self.assertEqual(string(), 'output.weight.lora_b')
                self.assertEqual(read('IQQIQ'), (2, 2, 5, 0, 32))
                stream.seek((-stream.tell()) % 32, 1)
                self.assertEqual(stream.read(A.nbytes), A.tobytes())
                stream.seek((-stream.tell()) % 32, 1)
                self.assertEqual(stream.read(B.nbytes), B.tobytes())

    def test_reload_checks_effect_and_measures_best_competitor(self):
        A = np.array([[0.5, -0.25]], dtype=np.float32)
        B = np.array([[0], [1], [0]], dtype=np.float32)
        model = Mock()
        def sample(q, a, audit):
            self.assertTrue(audit)
            active = model.activate.called
            return (np.array([[1, 1]]), np.array([[1, 2]]),
                    np.array([[0.25 if active else 0, 0.1]]), np.array([0.7 if active else 0.8]))
        model.sample = sample
        result = trainer.reload_check(model, 'adapter.gguf', A, B)
        model.activate.assert_called_once_with('adapter.gguf')
        self.assertEqual(result['tokens'], 2)
        self.assertEqual(result['baseline']['top1_correct'], 0)
        self.assertEqual(result['candidate']['top1_correct'], 2)
        self.assertAlmostEqual(result['candidate']['mean_target_margin'], 0.15)
        self.assertEqual(result['max_abs_projection_error'], 0)
        model.reset_mock()
        with self.assertRaisesRegex(RuntimeError, 'projection'):
            trainer.reload_check(model, 'ignored.gguf', A, B * 2)

    def test_native_activation_checks_loader_and_context(self):
        model = features.Features('fake.gguf', '.')
        model.ctx = 1
        model.model = 2
        model.lib = Mock()
        model.lib.llama_adapter_lora_init.return_value = None
        with self.assertRaisesRegex(RuntimeError, 'rejected'):
            model.activate('adapter.gguf')
        model.lib.llama_adapter_lora_init.return_value = 3
        model.lib.llama_set_adapters_lora.return_value = 1
        with self.assertRaisesRegex(RuntimeError, 'activate'):
            model.activate('adapter.gguf')
        model.lib.llama_set_adapters_lora.return_value = 0
        model.activate('adapter.gguf')
        ctx, handles, count, scales = model.lib.llama_set_adapters_lora.call_args.args
        self.assertEqual((ctx, handles[0], count, scales[0]), (1, 3, 1, 1.0))

    def test_answer_alignment_across_batches_and_full_vocabulary_loss(self):
        model = features.Features('fake.gguf', '.')
        model.ctx, model.memory = 1, 2
        model.lib = Mock()
        model.width, model.vocab_size = 2, features.K + 1
        model._compare = False
        model._tokens = Mock(side_effect=[[4], [5] * (features.BATCH - 2), [6], [7, 8, 9]])
        captured = []
        def decode(ctx, batch):
            inputs = [batch.token[i] for i in range(batch.n_tokens) if batch.logits[i]]
            model._captured.append(np.array([[token, 1] for token in inputs], dtype=np.float32))
            logits = np.tile(np.arange(model.vocab_size, dtype=np.float32), (len(inputs), 1))
            captured.append(logits)
            model.lib.llama_get_logits.return_value = logits.ctypes.data_as(C.POINTER(C.c_float))
            return 0
        model.lib.llama_decode.side_effect = decode
        X, ids, scores, nll = model.sample('question', 'answer', audit=True)
        model.lib.llama_memory_clear.assert_called_once_with(2, True)
        self.assertEqual(len(captured), 2)
        np.testing.assert_array_equal(X[:, 0], [6, 7, 8])
        np.testing.assert_array_equal(ids[:, 0], [7, 8, 9])
        np.testing.assert_array_equal(scores[:, 1], [features.K] * 3)
        log_z = np.log(np.exp(np.arange(model.vocab_size)).sum())
        np.testing.assert_allclose(nll, log_z - np.array([7, 8, 9]))
        model._tokens = Mock(side_effect=[[4], [5], [6], [7] * features.LIMIT])
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            model.sample('question', 'too long')

    def test_cache_reused_and_rejects_out_of_bounds_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Mock(width=2, vocab_size=32)
            model.sample.return_value = (np.ones((1, 2), np.float32), np.arange(32, dtype=np.int32)[None, :],
                                         np.ones((1, 32), np.float32))
            trainer.collect(model, self.rows[:1], Path(tmp))
            trainer.collect(model, self.rows[:1], Path(tmp))
            self.assertEqual(model.sample.call_count, 1)
            X, ids, scores = model.sample.return_value
            ids[0, 0] = -1
            np.savez(next(Path(tmp).glob('*.npz')), X=X, ids=ids, scores=scores)
            with self.assertRaisesRegex(ValueError, 'Invalid feature cache'):
                trainer.collect(model, self.rows[:1], Path(tmp))


if __name__ == '__main__':
    unittest.main()
