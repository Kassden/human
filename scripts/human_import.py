#!/usr/bin/env python3
"""Bounded import of attributed email/chat candidates; never certify human origin."""
import argparse
from collections import Counter
from email.utils import parseaddr
import hashlib
import json
import os
from pathlib import Path
import re
import sys

PACKETS = re.compile(r'<(?:skill|environment_context|hook_prompt|subagent_notification|system|developer)\b|```|^\s*>', re.I | re.M)
QUOTED = re.compile(r'^\s*(?:On [^\n]{1,300}(?:\n[^\n]{0,300}){0,3}wrote:|Le [^\n]{1,300}(?:\n[^\n]{0,300}){0,3}écrit\s*:|在[^\n]{1,300}(?:\n[^\n]{0,300}){0,3}写道\s*[:：]|From\s*:|De\s*:|Sent\s*:|发件人\s*[:：]|寄件者\s*[:：]|-{2,}\s*(?:Original Message|Forwarded message)|Begin forwarded message|--\s*$|_{5,})', re.I | re.M)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def digest_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def private_store(path):
    store = Path(path).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if store == repo or repo in store.parents:
        raise ValueError('personal store must be outside the skill repository')
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    return store


def freeze_conversation(store, source):
    """Pin a completed-record prefix of an actively appended native rollout."""
    source = Path(source).resolve()
    with source.open('rb') as stream:
        raw = stream.read(source.stat().st_size)
    # An append may be mid-record. Never accept a partial JSON line as a snapshot.
    if raw and not raw.endswith(b'\n'):
        raw = raw[:raw.rfind(b'\n') + 1]
    root = private_store(store) / 'source-archives'
    root.mkdir(exist_ok=True, mode=0o700)
    target = root / (hashlib.sha256(raw).hexdigest() + '.jsonl')
    if target.exists():
        if target.read_bytes() != raw:
            raise ValueError('changed conversation snapshot')
    else:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(raw)
    return target


def current_segment(text):
    """Keep only a conservative current-message prefix with source offsets."""
    if not isinstance(text, str):
        return '', 0, 0
    match = QUOTED.search(text)
    end = match.start() if match else len(text)
    prefix = text[:end]
    # A quote may be inline after an apparent blank line; don't salvage mixed lines.
    lines = prefix.splitlines(keepends=True)
    kept = []
    for line in lines:
        if line.lstrip().startswith('>'):
            break
        kept.append(line)
    prefix = ''.join(kept)
    start = len(prefix) - len(prefix.lstrip())
    end = len(prefix.rstrip())
    return prefix[start:end], start, end


def email_candidates(records, senders, limit):
    allowed = {s.casefold() for s in senders}
    seen = set()
    counts = Counter()
    result = []
    # Normalization files can repeat native messages across sources. Choose the
    # latest bounded distinct eligible bodies, retaining each original locator.
    for index, row in sorted(enumerate(records), key=lambda pair: str(pair[1].get('date', '')), reverse=True):
        counts['examined'] += 1
        sender = parseaddr(str(row.get('sender', '')))[1].casefold()
        if sender not in allowed:
            counts['other_sender'] += 1
            continue
        if str(row.get('auto_submitted') or '').casefold() not in ('', 'no', 'false'):
            counts['automated'] += 1
            continue
        if not row.get('body_complete') or not row.get('current_text_available'):
            counts['incomplete_or_missing_current_text'] += 1
            continue
        text, start, end = current_segment(row.get('current_text', ''))
        if not text or len(text) > 12000 or PACKETS.search(text):
            counts['empty_oversized_or_mixed'] += 1
            continue
        key = digest_text(text)
        if key in seen:
            counts['duplicate_body'] += 1
            continue
        seen.add(key)
        if len(result) >= limit:
            counts['eligible_beyond_limit'] += 1
            continue
        result.append({'text': text, 'uri': row.get('url') or row.get('source_id') or '',
                       'metadata': {'anchor': {'kind': 'json', 'pointer': [index, 'current_text'],
                                               'start': start, 'end': end},
                                    'locator': {'source_id': row.get('source_id'),
                                               'field': 'current_text', 'start': start, 'end': end},
                                    'sender': sender, 'date': row.get('date'),
                                    'thread_id': row.get('thread_id'),
                                    'native_source_locations': row.get('all_source_locations', []),
                                    'assistance': 'unknown', 'attribution': 'exact sender alias, current-message segment'}})
    counts['selected'] = len(result)
    return result, dict(counts)


