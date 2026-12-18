#!/usr/bin/env python3
"""Content-bound review for outbound calls. Receipts are local attestations, not authority."""
import argparse
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shlex
import sys
import tempfile
import time
import unicodedata

VERSION = 1
SEND = 'mcp__codex_apps__gmail_send_email'
DRAFT = 'mcp__codex_apps__gmail_send_draft'
DEFAULT_STORE = Path.home() / '.local/share/human/outbound'
CHECKS = ('recipient_relevance', 'internal_notes_separated', 'material_disclosures_preserved',
          'facts_and_commitments_supported', 'complete_content_reviewed')
REASONS = {'user_requested', 'required_disclosure', 'recipient_action', 'false_positive'}
RULES = {
    'draft-status': r'\bdraft for review\b|\bthis is (?:a draft|not final)\b|\bsubject to (?:internal )?approval\b|仅供审阅|尚未定稿|待内部审批',
    'internal-engineering': r'(?:长线路|长距离|压降).{0,16}(?:校核|复核|重新计算)|\b(?:recalculat\w*|recheck\w*).{0,40}(?:voltage.drop|long DC)|\b(?:voltage.drop|long DC).{0,40}(?:recalculat\w*|recheck\w*)',
    'agent-process': r'\b(?:I|we) (?:have not|haven.t|still need to) (?:verified|verify|checked|check|completed|complete)\b|\bnot (?:fully )?(?:verified|validated)\b|尚未核实|仍需验证',
}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def write_private(path, value):
    path = Path(path).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if path.is_relative_to(repo):
        raise ValueError('Keep outbound content and reviews outside the installed skill repository')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    return json.loads(Path(path).read_text(), object_pairs_hook=unique)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def strings(value, location='input'):
    if isinstance(value, str):
        yield location, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, location + '.' + key)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from strings(item, location + '.' + str(i))


def snapshot(tool, arguments, cwd):
    if not isinstance(tool, str) or not tool.strip() or not isinstance(arguments, dict):
        raise ValueError('Need an exact tool name and JSON object arguments')
    cwd = Path(cwd).resolve()
    attachments = []
    paths = arguments.get('attachment_files') or []
    if not isinstance(paths, list) or any(not isinstance(p, str) for p in paths):
        raise ValueError('attachment_files must be a list of local paths')
    for name in paths:
        path = Path(name).expanduser()
        path = (cwd / path).resolve() if not path.is_absolute() else path.resolve()
        if not path.is_file() or path.stat().st_size > 50_000_000:
            raise ValueError('Missing or oversized attachment; limit is 50 MB per file')
        raw = path.read_bytes()
        if len(raw) > 50_000_000:
            raise ValueError('Attachment exceeds 50 MB')
        attachments.append({'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest()})
    repo = Path(__file__).resolve().parents[1]
    policies = [Path(__file__).resolve(), repo / 'SKILL.md', repo / 'references/outbound.md']
    return {'version': VERSION, 'tool': tool, 'arguments': arguments, 'attachments': attachments,
            'policy_sha256': digest({str(p.relative_to(repo)): hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in policies})}


def inspect(tool, arguments, cwd):
    snap = snapshot(tool, arguments, cwd)
    texts = list(strings(arguments))
    manual = []
    incomplete = []
    if tool == DRAFT:
        incomplete.append('Saved draft content is remote and mutable. Read it back and prepare an explicit full-content send_email call for review.')
    if arguments.get('reply_message_id'):
        incomplete.append('Automatic parent quotation is not present in these arguments. Include inspected quoted content explicitly instead.')
    for location, value in texts:
        if location.endswith('.base64_url_content') and value:
            manual.append(location)
    for item in snap['attachments']:
        path = Path(item['path'])
        if path.suffix.lower() in ('.txt', '.md', '.csv', '.json', '.html', '.xml'):
            try:
                texts.append((item['path'], path.read_text(encoding='utf-8')))
            except UnicodeError:
                manual.append(item['path'])
        else:
            manual.append(item['path'])
    findings = []
    for location, text in texts:
        parser = VisibleText()
        parser.feed(text)
        normalized = unicodedata.normalize('NFKC', ''.join(parser.parts))
        normalized = re.sub(r'[\u200b-\u200f\ufeff]', '', normalized)
        for rule, pattern in RULES.items():
            for match in re.finditer(pattern, normalized, re.I | re.S):
                row = {'rule': rule, 'location': location, 'quote': match.group()}
                row['id'] = digest([row, match.start()])
                findings.append(row)
    return {'version': VERSION, 'fingerprint': digest(snap), 'snapshot': snap,
            'findings': findings, 'manual_review': sorted(set(manual)), 'incomplete': incomplete,
            'semantic_review_required': True}


def validate_review(scan, review):
    if not isinstance(review, dict) or type(review.get('version')) is not int or review['version'] != VERSION:
        raise ValueError('Review needs version 1')
    if scan['incomplete']:
        raise ValueError('; '.join(scan['incomplete']))
    if review.get('fingerprint') != scan['fingerprint'] or review.get('verdict') != 'pass':
        raise ValueError('Review must pass for the exact current content fingerprint')
    for key in ('reviewer', 'request', 'rationale'):
        if not isinstance(review.get(key), str) or not review[key].strip():
            raise ValueError('Review requires substantive ' + key)
    checks = review.get('checks')
    if not isinstance(checks, dict) or set(checks) != set(CHECKS) or any(checks[k] is not True for k in CHECKS):
        raise ValueError('Every contextual review check must pass')
    dispositions = review.get('dispositions')
    if not isinstance(dispositions, list):
        raise ValueError('Review requires finding dispositions')
    expected = {row['id'] for row in scan['findings']}
    seen = set()
    for row in dispositions:
        if (not isinstance(row, dict) or row.get('id') not in expected or row['id'] in seen
                or row.get('reason') not in REASONS
                or not isinstance(row.get('evidence'), str) or not row['evidence'].strip()):
            raise ValueError('Each retained finding needs a unique ID, allowed reason and concrete evidence')
        seen.add(row['id'])
    if seen != expected:
        raise ValueError('Resolve every flagged passage, or remove it and review the revised content')
    manual = review.get('manual_review')
    if not isinstance(manual, list):
        raise ValueError('Review requires manual_review entries')
    covered = set()
    for row in manual:
        if (not isinstance(row, dict) or row.get('location') not in scan['manual_review']
                or row['location'] in covered or not isinstance(row.get('evidence'), str)
                or not row['evidence'].strip()):
            raise ValueError('Manual content review requires each exact location and readback evidence')
        covered.add(row['location'])
    if covered != set(scan['manual_review']):
        raise ValueError('Inspect all binary/encoded attachments and record readback evidence')


def attest(scan, review, store, ttl=3600):
    validate_review(scan, review)
    if not 1 <= ttl <= 86400:
        raise ValueError('Review lifetime must be between 1 and 86400 seconds')
    receipt = {'version': VERSION, 'fingerprint': scan['fingerprint'], 'review': review,
               'created': time.time(), 'expires': time.time() + ttl,
               'assurance': 'local-review-attestation'}
    write_private(Path(store) / (scan['fingerprint'] + '.json'), receipt)
    return receipt


def gate(tool, arguments, cwd, store):
    scan = inspect(tool, arguments, cwd)
    if scan['incomplete']:
        raise ValueError('; '.join(scan['incomplete']))
    path = Path(store) / (scan['fingerprint'] + '.json')
    if not path.exists():
        guide = Path(__file__).resolve().parents[1] / 'references/outbound.md'
        raise ValueError('No current HUMAN review. Save the exact tool arguments outside the skill repo; run scan, review the full content, then record-review. Retry this send after correction. Instructions: ' + str(guide))
    receipt = load(path)
    if (not isinstance(receipt, dict)
            or type(receipt.get('version')) is not int or receipt['version'] != VERSION
            or receipt.get('fingerprint') != scan['fingerprint']
            or type(receipt.get('expires')) not in (int, float)
            or type(receipt.get('created')) not in (int, float)
            or not receipt['created'] <= time.time() < receipt['expires']
            or not 0 < receipt['expires'] - receipt['created'] <= 86400):
        raise ValueError('Invalid or expired HUMAN review; review the current content again')
    validate_review(scan, receipt.get('review'))
    return {'allowed': True, 'fingerprint': scan['fingerprint'],
            'assurance': 'local-review-attestation'}


def hook(payload, tools, store):
    if not isinstance(payload, dict):
        raise ValueError('Hook event must be a JSON object')
    # An unmatched tool/event must never depend on review-store availability.
    if payload.get('hook_event_name') != 'PreToolUse' or payload.get('tool_name') not in tools:
        return {}
    try:
        gate(payload['tool_name'], payload.get('tool_input'), payload.get('cwd', os.getcwd()), store)
        return {}  # Do not grant or override native authorization.
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                      'permissionDecisionReason': 'HUMAN outbound: ' + str(exc)}}


