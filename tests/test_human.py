"""Synthetic fixtures: human origin here is a test assertion, never an authorship claim."""
import concurrent.futures
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/human.py'
spec = importlib.util.spec_from_file_location('human_helper', SCRIPT)
human = importlib.util.module_from_spec(spec)
spec.loader.exec_module(human)


class HumanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = self.root / 'private'

    def cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, str(SCRIPT), '--store', str(self.store), *map(str, args)],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
        return json.loads(proc.stdout if ok else proc.stderr)

    def source(self, name='original', text='First paragraph. Another sentence.\n\nSecond paragraph!\n',
               author='me', origin='human', register='email'):
        path = self.root / (name + '.txt')
        path.write_bytes(text.encode('utf-8'))
        result = self.cli('add', '--file', path, '--author', author, '--origin', origin,
                          '--evidence', 'Synthetic test assertion', '--register', register)
        return path, result

    def selection(self, items):
        path = self.root / 'selection.json'
        path.write_text(json.dumps(items), encoding='utf-8')
        return path

    def test_actual_cli_workflow(self):
        path, record = self.source()
        sid = record['id']
        self.assertEqual(self.cli('list')[0]['id'], sid)
        self.assertEqual(self.cli('search', '--query', 'FIRST', '--author', 'me', '--register', 'email')[0]['id'], sid)
        self.assertEqual(self.cli('search', '--query', 'missing'), [])
        units = self.cli('units', '--source', sid)
        self.assertEqual(len([u for u in units if u['kind'] == 'paragraph']), 2)
        selection = self.selection([{'source_id': sid, 'unit_id': units[1]['id']},
                                    {'source_id': sid, 'unit_id': units[0]['id']}])
        output = self.root / 'out.txt'
        self.cli('assemble', '--selection', selection, '--output', output, '--author', 'me')
        self.assertEqual(output.read_text(), 'Second paragraph!\n\nFirst paragraph. Another sentence.')
        self.assertTrue(self.cli('verify', '--output', output)['valid'])
        self.assertTrue(self.cli('verify', '--output', output, '--author', 'me')['valid'])
        profile = self.cli('profile', '--author', 'me', '--register', 'email')
        self.assertEqual(profile['eligible_source_ids'], [sid])
        self.assertEqual(profile['examples'][0]['text'], path.read_text())
        self.assertTrue(Path(profile['profile_path']).is_file())
        self.assertEqual(os.stat(profile['profile_path']).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.store / 'store.json').st_mode & 0o777, 0o600)

    def test_whole_source_and_output_mutation(self):
        path, record = self.source(text='  Preserve CRLF.\r\nAnd layout.\r\n')
        output = self.root / 'out'
        self.cli('assemble', '--selection', self.selection([{'source_id': record['id']}]), '--output', output)
        self.assertEqual(output.read_bytes(), path.read_bytes())
        output.write_bytes(output.read_bytes() + b'Inserted glue.')
        self.cli('verify', '--output', output, ok=False)

    def test_source_mutation_deletion_and_profile_freshness(self):
        path, record = self.source()
        output = self.root / 'out'
        selection = self.selection([{'source_id': record['id']}])
        self.cli('assemble', '--selection', selection, '--output', output)
        before = self.cli('profile', '--author', 'me', '--register', 'email')
        path.write_text('Altered original.')
        for args in [('verify', '--output', output), ('units', '--source', record['id']),
                     ('profile', '--author', 'me', '--register', 'email'),
                     ('assemble', '--selection', selection, '--output', self.root / 'new')]:
            self.cli(*args, ok=False)
        path.unlink()
        self.cli('verify', '--output', output, ok=False)
        self.assertTrue(before['input_hash'])

    def test_origins_and_author_enforcement(self):
        for origin in human.ORIGINS:
            _, record = self.source(name=origin, origin=origin)
            selection = self.selection([{'source_id': record['id']}])
            self.cli('assemble', '--selection', selection, '--output', self.root / origin,
                     '--author', 'me', ok=origin == 'human')
        _, other = self.source(name='other', author='other')
        self.cli('assemble', '--selection', self.selection([{'source_id': other['id']}]),
                 '--output', self.root / 'wrong', '--author', 'me', ok=False)
        profile = self.cli('profile', '--author', 'me', '--register', 'email')
        self.assertEqual(len(profile['examples']), 1)
        profile = self.cli('profile', '--author', 'me', '--register', 'email', '--include-attributed')
        self.assertEqual(len(profile['examples']), 2)
        attributed = next(e for e in profile['examples'] if e['origin'] == 'attributed')
        self.assertFalse(attributed['strict_eligible'])
        self.assertNotIn(attributed['source_id'], profile['eligible_source_ids'])
        self.cli('verify', '--output', self.root / 'human', '--author', 'other', ok=False)

    def test_idempotency_metadata_conflicts_and_forget_restore(self):
        path, record = self.source()
        again = human.add_source(self.store, path, 'me', 'human', 'Synthetic test assertion', 'email')
        self.assertEqual(again, record)
        with self.assertRaises(ValueError):
            human.add_source(self.store, path, 'me', 'ai', '', 'email')
        self.assertEqual(len(human.read_store(self.store)['sources']), 1)
        output = self.root / 'out'
        self.cli('assemble', '--selection', self.selection([{'source_id': record['id']}]), '--output', output)
        profile = human.build_profile(self.store, 'me', 'email')
        self.cli('forget', '--source', record['id'])
        self.assertFalse(Path(profile['profile_path']).exists())
        self.cli('verify', '--output', output, ok=False)
        self.cli('add', '--file', path, '--author', 'me', '--origin', 'human', '--evidence', 'Synthetic test assertion',
                 '--register', 'email', ok=False)
        copy = self.root / 'renamed.txt'
        copy.write_bytes(path.read_bytes())
        with self.assertRaises(ValueError):
            human.add_source(self.store, copy, 'me', 'human', 'Synthetic test assertion', 'email')
        path.write_text('Changed text must not bypass revocation.')
        with self.assertRaises(ValueError):
            human.add_source(self.store, path, 'me', 'human', 'Synthetic test assertion', 'email')
        restored = human.add_source(self.store, path, 'me', 'human', 'Synthetic test assertion', 'email', restore=True)
        self.assertEqual(human.read_store(self.store)['sources'][restored['id']], restored)

    def test_unicode_abbreviations_decimal_and_paragraphs(self):
        text = 'Dr. Chan met Ms. Lee at 3.14 p.m. “你好！” Same paragraph.\nStill here.\n\n第二段。é 🐈\n'
        _, record = self.source(text=text)
        units = human.source_units(record)
        self.assertEqual([u['kind'] for u in units if u['kind'] == 'paragraph'], ['paragraph', 'paragraph'])
        self.assertEqual(units[0]['text'], text.split('\n\n')[0])
        self.assertEqual(units[1]['text'], '第二段。é 🐈')
        for unit in units:
            self.assertEqual(record['text'][unit['start']:unit['end']], unit['text'])

    def test_literal_sentence_assembly_from_two_multisentence_sources(self):
        _, first = self.source(name='one', text='Dr. Chan measured 3.14 volts. The result was stable.')
        _, second = self.source(name='two', text='We checked the reading. Ms. Lee confirmed it!')
        one = self.cli('units', '--source', first['id'])
        two = self.cli('units', '--source', second['id'])
        self.assertEqual([u['text'] for u in one if u['kind'] == 'sentence'],
                         ['Dr. Chan measured 3.14 volts.', 'The result was stable.'])
        self.assertEqual([u['text'] for u in two if u['kind'] == 'sentence'],
                         ['We checked the reading.', 'Ms. Lee confirmed it!'])
        selection = [{'source_id': second['id'], 'unit_id': 'p1.s2'},
                     {'source_id': first['id'], 'unit_id': 'p1.s1'}]
        output = self.root / 'sentences.txt'
        self.cli('assemble', '--selection', self.selection(selection), '--output', output, '--author', 'me')
        self.assertEqual(output.read_text(), 'Ms. Lee confirmed it!\n\nDr. Chan measured 3.14 volts.')
        self.assertTrue(self.cli('verify', '--output', output)['valid'])
        for record, units in [(first, one), (second, two)]:
            self.assertEqual(units, human.source_units(record))
            for unit in units:
                self.assertEqual(record['text'][unit['start']:unit['end']], unit['text'])
                self.assertEqual(unit['id'], unit['unit_id'])

    def test_sentence_boundaries_cjk_initials_abbreviations_and_decimals(self):
        cases = [
            ('你好。第二句！最后一句？', ['你好。', '第二句！', '最后一句？']),
            ('“你好！”她回答。', ['“你好！”', '她回答。']),
            ('J. R. Smith arrived. Dr. Chan left.', ['J. R. Smith arrived.', 'Dr. Chan left.']),
            ('Use e.g. apples and i.e. fruit. Then stop.',
             ['Use e.g. apples and i.e. fruit.', 'Then stop.']),
            ('Meet at 3.14 p.m. tomorrow. Bring 2.50.', ['Meet at 3.14 p.m. tomorrow.', 'Bring 2.50.']),
            ('Value is 3.14. Next value is 2.50.', ['Value is 3.14.', 'Next value is 2.50.']),
            ('First! Second? Third.', ['First!', 'Second?', 'Third.']),
            ("It's ready. Capt. Chan agreed.", ["It's ready.", 'Capt. Chan agreed.']),
        ]
        for index, (text, expected) in enumerate(cases):
            with self.subTest(text=text):
                _, record = self.source(name='boundary%d' % index, text=text)
                units = human.source_units(record)
                self.assertEqual([u['text'] for u in units if u['kind'] == 'sentence'], expected)
                self.assertEqual(units[0]['text'], text)
                for unit in units:
                    self.assertEqual(text[unit['start']:unit['end']], unit['text'])

    def test_ambiguous_sentence_segmentation_stays_paragraph(self):
        cases = ['We paused... Then left.', 'We met Acme Inc. It was useful.',
                 'It was 3 p.m. We left.', 'Hello. unfinished tail', '1. Numbered item.',
                 '“Hello?” she asked. We left.', 'He said “Hello. How are you?”',
                 'Use (carefully. This is an aside) here.', 'Lowercase. next clause.',
                 'Visit the U.S. Army. Then return.',
                 "He said 'Hello. How are you?'"]
        for index, text in enumerate(cases):
            with self.subTest(text=text):
                _, record = self.source(name='ambiguous%d' % index, text=text)
                units = human.source_units(record)
                self.assertEqual([(u['kind'], u['text']) for u in units], [('paragraph', text)])

    def test_cli_metadata_file_retains_parent_hash(self):
        parent = self.root / 'parent'
        parent.write_text('Synthetic parent')
        source = self.root / 'snapshot'
        source.write_text('Exact excerpt.')
        metadata = {'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes()),
                    'locator': {'line': 1}}
        metadata_path = self.root / 'metadata.json'
        metadata_path.write_text(json.dumps(metadata))
        record = self.cli('add', '--file', source, '--author', 'me', '--origin', 'attributed',
                          '--evidence', 'Assistance unknown', '--metadata', metadata_path)
        self.assertEqual(record['metadata'], metadata)
        parent.write_text('Changed parent')
        self.cli('profile', '--author', 'me', '--register', 'general', '--include-attributed', ok=False)

    def test_malformed_selections_and_no_overwrite(self):
        path, record = self.source()
        output = self.root / 'out'
        bad = [[], {}, [None], [{'source_id': record['id'], 'text': 'glue'}],
               [{'source_id': record['id'], 'unit_id': '../../bad'}],
               [{'source_id': record['id'], 'unit_id': 1}], [{'source_id': 'missing'}]]
        for selection in bad:
            self.cli('assemble', '--selection', self.selection(selection), '--output', output, ok=False)
            self.assertFalse(output.exists())
            self.assertFalse(Path(str(output) + '.human.json').exists())
        valid = self.selection([{'source_id': record['id']}])
        self.cli('assemble', '--selection', valid, '--output', path, ok=False)
        self.cli('assemble', '--selection', valid, '--output', self.store / 'fresh.json', ok=False)
        self.cli('assemble', '--selection', valid, '--output', output)
        before = output.read_bytes()
        self.cli('assemble', '--selection', valid, '--output', output, ok=False)
        self.assertEqual(output.read_bytes(), before)
        external = self.root / 'profile.json'
        self.cli('profile', '--author', 'me', '--register', 'email', '--output', external)
        self.cli('profile', '--author', 'me', '--register', 'email', '--output', external, ok=False)

    def test_sidecar_tampering(self):
        _, record = self.source()
        output = self.root / 'out'
        self.cli('assemble', '--selection', self.selection([{'source_id': record['id']}]), '--output', output)
        sidecar = Path(str(output) + '.human.json')
        original = json.loads(sidecar.read_bytes())
        for key, value in [('separator', 'glue'), ('inputs', {}), ('output_sha256', 'bad'),
                           ('selection', [{'source_id': record['id'], 'unit_id': 'missing'}])]:
            altered = dict(original, **{key: value})
            sidecar.write_text(json.dumps(altered))
            self.cli('verify', '--output', output, ok=False)

    def test_api_metadata_and_profile_versions(self):
        path = self.root / 'source'
        path.write_text('A synthetic example.')
        metadata = {'parent_source': {'path': '/fixture/mail.json', 'sha256': 'fixture-hash', 'locator': 'messages[2]'}}
        record = human.add_source(self.store, path, 'me', 'human', 'Synthetic assertion', metadata=metadata)
        self.assertEqual(record['metadata'], metadata)
        profile = human.build_profile(self.store, 'me', 'general')
        self.assertEqual(profile['examples'][0]['metadata'], metadata)
        self.assertEqual(profile['inputs'][record['id']], record['sha256'])
        self.source(name='second', register='general')
        later = human.build_profile(self.store, 'me', 'general')
        self.assertNotEqual(profile['input_hash'], later['input_hash'])
        self.assertNotEqual(profile['profile_path'], later['profile_path'])

    def test_parent_freshness_and_per_call_hash_cache(self):
        parent = self.root / 'mail.json'
        parent.write_text('Synthetic parent archive')
        metadata = {'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes()),
                    'locator': {'line': 2}}
        records = []
        for i in range(2):
            snapshot = self.root / ('snapshot%d.txt' % i)
            snapshot.write_text('Synthetic excerpt %d.' % i)
            records.append(human.add_source(self.store, snapshot, 'me', 'human',
                                            'Synthetic fixture assertion', 'email', metadata=metadata))
        selection = [{'source_id': r['id'], 'unit_id': 'p1'} for r in records]
        output = self.root / 'out'
        with mock.patch.object(human, '_file_hash', wraps=human._file_hash) as hashed:
            human.assemble(self.store, selection, output, 'me')
            self.assertEqual(hashed.call_count, 1)
        with mock.patch.object(human, '_file_hash', wraps=human._file_hash) as hashed:
            human.verify(self.store, output)
            self.assertEqual(hashed.call_count, 1)
        with mock.patch.object(human, '_file_hash', wraps=human._file_hash) as hashed:
            human.build_profile(self.store, 'me', 'email')
            self.assertEqual(hashed.call_count, 1)
        parent.write_text('Archive changed')
        self.cli('verify', '--output', output, ok=False)
        self.cli('profile', '--author', 'me', '--register', 'email', ok=False)
        self.cli('assemble', '--selection', self.selection(selection), '--output', self.root / 'new', ok=False)
        parent.unlink()
        self.cli('profile', '--author', 'me', '--register', 'email', ok=False)

    def anchored_source(self, body, text, anchor, name='anchored'):
        parent = self.root / (name + '.parent')
        parent.write_bytes(body.encode('utf-8'))
        snapshot = self.root / (name + '.txt')
        snapshot.write_bytes(text.encode('utf-8'))
        metadata = {'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes()),
                    'anchor': anchor}
        return parent, human.add_source(self.store, snapshot, 'me', 'human', 'Fixture assertion',
                                         'email', metadata=metadata)

    def test_anchor_unicode_offsets_and_original_assurance(self):
        text = '你好 🐈 e\u0301\r\nExact.'
        body = '🪷 ' + text + ' tail'
        for kind in ('text', 'json', 'jsonl'):
            anchor = {'kind': kind, 'start': 2, 'end': 2 + len(text)}
            native = body
            if kind != 'text':
                anchor['pointer'] = ['messages', 0, 'body']
                native = json.dumps({'messages': [{'body': body}]}, ensure_ascii=False)
            if kind == 'jsonl':
                anchor['line'] = 3
                native = '{}\n\n' + native + '\n'
            with self.subTest(kind=kind):
                _, record = self.anchored_source(native, text, anchor, name=kind)
                self.assertEqual(human._fresh(record), text)
                out = self.root / (kind + '.out')
                human.assemble(self.store, [{'source_id': record['id']}], out, 'me')
                result = self.cli('verify', '--output', out, '--require-anchors', '--author', 'me')
                self.assertTrue(result['original_mapping_verified'])
                self.assertTrue(result['mechanical_copy_verified'])
                self.assertEqual(result['original_anchor_status'], {record['id']: 'matched'})
                self.assertEqual(result['semantic_status'], 'not_evaluated')
                self.assertEqual(result['completion_status'], 'not_evaluated')
                self.assertIn('authorship', result['scope'])
        audit = self.cli('verify', '--require-anchors', '--author', 'me')
        self.assertEqual(len(audit['source_ids']), 3)
        self.assertIsNone(audit['mechanical_copy_verified'])

    def test_fabricated_excerpt_with_valid_parent_hash_rejected(self):
        native = json.dumps({'payload': {'role': 'user', 'content': [{'text': 'Actual user words.'}]}})
        # The fixture snapshot is self-consistent; only replay from the native parent exposes it.
        with self.assertRaisesRegex(ValueError, 'anchor text mismatch'):
            self.anchored_source(native, 'Invented quotation.',
                                 {'kind': 'json', 'pointer': ['payload', 'content', 0, 'text'],
                                  'start': 0, 'end': 18})
        self.assertEqual(human.read_store(self.store)['sources'], {})

    def test_broken_anchor_fails_all_consumers_and_stale_parent(self):
        parent, record = self.anchored_source(
            json.dumps({'user': 'Original.', 'assistant': 'Invented.'}), 'Original.',
            {'kind': 'json', 'pointer': ['user'], 'start': 0, 'end': 9})
        output = self.root / 'out'
        selection = [{'source_id': record['id']}]
        human.assemble(self.store, selection, output)
        profile = human.build_profile(self.store, 'me', 'email')
        data = human.read_store(self.store)
        data['sources'][record['id']]['metadata']['anchor']['pointer'] = ['assistant']
        (self.store / 'store.json').write_bytes(human.encoded(data))
        bad = data['sources'][record['id']]
        for operation in (
                lambda: human._fresh(bad), lambda: human.source_units(bad),
                lambda: human.assemble(self.store, selection, self.root / 'broken'),
                lambda: human.verify(self.store, output),
                lambda: human.verify(self.store, require_anchors=True),
                lambda: human.build_profile(self.store, 'me', 'email'),
                lambda: human._export_profile(self.store, profile, self.root / 'export')):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'anchor text mismatch'):
                operation()
        self.assertFalse((self.root / 'broken').exists())
        data['sources'][record['id']] = record
        (self.store / 'store.json').write_bytes(human.encoded(data))
        parent.write_text('Changed parent')
        with self.assertRaisesRegex(ValueError, 'Parent source changed'):
            human.verify(self.store, output)

    def test_anchor_validation_rejects_bad_bounds_pointer_types_and_lines(self):
        parent = self.root / 'parent'
        parent.write_text(json.dumps({'items': ['Exact.'], '0': 'Exact.'}))
        source = self.root / 'excerpt'
        source.write_text('Exact.')
        base = {'kind': 'json', 'pointer': ['items', 0], 'start': 0, 'end': 6}
        bad = [None, [], {}, dict(base, kind='xml'), dict(base, pointer='items/0'),
               dict(base, pointer=['items', -1]), dict(base, pointer=['items', True]),
               dict(base, pointer=['items', 1]), dict(base, pointer=['items', '0']),
               dict(base, pointer=[0]), dict(base, pointer=['items']),
               dict(base, pointer=['missing']), dict(base, pointer=['items', 0.0]),
               dict(base, start=-1), dict(base, start=True), dict(base, end=False),
               dict(base, start=1.0), dict(base, start=7), dict(base, end=7),
               dict(base, end='6'), dict(base, start=2, end=1),
               dict(base, kind='jsonl', line=0), dict(base, kind='jsonl', line=-1),
               dict(base, kind='jsonl', line=True), dict(base, kind='jsonl', line=1.0),
               dict(base, kind='jsonl', line=2)]
        for anchor in bad:
            with self.subTest(anchor=anchor), self.assertRaises(ValueError):
                human.add_source(self.store, source, 'me', 'human', 'Fixture', metadata={
                    'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes()),
                    'anchor': anchor})
        with self.assertRaisesRegex(ValueError, 'Parent path and hash'):
            human.add_source(self.store, source, 'me', 'human', 'Fixture', metadata={'anchor': base})

    def test_jsonl_wrong_role_field_or_line_does_not_match_user_quote(self):
        rows = [{'payload': {'role': role, 'content': [{'text': text}], 'other': 'Other field.'}}
                for role, text in [('assistant', 'Assistant words.'), ('user', 'User words.')]]
        native = '\n'.join(json.dumps(row) for row in rows)
        base = {'kind': 'jsonl', 'line': 2, 'pointer': ['payload', 'content', 0, 'text'],
                'start': 0, 'end': 11}
        for anchor in (dict(base, line=1), dict(base, pointer=['payload', 'other'])):
            with self.subTest(anchor=anchor), self.assertRaisesRegex(ValueError, 'anchor text mismatch'):
                self.anchored_source(native, 'User words.', anchor)
        # Matching text in an assistant field is mechanically anchored, never user-authorship proof.
        _, record = self.anchored_source(native, 'Assistant words.', dict(base, line=1, end=16))
        audit = human.verify(self.store, author='me', require_anchors=True)
        self.assertEqual(audit['original_anchor_status'][record['id']], 'matched')
        self.assertEqual(audit['evidence_status'], 'caller_assertion_not_independently_verified')

    def test_legacy_verify_qualifies_hash_only_and_require_anchors_fails(self):
        _, legacy = self.source()
        parent = self.root / 'unrelated-parent'
        parent.write_text('Unrelated archive, with no matching quotation.')
        snapshot = self.root / 'legacy-snapshot'
        snapshot.write_text('A fabricated old excerpt.')
        hash_only = human.add_source(self.store, snapshot, 'me', 'human', 'Fixture', metadata={
            'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes())})
        out = self.root / 'legacy.out'
        human.assemble(self.store, [{'source_id': r['id']} for r in (legacy, hash_only)], out)
        before = (self.store / 'store.json').read_bytes()
        result = self.cli('verify', '--output', out)
        self.assertTrue(result['valid'])
        self.assertFalse(result['original_mapping_verified'])
        self.assertEqual(result['original_anchor_status'], {
            legacy['id']: 'missing', hash_only['id']: 'parent_hash_only'})
        self.cli('verify', '--output', out, '--require-anchors', ok=False)
        self.cli('verify', '--require-anchors', '--author', 'me', ok=False)
        self.cli('verify', '--require-anchors', '--author', 'absent', ok=False)
        self.assertEqual((self.store / 'store.json').read_bytes(), before)

    def test_anchor_parent_parse_and_hash_cached_within_call(self):
        native = json.dumps({'body': 'Exact.'})
        for i in range(2):
            snapshot = self.root / ('copy%d' % i)
            snapshot.write_text('Exact.')
            parent = self.root / 'native.json'
            parent.write_text(native)
            human.add_source(self.store, snapshot, 'me', 'human', 'Fixture', 'email', metadata={
                'parent_path': str(parent), 'parent_sha256': human.digest(parent.read_bytes()),
                'anchor': {'kind': 'json', 'pointer': ['body'], 'start': 0, 'end': 6}})
        with mock.patch.object(human, '_file_hash', wraps=human._file_hash) as hashed, \
                mock.patch.object(human.json, 'loads', wraps=json.loads) as parsed:
            human.build_profile(self.store, 'me', 'email')
            self.assertEqual(hashed.call_count, 1)
            self.assertEqual(sum(call.args[0] == native for call in parsed.call_args_list), 1)
        checksum = human._file_hash(parent)
        def changed_after_hash(path):
            path.write_text(native + ' ')
            return checksum
        with mock.patch.object(human, '_file_hash', side_effect=changed_after_hash):
            with self.assertRaisesRegex(ValueError, 'changed while reading anchor'):
                human.build_profile(self.store, 'me', 'email')

    def test_repository_store_and_export_guards_without_repo_write(self):
        path, record = self.source()
        blocked = human.SKILL_ROOT / ('.private-test-' + self.root.name)
        self.assertFalse(blocked.exists())
        for operation in [
                lambda: human.add_source(blocked, path, 'me', 'human', 'Test'),
                lambda: human.build_profile(blocked, 'me', 'email'),
                lambda: human.forget(blocked, record['id']),
                lambda: human.assemble(blocked, [{'source_id': record['id']}], self.root / 'out'),
                lambda: human.build_profile(human.SKILL_ROOT, 'me', 'email')]:
            with self.assertRaisesRegex(ValueError, 'outside the installed HUMAN'):
                operation()
            self.assertFalse(blocked.exists())
        before = (self.store / 'store.json').read_bytes()
        self.cli('profile', '--author', 'me', '--register', 'email', '--output', blocked / 'profile.json', ok=False)
        self.assertFalse(blocked.exists())
        self.assertEqual((self.store / 'store.json').read_bytes(), before)
        self.assertFalse((self.store / 'profiles').exists())
        alias = self.root / 'repo-alias'
        alias.symlink_to(human.SKILL_ROOT, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'outside the installed HUMAN'):
            human.build_profile(alias / blocked.name, 'me', 'email')
        self.cli('profile', '--author', 'me', '--register', 'email', '--output', alias / blocked.name, ok=False)
        self.assertFalse(blocked.exists())

    def test_forget_reports_retained_original_snapshot_and_external_exports(self):
        parent = self.root / 'parent-mail.json'
        parent.write_text('Synthetic original archive')
        snapshot = self.root / 'snapshot.txt'
        snapshot.write_text('Synthetic imported excerpt.')
        record = human.add_source(self.store, snapshot, 'me', 'attributed', 'Unknown assistance', 'email',
                                  metadata={'parent_path': str(parent),
                                            'parent_sha256': human.digest(parent.read_bytes()),
                                            'locator': {'line': 1}})
        exported = self.root / 'external-profile.json'
        profile = self.cli('profile', '--author', 'me', '--register', 'email',
                           '--include-attributed', '--output', exported)
        result = self.cli('forget', '--source', record['id'])
        self.assertEqual(result['retained_source_paths'], [str(snapshot.resolve())])
        self.assertEqual(result['retained_parent_paths'], [str(parent)])
        self.assertEqual(result['retained_profile_exports'], [str(exported.resolve())])
        self.assertIn(profile['profile_path'], result['deleted_cached_profiles'])
        self.assertIn('not deleted', result['erasure_scope'])
        self.assertTrue(snapshot.exists())
        self.assertTrue(parent.exists())
        self.assertTrue(exported.exists())
        self.assertFalse(Path(profile['profile_path']).exists())
        self.assertEqual(human.read_store(self.store)['sources'], {})

    def test_parallel_cli_adds_preserve_updates(self):
        paths = []
        for i in range(6):
            path = self.root / ('parallel%d.txt' % i)
            path.write_text('Synthetic %d.' % i)
            paths.append(path)
        def add(path):
            return self.cli('add', '--file', path, '--author', 'me', '--origin', 'human', '--evidence', 'Test assertion')
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            records = list(executor.map(add, paths))
        self.assertEqual(len(self.cli('list')), 6)
        self.assertEqual(len({r['id'] for r in records}), 6)

    def test_missing_evidence_and_corrupt_store(self):
        path = self.root / 'source'
        path.write_text('Fixture.')
        self.cli('add', '--file', path, '--author', 'me', '--origin', 'human', ok=False)
        self.store.mkdir(exist_ok=True)
        (self.store / 'store.json').write_text('{broken')
        self.cli('list', ok=False)
        self.cli('add', '--file', path, '--author', 'me', '--origin', 'human', '--evidence', 'Test', ok=False)
        self.assertEqual((self.store / 'store.json').read_text(), '{broken')


if __name__ == '__main__':
    unittest.main()