def conversation_candidates(path, limit):
    seen = set()
    candidates = []
    counts = Counter()
    with Path(path).open(encoding='utf-8') as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get('type') != 'response_item':
                continue
            payload = row.get('payload', {})
            if payload.get('type') != 'message' or payload.get('role') != 'user':
                continue
            for part, item in enumerate(payload.get('content', [])):
                if not isinstance(item, dict) or item.get('type') not in ('input_text', 'text'):
                    continue
                text = item.get('text', '')
                counts['user_parts_examined'] += 1
                if not isinstance(text, str) or not text.strip() or len(text) > 2500 or PACKETS.search(text):
                    counts['packet_quoted_oversized_or_empty'] += 1
                    continue
                if '\n\n' in text or QUOTED.search(text) or re.search(r'^\s*[-*]\s', text, re.M):
                    counts['ambiguous_multiline_or_forward'] += 1
                    continue
                start, end = len(text) - len(text.lstrip()), len(text.rstrip())
                snippet = text[start:end]
                key = digest_text(snippet)
                if key in seen:
                    counts['duplicate_body'] += 1
                    continue
                seen.add(key)
                candidates.append({'text': snippet, 'uri': f'{Path(path).resolve()}#line={line_no}&part={part}',
                                   'metadata': {'anchor': {'kind': 'jsonl', 'line': line_no,
                                                           'pointer': ['payload', 'content', part, 'text'],
                                                           'start': start, 'end': end},
                                                'locator': {'line': line_no, 'part': part, 'start': start, 'end': end},
                                                'assistance': 'unknown', 'attribution': 'user-role candidate, not authorship proof'}})
    # Recent pieces are more relevant; this is a bounded seed, not a census.
    selected = candidates[-limit:]
    counts['eligible_before_limit'] = len(candidates)
    counts['selected'] = len(selected)
    return selected, dict(counts)


def ingest(store, source, author, register, candidates, counts):
    from human import add_source, read_store, _fresh
    store, source = private_store(store), Path(source).resolve()
    if not author.strip():
        raise ValueError('author must be nonempty')
    snapshots = store / 'imports'
    snapshots.mkdir(mode=0o700, exist_ok=True)
    parent_hash = sha(source)
    ids = []
    existing = read_store(store)
    by_text = {(r['author'], r['register'], r['text']): r for r in existing['sources'].values()}
    forgotten_hashes = {h for item in existing['forgotten'].values() for h in item.get('content_hashes', [])}
    freshness_cache = {}
    counts = dict(counts, candidate_count=len(candidates), reused_existing=0, forgotten_skipped=0)
    for item in candidates:
        # Preserve the first immutable provenance across later rollout snapshots.
        # A new snapshot URI must not duplicate old examples or undo a revocation.
        if digest_text(item['text']) in forgotten_hashes:
            counts['forgotten_skipped'] += 1
            continue
        old = by_text.get((author, register, item['text']))
        if old is not None:
            _fresh(old, freshness_cache)
            if old['id'] not in ids:
                ids.append(old['id'])
            counts['reused_existing'] += 1
            continue
        target = snapshots / (digest_text(item['text']) + '.txt')
        if target.exists():
            if target.read_text() != item['text']:
                raise ValueError('snapshot hash collision or changed snapshot')
        else:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                out.write(item['text'])
        meta = dict(item['metadata'], parent_path=str(source), parent_sha256=parent_hash,
                    import_kind=register, origin_limit='attribution does not establish unaided human authorship')
        record = add_source(store, target, author=author, origin='attributed',
                            evidence='Explicit source attribution; unaided human authorship not established',
                            register=register, uri=item['uri'], metadata=meta, _cache=freshness_cache)
        ids.append(record['source_id'])
        by_text[(author, register, item['text'])] = record
    counts['selected'] = len(ids)
    report = {'version': 1, 'author': author, 'register': register, 'source_path': str(source),
              'source_sha256': parent_hash, 'source_ids': ids, 'coverage': counts,
              'origin': 'attributed', 'scope': 'New sources are attributed; existing reviewed qualifications preserved. Bounded candidate import, not complete corpus.'}
    report_path = store / ('import-' + register + '-' + digest_text(author + str(source))[:16] + '.json')
    # Reports are derived and replaceable; source/store data is maintained by the helper.
    fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as out:
        json.dump(report, out, indent=2, ensure_ascii=False)
        out.write('\n')
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--store', default='~/.local/share/human')
    sub = p.add_subparsers(dest='command', required=True)
    for cmd in ('emails', 'conversation'):
        c = sub.add_parser(cmd)
        c.add_argument('--file', required=True)
        c.add_argument('--author', required=True)
        c.add_argument('--limit', type=int, default=30)
        if cmd == 'emails':
            c.add_argument('--sender', action='append', required=True)
    args = p.parse_args(argv)
    if not 1 <= args.limit <= 500:
        p.error('--limit must be between 1 and 500')
    try:
        source = Path(args.file).expanduser().resolve()
        if args.command == 'emails':
            records = json.loads(source.read_text())
            if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
                raise ValueError('expected a normalized-message array')
            candidates, counts = email_candidates(records, args.sender, args.limit)
            register = 'email'
        else:
            original = source
            source = freeze_conversation(args.store, source)
            candidates, counts = conversation_candidates(source, args.limit)
            for item in candidates:
                item['metadata']['original_rollout_path'] = str(original)
                item['metadata']['snapshot_policy'] = 'immutable completed-record prefix; later appends excluded'
            register = 'chat'
        report = ingest(args.store, source, args.author, register, candidates, counts)
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