def install(config, tools, store):
    config = Path(config).expanduser()
    data = load(config) if config.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get('hooks', {}), dict):
        raise ValueError('Invalid hook configuration')
    command = shlex.join([sys.executable, str(Path(__file__).resolve()), '--store', str(Path(store).expanduser().resolve()), 'hook'] +
                         [x for tool in tools for x in ('--tool', tool)])
    entries = data.setdefault('hooks', {}).setdefault('PreToolUse', [])
    if not isinstance(entries, list):
        raise ValueError('PreToolUse hooks must be a list')
    entry = {'matcher': '|'.join(re.escape(t) for t in tools), 'hooks': [
        {'type': 'command', 'command': command, 'timeout': 15,
         'statusMessage': 'HUMAN outbound review'}]}
    if entry not in entries:
        if config.exists():
            backup = config.with_name(config.name + '.human-backup-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
            write_private(backup, load(config))
        entries.append(entry)
        write_private(config, data)
    return {'config': str(config.resolve()), 'tools': tools, 'activation': 'configured; host trust and native event coverage must be verified separately'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, default=DEFAULT_STORE)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('scan', 'record-review', 'check'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--tool', required=True)
        cmd.add_argument('--input', type=Path, required=True)
        cmd.add_argument('--cwd', type=Path, default=Path.cwd())
        if name == 'record-review':
            cmd.add_argument('--review', type=Path, required=True)
            cmd.add_argument('--ttl', type=int, default=3600)
    cmd = sub.add_parser('hook')
    cmd.add_argument('--tool', action='append', required=True)
    cmd = sub.add_parser('install-hook')
    cmd.add_argument('--config', type=Path, default=Path.home() / '.codex/hooks.json')
    cmd.add_argument('--tool', action='append', default=None)
    args = parser.parse_args()
    try:
        if args.command == 'hook':
            result = hook(json.load(sys.stdin), args.tool, args.store)
        elif args.command == 'install-hook':
            result = install(args.config, args.tool or [SEND, DRAFT], args.store)
        else:
            raw = load(args.input)
            if args.command == 'check':
                result = gate(args.tool, raw, args.cwd, args.store)
            else:
                scan = inspect(args.tool, raw, args.cwd)
                result = scan if args.command == 'scan' else attest(scan, load(args.review), args.store, args.ttl)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        # Malformed matching input must not silently pass through the hook.
        if args.command == 'hook':
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                  'permissionDecision': 'deny', 'permissionDecisionReason': 'HUMAN outbound: invalid event or configuration'}}))
            return 0
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
