"""Outbound review tests: synthetic messages only; no remote mail calls."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import human_outbound as outbound


class OutboundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-outbound-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.store = self.root / 'reviews'
        self.args = {'to': ['supplier@example.test'], 'cc': [], 'bcc': [],
                     'subject': 'Synthetic cable RFQ',
                     'body': 'Synthetic fixture: please quote 10 mm² cable.',
                     'attachment_files': []}

    def scan(self, args=None, tool=None):
        return outbound.inspect(tool or outbound.SEND,
                                self.args if args is None else args, self.root)

    def review(self, scan):
        return {'version': 1, 'fingerprint': scan['fingerprint'], 'verdict': 'pass',
                'reviewer': 'synthetic-fixture-reviewer',
                'request': 'Synthetic test request for cable pricing.',
                'rationale': 'Synthetic fixture read in full against the test request.',
                'checks': {key: True for key in outbound.CHECKS},
                'dispositions': [], 'manual_review': []}

    def approve(self, args=None, tool=None):
        scan = self.scan(args, tool)
        review = self.review(scan)
        outbound.attest(scan, review, self.store)
        return scan, review

    def payload(self):
        return {'hook_event_name': 'PreToolUse', 'tool_name': outbound.SEND,
                'tool_input': self.args, 'cwd': str(self.root)}

    def cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, '-B', str(SCRIPTS / 'human_outbound.py'),
                               '--store', str(self.store), *map(str, args)],
                              input=stdin, text=True, capture_output=True, timeout=20,
                              cwd=self.root)

    def test_exact_chinese_rfq_disclaimers(self):
        args = dict(self.args, body='Synthetic RFQ：请报价10 mm²电缆。DC长线路须重新校核。仅供审阅。尚未核实。')
        findings = self.scan(args)['findings']
        self.assertEqual({(f['rule'], f['quote']) for f in findings}, {
            ('internal-engineering', '长线路须重新校核'),
            ('draft-status', '仅供审阅'), ('agent-process', '尚未核实')})
        self.assertTrue(all(f['location'] == 'input.body' for f in findings))
        self.assertEqual(len({f['id'] for f in findings}), 3)

    def test_clean_email_requires_contextual_review(self):
        scan = self.scan()
        self.assertEqual(scan['findings'], [])
        self.assertTrue(scan['semantic_review_required'])
        with self.assertRaises(ValueError):
            outbound.gate(outbound.SEND, self.args, self.root, self.store)
        for key in outbound.CHECKS:
            with self.subTest(check=key):
                review = self.review(scan)
                review['checks'][key] = False
                with self.assertRaises(ValueError):
                    outbound.attest(scan, review, self.store)
        for key in ('reviewer', 'request', 'rationale'):
            with self.subTest(required=key):
                review = self.review(scan)
                review[key] = ' '
                with self.assertRaises(ValueError):
                    outbound.validate_review(scan, review)

    def test_fresh_review_allows_exact_call(self):
        scan, _ = self.approve()
        result = outbound.gate(outbound.SEND, self.args, self.root, self.store)
        self.assertTrue(result['allowed'])
        self.assertEqual(result['fingerprint'], scan['fingerprint'])
        self.assertEqual(result['assurance'], 'local-review-attestation')

    def test_changed_send_fields_invalidate_receipt(self):
        self.approve()
        changes = {'body': 'A changed synthetic body.', 'subject': 'Changed RFQ',
                   'to': ['other@example.test'], 'cc': ['copy@example.test'],
                   'bcc': ['blind@example.test'], 'reply_message_id': 'synthetic-parent',
                   'base64_url_content': 'U3ludGhldGljIGNvbnRlbnQ='}
        for field, value in changes.items():
            with self.subTest(field=field):
                args = copy.deepcopy(self.args)
                args[field] = value
                with self.assertRaises(ValueError):
                    outbound.gate(outbound.SEND, args, self.root, self.store)

    def test_attachment_bytes_and_name_invalidate_receipt(self):
        path = self.root / 'synthetic.txt'
        path.write_text('Synthetic attachment version one.')
        self.args['attachment_files'] = [path.name]
        self.approve()
        path.write_text('Synthetic attachment version two.')
        with self.assertRaises(ValueError):
            outbound.gate(outbound.SEND, self.args, self.root, self.store)
        path.write_text('Synthetic attachment version one.')
        renamed = self.root / 'renamed.txt'
        renamed.write_bytes(path.read_bytes())
        args = dict(self.args, attachment_files=[renamed.name])
        with self.assertRaises(ValueError):
            outbound.gate(outbound.SEND, args, self.root, self.store)
        path.unlink()
        with self.assertRaises(ValueError):
            self.scan()

    def test_expired_future_and_invalid_receipt_fields(self):
        scan, _ = self.approve()
        path = self.store / (scan['fingerprint'] + '.json')
        original = json.loads(path.read_text())
        cases = [{'expires': original['created'] - 1},
                 {'created': original['expires'] + 1}, {'expires': 'tomorrow'},
                 {'created': None}, {'version': True}, {'fingerprint': 'wrong'},
                 {'expires': original['created'] + 86401}, {'review': {}},
                 {'expires': float('nan')}, {'expires': float('inf')}]
        for change in cases:
            with self.subTest(change=change):
                path.write_text(json.dumps(dict(original, **change)))
                with self.assertRaises(ValueError):
                    outbound.gate(outbound.SEND, self.args, self.root, self.store)
        path.write_text('{"version":1,"version":1}')
        with self.assertRaises(ValueError):
            outbound.gate(outbound.SEND, self.args, self.root, self.store)
        path.write_text('{broken')
        self.assertEqual(outbound.hook(self.payload(), [outbound.SEND], self.store)
                         ['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_malformed_receipt_root_denies_matching_hook(self):
        scan, _ = self.approve()
        path = self.store / (scan['fingerprint'] + '.json')
        for value in ([], None, 'synthetic corrupt receipt', 7):
            with self.subTest(value=value):
                path.write_text(json.dumps(value))
                result = outbound.hook(self.payload(), [outbound.SEND], self.store)
                self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_cli_malformed_receipt_returns_structured_denial(self):
        scan, _ = self.approve()
        path = self.store / (scan['fingerprint'] + '.json')
        path.write_text('[]')
        result = self.cli('hook', '--tool', outbound.SEND,
                          stdin=json.dumps(self.payload()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_review_lifetime_limits(self):
        scan = self.scan()
        for ttl in (0, -1, 86401):
            with self.subTest(ttl=ttl), self.assertRaises(ValueError):
                outbound.attest(scan, self.review(scan), self.store, ttl=ttl)
        self.assertFalse(self.store.exists())

    def test_remote_draft_and_automatic_quote_cannot_be_attested(self):
        for tool, args in ((outbound.DRAFT, {'draft_id': 'synthetic-draft'}),
                           (outbound.SEND, dict(self.args, reply_message_id='synthetic-parent'))):
            with self.subTest(tool=tool):
                scan = self.scan(args, tool)
                self.assertTrue(scan['incomplete'])
                with self.assertRaises(ValueError):
                    outbound.attest(scan, self.review(scan), self.store)

    def test_retained_necessary_disclosure_requires_valid_disposition(self):
        args = dict(self.args, body='Synthetic fixture: subject to approval.')
        scan = self.scan(args)
        self.assertTrue(scan['findings'])
        review = self.review(scan)
        good = {'id': scan['findings'][0]['id'], 'reason': 'required_disclosure',
                'evidence': 'Synthetic contract condition must be disclosed to recipient.'}
        for rows in ([], [dict(good, reason='remove')], [dict(good, evidence=' ')],
                     [dict(good, id='unknown')], [good, good]):
            with self.subTest(rows=rows):
                review['dispositions'] = rows
                with self.assertRaises(ValueError):
                    outbound.validate_review(scan, review)
        review['dispositions'] = [good]
        outbound.attest(scan, review, self.store)
        self.assertTrue(outbound.gate(outbound.SEND, args, self.root, self.store)['allowed'])

    def test_binary_and_encoded_content_require_manual_readback(self):
        attachment = self.root / 'synthetic.bin'
        attachment.write_bytes(b'\x00\xffsynthetic binary fixture')
        args = dict(self.args, attachment_files=[attachment.name], base64_url_content='U3ludGhldGlj')
        scan = self.scan(args)
        self.assertEqual(set(scan['manual_review']), {str(attachment), 'input.base64_url_content'})
        review = self.review(scan)
        for entries in ([], [{'location': 'unknown', 'evidence': 'Fixture'}],
                        [{'location': loc, 'evidence': ' '} for loc in scan['manual_review']]):
            with self.subTest(entries=entries):
                review['manual_review'] = entries
                with self.assertRaises(ValueError):
                    outbound.validate_review(scan, review)
        review['manual_review'] = [{'location': loc, 'evidence': 'Synthetic readback inspected.'}
                                 for loc in scan['manual_review']]
        outbound.attest(scan, review, self.store)
        self.assertTrue(outbound.gate(outbound.SEND, args, self.root, self.store)['allowed'])
        changed = dict(args, base64_url_content='Q2hhbmdlZA==')
        with self.assertRaises(ValueError):
            outbound.gate(outbound.SEND, changed, self.root, self.store)

    def test_html_entities_split_tags_and_zero_width_do_not_hide_flags(self):
        for body in ('仅供&#23457;阅', '仅供<b>审</b>阅', '仅\u200b供\ufeff审阅',
                     '<p>draft <span>for</span> review</p>'):
            with self.subTest(body=body):
                self.assertIn('draft-status', {f['rule'] for f in self.scan(dict(self.args, body=body))['findings']})

    def test_text_attachment_is_scanned(self):
        path = self.root / 'synthetic.html'
        path.write_text('DC长线路须重新校核')
        scan = self.scan(dict(self.args, attachment_files=[path.name]))
        self.assertEqual(scan['manual_review'], [])
        self.assertEqual(scan['findings'][0]['location'], str(path))
        self.assertEqual(scan['findings'][0]['rule'], 'internal-engineering')

    def test_unrelated_hooks_do_not_touch_store_or_grant_permission(self):
        for payload in ({}, {'hook_event_name': 'PostToolUse', 'tool_name': outbound.SEND},
                        {'hook_event_name': 'PreToolUse', 'tool_name': 'unrelated_tool'}):
            with self.subTest(payload=payload), mock.patch.object(outbound, 'gate', side_effect=AssertionError('store touched')):
                self.assertEqual(outbound.hook(payload, [outbound.SEND], self.store), {})
        self.assertFalse(self.store.exists())

    def test_matching_hook_denies_then_retry_after_review_does_not_grant_permission(self):
        denied = outbound.hook(self.payload(), [outbound.SEND], self.store)
        output = denied['hookSpecificOutput']
        self.assertEqual(output['permissionDecision'], 'deny')
        self.assertIn('Retry', output['permissionDecisionReason'])
        self.approve()
        self.assertEqual(outbound.hook(self.payload(), [outbound.SEND], self.store), {})
        self.args['body'] += ' Changed.'
        self.assertEqual(outbound.hook(self.payload(), [outbound.SEND], self.store)
                         ['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_installer_idempotent_preserves_hooks_and_original_backup(self):
        for hooks in ({'Stop': [{'hooks': [{'type': 'command', 'command': 'synthetic-stop'}]}]},
                      {'PreToolUse': [], 'Stop': []},
                      {'PreToolUse': [{'matcher': 'other', 'hooks': []}]}):
            with self.subTest(hooks=hooks):
                folder = self.root / str(len(list(self.root.iterdir())))
                folder.mkdir()
                config = folder / 'hooks.json'
                original = {'synthetic_setting': True, 'hooks': hooks}
                config.write_text(json.dumps(original))
                outbound.install(config, [outbound.SEND, outbound.DRAFT], self.store)
                installed = config.read_bytes()
                backups = list(folder.glob('hooks.json.human-backup-*'))
                self.assertEqual(len(backups), 1)
                self.assertEqual(json.loads(backups[0].read_text()), original)
                data = json.loads(installed)
                self.assertTrue(data['synthetic_setting'])
                for event, entries in hooks.items():
                    self.assertEqual(data['hooks'][event][:len(entries)], entries)
                outbound.install(config, [outbound.SEND, outbound.DRAFT], self.store)
                self.assertEqual(config.read_bytes(), installed)
                self.assertEqual(list(folder.glob('hooks.json.human-backup-*')), backups)

    def test_cli_scan_record_check_hook_and_stale_workflow(self):
        source, review_path = self.root / 'input.json', self.root / 'review.json'
        source.write_text(json.dumps(self.args))
        common = ['--tool', outbound.SEND, '--input', source, '--cwd', self.root]
        missing = self.cli('check', *common)
        self.assertNotEqual(missing.returncode, 0)
        scanned = self.cli('scan', *common)
        self.assertEqual(scanned.returncode, 0, scanned.stderr)
        scan = json.loads(scanned.stdout)
        review_path.write_text(json.dumps(self.review(scan)))
        recorded = self.cli('record-review', *common, '--review', review_path)
        self.assertEqual(recorded.returncode, 0, recorded.stderr)
        checked = self.cli('check', *common)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertTrue(json.loads(checked.stdout)['allowed'])
        hook = self.cli('hook', '--tool', outbound.SEND, stdin=json.dumps(self.payload()))
        self.assertEqual(hook.returncode, 0, hook.stderr)
        self.assertEqual(json.loads(hook.stdout), {})
        self.args['subject'] += ' changed'
        source.write_text(json.dumps(self.args))
        self.assertNotEqual(self.cli('check', *common).returncode, 0)
        denied = self.cli('hook', '--tool', outbound.SEND, stdin=json.dumps(self.payload()))
        self.assertEqual(denied.returncode, 0, denied.stderr)
        self.assertEqual(json.loads(denied.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')


    def test_deeply_nested_event_and_receipt_return_structured_denial(self):
        nested = '[' * 1200 + '0' + ']' * 1200
        event = ('{"hook_event_name":"PreToolUse","tool_name":"' + outbound.SEND
                 + '","tool_input":{"extra":' + nested + '}}')
        result = self.cli('hook', '--tool', outbound.SEND, stdin=event)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertNotIn('Traceback', result.stderr)
        scan, _ = self.approve()
        (self.store / (scan['fingerprint'] + '.json')).write_text(nested)
        result = self.cli('hook', '--tool', outbound.SEND, stdin=json.dumps(self.payload()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')


if __name__ == '__main__':
    unittest.main()
