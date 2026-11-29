"""Synthetic fixture behavior, not evidence of an actual person's voice."""
import importlib.util
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('human_import', SCRIPTS / 'human_import.py')
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


class ImportTests(unittest.TestCase):
    def row(self, **kw):
        row = {'sender': 'Author <author@example.test>', 'date': '2026-01-01',
               'source_id': 'fixture', 'current_text': 'Fixture current content.\n\nOn Monday Someone wrote:\nQuoted material.',
               'body_complete': True, 'current_text_available': True, 'auto_submitted': ''}
        row.update(kw)
        return row

    def test_aliases_current_segment_and_offsets(self):
        row = self.row()
        items, counts = imp.email_candidates([row], ['author@example.test'], 10)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['text'], 'Fixture current content.')
        loc = items[0]['metadata']['locator']
        self.assertEqual(row['current_text'][loc['start']:loc['end']], items[0]['text'])
        self.assertEqual(counts['selected'], 1)
        self.assertEqual(imp.email_candidates([row], ['other@example.test'], 10)[0], [])

    def test_automated_incomplete_and_duplicate(self):
        rows = [self.row(), self.row(source_id='duplicate'), self.row(auto_submitted='auto-generated'),
                self.row(body_complete=False), self.row(current_text_available=False)]
        items, counts = imp.email_candidates(rows, ['author@example.test'], 2)
        self.assertEqual(len(items), 1)
        self.assertEqual(counts['automated'], 1)
        self.assertEqual(counts['duplicate_body'], 1)
        self.assertEqual(counts['incomplete_or_missing_current_text'], 2)

    def test_forwarded_and_packet_exclusion(self):
        rows = [self.row(current_text='From: Other Person\nQuoted.'),
                self.row(current_text='<skill>instructions</skill>'),
                self.row(current_text='> Somebody else said this.')]
        self.assertEqual(imp.email_candidates(rows, ['author@example.test'], 10)[0], [])

    def test_wrapped_quote_header_is_not_personal_writing(self):
        row = self.row(current_text='Hello there.\n\nOn Monday, Jan 1 at 9:48 AM Author <\nauthor@example.test>\nwrote:\nOther author content.')
        items, _ = imp.email_candidates([row], ['author@example.test'], 10)
        self.assertEqual(items[0]['text'], 'Hello there.')

    def test_conversation_role_packets_and_duplicate(self):
        def item(role, text):
            return {'type': 'response_item', 'payload': {'type': 'message', 'role': role,
                    'content': [{'type': 'input_text', 'text': text}]}}
        rows = [item('user', 'A synthetic user sentence.'), item('assistant', 'Not user writing.'),
                item('user', '<environment_context>packet</environment_context>'),
                item('user', 'A synthetic user sentence.'), item('user', '> Quoted text'),
                item('user', '- Pasted assistant statement\nMy question.'),
                item('user', 'A pasted block.\n\nAnother paragraph.')]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rollout.jsonl'
            path.write_text('\n'.join(json.dumps(r) for r in rows))
            items, counts = imp.conversation_candidates(path, 10)
        self.assertEqual([x['text'] for x in items], ['A synthetic user sentence.'])
        self.assertEqual(items[0]['metadata']['locator']['line'], 1)
        self.assertEqual(counts['duplicate_body'], 1)

    def test_ingest_retains_parent_chain_and_attribution(self):
        from human import read_store
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            path = tmp / 'mail.json'
            row = self.row()
            path.write_text(json.dumps([row]))
            candidates, counts = imp.email_candidates([row], ['author@example.test'], 10)
            report = imp.ingest(tmp / 'private', path, 'fixture-author', 'email', candidates, counts)
            again = imp.ingest(tmp / 'private', path, 'fixture-author', 'email', candidates, counts)
            self.assertEqual(report['source_ids'], again['source_ids'])
            self.assertEqual(report['origin'], 'attributed')
            self.assertEqual(report['source_sha256'], imp.sha(path))
            self.assertEqual(report['coverage']['selected'], 1)
            stored = read_store(tmp / 'private')
            self.assertIsInstance(stored, dict)
            self.assertEqual(path.read_text(), json.dumps([row]))

    def test_active_conversation_snapshot_survives_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            path = tmp / 'active.jsonl'
            path.write_text('{"type":"test"}\n{"unfinished":')
            frozen = imp.freeze_conversation(tmp / 'store', path)
            self.assertEqual(frozen.read_text(), '{"type":"test"}\n')
            original = frozen.read_bytes()
            with path.open('a') as stream:
                stream.write('true}\n')
            self.assertEqual(frozen.read_bytes(), original)

    def test_actual_import_cli_and_profile_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            mail = tmp / 'messages.json'
            mail.write_text(json.dumps([self.row()]))
            store = tmp / 'private'
            run = subprocess.run([sys.executable, str(SCRIPTS / 'human_import.py'),
                                  '--store', str(store), 'emails', '--file', str(mail),
                                  '--author', 'fixture-author', '--sender', 'author@example.test', '--limit', '2'],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            report = json.loads(run.stdout)
            self.assertEqual(len(report['source_ids']), 1)
            profile = subprocess.run([sys.executable, str(SCRIPTS / 'human.py'), '--store', str(store),
                                      'profile', '--author', 'fixture-author', '--register', 'email',
                                      '--include-attributed'], capture_output=True, text=True)
            self.assertEqual(profile.returncode, 0, profile.stderr)
            out = json.loads(profile.stdout)
            self.assertEqual(out['source_ids'], report['source_ids'])
            self.assertEqual(out['eligible_source_ids'], [])
            mail.write_text('[]')
            stale = subprocess.run([sys.executable, str(SCRIPTS / 'human.py'), '--store', str(store),
                                   'profile', '--author', 'fixture-author', '--register', 'email',
                                   '--include-attributed'], capture_output=True, text=True)
            self.assertNotEqual(stale.returncode, 0)

    def test_refresh_does_not_duplicate_or_revive_forgotten_text(self):
        from human import forget, read_store
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            one, two = tmp / 'snapshot1.jsonl', tmp / 'snapshot2.jsonl'
            one.write_text('first immutable snapshot')
            two.write_text('a later immutable snapshot')
            candidate = {'text': 'A synthetic fixture utterance.', 'uri': 'snapshot1#line=1',
                         'metadata': {'locator': {'line': 1}}}
            store = tmp / 'private'
            first = imp.ingest(store, one, 'fixture-author', 'chat', [candidate], {})
            refreshed = dict(candidate, uri='snapshot2#line=1')
            again = imp.ingest(store, two, 'fixture-author', 'chat', [refreshed], {})
            self.assertEqual(first['source_ids'], again['source_ids'])
            self.assertEqual(len(read_store(store)['sources']), 1)
            forget(store, first['source_ids'][0])
            final = imp.ingest(store, two, 'fixture-author', 'chat', [refreshed], {})
            self.assertEqual(final['source_ids'], [])
            self.assertEqual(final['coverage']['forgotten_skipped'], 1)


if __name__ == '__main__':
    unittest.main()
