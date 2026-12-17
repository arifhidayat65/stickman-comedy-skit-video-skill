import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
import contract
import voice


def example(name='raise-day.json'):
    return json.loads((ROOT / 'examples' / name).read_text(encoding='utf8'))


class ContractTests(unittest.TestCase):
    def test_legacy_semantics(self):
        for name in ('raise-day.json', 'tunnel-wifi.json', 'diet-plan.json'):
            with self.subTest(name=name):
                self.assertEqual(contract.semantic_audit(example(name))[0], [])

    def test_bad_reference_and_blank_dialogue(self):
        sk = example()
        sk['lines'][0]['focus'] = 'missing'
        sk['lines'][0]['say'] = ' ** '
        errors, _ = contract.semantic_audit(sk)
        self.assertTrue(any('unknown character' in e for e in errors))
        self.assertTrue(any('no spoken words' in e for e in errors))

    def test_unbalanced_highlight(self):
        sk = example()
        sk['lines'][0]['say'] = 'A *raise'
        self.assertTrue(any('unbalanced' in e for e in contract.semantic_audit(sk)[0]))

    def test_duration_profiles(self):
        sk = example()
        self.assertAlmostEqual(contract.estimate_no_voice(sk), 12.75)
        self.assertIsNone(contract.duration_issue(sk, 12.75))
        self.assertIsNotNone(contract.duration_issue(sk, 16))
        sk['duration_profile'] = 'story'
        self.assertIsNone(contract.duration_issue(sk, 45))

    def test_v2_endcard_default_off(self):
        sk = example()
        self.assertTrue(contract.use_endcard(sk))
        sk['schema_version'] = 2
        self.assertFalse(contract.use_endcard(sk))
        sk['endcard'] = True
        self.assertTrue(contract.use_endcard(sk))

    def test_srt(self):
        line = {'_t0': 0.25, '_t1': 2.37, '_tts': 'Original joke.'}
        self.assertIn('00:00:00,250 --> 00:00:02,370\nOriginal joke.', contract.build_srt([line]))

    def test_draft_package(self):
        class FakeImage:
            def save(self, path):
                Path(path).write_bytes(b'fake preview for test only')

        class FakeRenderer:
            fps = 30

            def frame(self, timestamp):
                return FakeImage()

        sk = example('office-printer-v2.json')
        sk['_end_lines'] = 11.0
        sk['lines'] = [{'_t0': .25, '_t1': 2.0, '_tts': 'test'}]
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'test.mp4'
            contract.export_package(out, sk, {'status': 'draft'}, FakeRenderer())
            expected = ['subtitle.srt', 'metadata.json', 'asset-licenses.json', 'cover-frame.png', 'quality-report.json']
            self.assertTrue(all((out.parent / ('test.' + name)).is_file() for name in expected))
            metadata = json.loads((out.parent / 'test.metadata.json').read_text(encoding='utf8'))
            self.assertEqual(metadata['status'], 'draft')
            self.assertTrue(metadata['human_approval_required'])

    @unittest.skipUnless(importlib.util.find_spec('jsonschema'), 'jsonschema dependency unavailable')
    def test_schema_v1_and_v2(self):
        for name in ('raise-day.json', 'tunnel-wifi.json', 'diet-plan.json', 'office-printer-v2.json'):
            with self.subTest(name=name):
                self.assertEqual(contract.validate(example(name))[0], [])
        sk = example('office-printer-v2.json')
        sk['lines'][0]['shot'] = 'teleport'
        self.assertTrue(contract.validate(sk)[0])
        sk = example('office-printer-v2.json')
        sk.pop('youtube')
        self.assertTrue(contract.validate(sk)[0])


class RecordingTests(unittest.TestCase):
    def test_cache_invalidates_on_recording_edit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'recording.wav'
            path.write_bytes(b'first recording')
            settings = {'speed': 1.0}
            first = voice.cache_tag('files', 'same words', settings, str(path))
            path.write_bytes(b'changed recording')
            self.assertNotEqual(first, voice.cache_tag('files', 'same words', settings, str(path)))

    def test_recording_lookup_and_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            recordings = Path(folder) / 'voices'
            recordings.mkdir()
            wav = recordings / 'line01.wav'
            wav.write_bytes(b'test')
            self.assertEqual(Path(voice.recording_path(folder, 1)), wav)
            (recordings / 'line01.mp3').write_bytes(b'test')
            with self.assertRaises(SystemExit):
                voice.recording_path(folder, 1)


if __name__ == '__main__':
    unittest.main()
