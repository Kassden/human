#!/usr/bin/env python3
"""Private, local source inspection and exact reuse. Origin evidence is asserted, not certified."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile

VERSION = 1
SEPARATOR = '\n\n'
ORIGINS = ('human', 'attributed', 'ai', 'unknown')
REGISTERS = ('email', 'chat', 'general')
DEFAULT_STORE = Path.home() / '.local/share/human'
SKILL_ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')


def _private_path(path):
    path = Path(path).expanduser().resolve()
    if path == SKILL_ROOT or SKILL_ROOT in path.parents:
        raise ValueError('Private data must stay outside the installed HUMAN repository')
    return path


def _atomic(path, data, replace=False):
    _private_path(path)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.human-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)  # exclusive publication, including dangling symlinks
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def _locked(store):
    store = _private_path(store)
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    _private_path(store / '.lock')
    with (store / '.lock').open('a', encoding='utf-8') as lock:
        os.chmod(store / '.lock', 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield store


def read_store(store):
    path = Path(store).expanduser() / 'store.json'
    if not path.exists():
        return {'version': VERSION, 'sources': {}, 'forgotten': {}}
    data = json.loads(path.read_bytes())
    if (not isinstance(data, dict) or data.get('version') != VERSION
            or not isinstance(data.get('sources'), dict)
            or not isinstance(data.get('forgotten'), dict)):
        raise ValueError('Invalid source store')
    return data


def add_source(store, path, author, origin, evidence, register='general', uri='', metadata=None, *, restore=False,
               _cache=None):
    if origin not in ORIGINS or register not in REGISTERS:
        raise ValueError('Invalid origin or register')
    if not isinstance(author, str) or not author.strip():
        raise ValueError('Author is required')
    if not isinstance(evidence, str) or (origin == 'human' and not evidence.strip()):
        raise ValueError('Human origin requires evidence (a caller assertion, not independent proof)')
    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError('Metadata must be an object')
    path = Path(path).expanduser().resolve(strict=True)
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    if not text.strip():
        raise ValueError('Empty source')
    identity = digest(encoded({'path': str(path), 'author': author, 'register': register, 'uri': uri}))
    source_id = digest((identity + digest(raw)).encode())[:24]
    record = {'id': source_id, 'source_id': source_id, 'identity': identity,
              'path': str(path), 'sha256': digest(raw), 'text': text,
              'author': author, 'origin': origin, 'evidence': evidence,
              'evidence_status': 'caller_assertion_not_independently_verified',
              'register': register, 'uri': uri, 'metadata': metadata or {}}
    _fresh(record, _cache)
    with _locked(store) as root:
        data = read_store(root)
        revoked = [key for key, value in data['forgotten'].items()
                   if key == identity or record['sha256'] in value.get('content_hashes', [])]
        if revoked and not restore:
            raise ValueError('Source was forgotten; explicit restore is required')
        for key in revoked:
            del data['forgotten'][key]
        if source_id in data['sources']:
            if data['sources'][source_id] != record:
                raise ValueError('Source identity/content already exists with different provenance')
            return data['sources'][source_id]
        # Copies of the same original must not silently acquire a different origin.
        for old in data['sources'].values():
            if old['identity'] == identity and old['origin'] != origin:
                raise ValueError('Source origin conflicts with its existing identity')
        data['sources'][source_id] = record
        _atomic(root / 'store.json', encoded(data), replace=True)
    return record


def _file_hash(path):
    checksum = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(block)
    return checksum.hexdigest()


def _anchor_text(parent, anchor, cache):
    """Replay Unicode offsets in a concrete parent body, without certifying origin."""
    if not isinstance(anchor, dict):
        raise ValueError('Anchor must be an object')
    kind = anchor.get('kind')
    fields = {'kind', 'start', 'end'}
    if kind in ('json', 'jsonl'):
        fields.add('pointer')
    if kind == 'jsonl':
        fields.add('line')
    if kind not in ('text', 'json', 'jsonl') or set(anchor) != fields:
        raise ValueError('Invalid anchor kind or fields')
    start, end = anchor['start'], anchor['end']
    if type(start) is not int or type(end) is not int or not 0 <= start <= end:
        raise ValueError('Invalid anchor bounds')
    key = ('parent_text', parent)
    if key not in cache:
        raw = parent.read_bytes()
        if digest(raw) != cache[parent]:
            raise ValueError('Parent source changed while reading anchor')
        cache[key] = raw.decode('utf-8')
    body = cache[key]
    if kind in ('json', 'jsonl'):
        pointer = anchor['pointer']
        if not isinstance(pointer, list) or any(
                type(p) not in (str, int) or (type(p) is int and p < 0) for p in pointer):
            raise ValueError('Invalid anchor pointer')
        if kind == 'jsonl':
            line = anchor['line']
            if type(line) is not int or line < 1:
                raise ValueError('Invalid anchor line')
            lines_key = ('parent_lines', parent)
            if lines_key not in cache:
                cache[lines_key] = body.split('\n')
            lines = cache[lines_key]
            if line > len(lines):
                raise ValueError('Anchor line out of bounds')
            body = lines[line - 1]
        parsed_key = ('parent_json', parent, anchor.get('line'))
        if parsed_key not in cache:
            cache[parsed_key] = json.loads(body)
        body = cache[parsed_key]
        for part in pointer:
            if isinstance(body, dict) and type(part) is str and part in body:
                body = body[part]
            elif isinstance(body, list) and type(part) is int and part < len(body):
                body = body[part]
            else:
                raise ValueError('Anchor pointer does not resolve')
    if not isinstance(body, str) or end > len(body):
        raise ValueError('Anchor must select a string within bounds')
    return body[start:end]


def _fresh(record, cache=None):
    raw = Path(record['path']).read_bytes()
    if digest(raw) != record['sha256'] or raw.decode('utf-8') != record['text']:
        raise ValueError('Source changed: ' + record['id'])
    metadata = record.get('metadata', {})
    if 'parent_path' in metadata or 'parent_sha256' in metadata or 'anchor' in metadata:
        if not metadata.get('parent_path') or not metadata.get('parent_sha256'):
            raise ValueError('Parent path and hash must both be supplied')
        parent = Path(metadata['parent_path']).expanduser().resolve(strict=True)
        if cache is None:
            cache = {}
        if parent not in cache:
            cache[parent] = _file_hash(parent)
        if cache[parent] != metadata['parent_sha256']:
            raise ValueError('Parent source changed: ' + record['id'])
        if 'anchor' in metadata and _anchor_text(parent, metadata['anchor'], cache) != record['text']:
            raise ValueError('Parent anchor text mismatch: ' + record['id'])
    return record['text']


def _sentence_spans(text, start, end):
    """Return only a complete, unambiguous punctuation partition, or no sentences.

    Offsets are Unicode character offsets. This is deliberately not a grammar or
    semantic certification; ellipses, list markers and uncertain endings fall back.
    """
    block = text[start:end]
    if re.search(r'\.{2,}|…|^\d+[.)]\s|[\r\n]\s*[-*•]', block):
        return []
    titles = {'mr', 'mrs', 'ms', 'mx', 'dr', 'prof', 'sr', 'jr', 'rev', 'fr',
              'capt', 'lt', 'col', 'gen', 'sgt', 'cmdr', 'adm', 'hon', 'gov',
              'sen', 'rep', 'messrs', 'mmes'}
    abbreviations = {'e.g', 'i.e', 'a.m', 'p.m', 'etc', 'vs', 'inc', 'ltd', 'corp',
                     'co', 'st', 'no', 'fig', 'eq', 'dept', 'approx', 'vol', 'pp',
                     'jan', 'feb', 'mar', 'apr', 'jun', 'jul', 'aug', 'sep', 'sept',
                     'oct', 'nov', 'dec'}
    spans = []
    cursor = start
    for mark in re.finditer(r'[.!?。！？]+["\'”’»」』）)]*', block):
        punct_start = start + mark.start()
        stop = start + mark.end()
        punctuation = mark.group()[0]
        following = text[stop:end]
        next_text = following.lstrip()
        if punctuation == '.':
            if (punct_start > start and punct_start + 1 < end
                    and text[punct_start - 1].isalnum() and text[punct_start + 1].isalnum()):
                continue  # decimals, dotted abbreviations, domain names
            token_match = re.search(r'(?:[A-Za-z]\.)*[A-Za-z]+$', text[start:punct_start])
            token = token_match.group() if token_match else ''
            if token.lower() in titles and next_text:
                continue
            if len(token) == 1 and token.isupper() and next_text:
                continue  # personal initials
            if token.lower() in abbreviations or '.' in token or (len(token) > 1 and token.isupper()):
                if next_text and (next_text[0].islower() or next_text[0].isdigit()):
                    continue
                return []  # an abbreviation may also end a sentence
            if text[cursor:punct_start].strip().isdigit():
                return []  # possible numbered item
        prefix = text[start:stop]
        single_quotes = re.findall(r"(?<!\w)'|'(?!\w)", prefix)
        if len(single_quotes) % 2 or prefix.count(chr(34)) % 2 or any(
                prefix.count(left) != prefix.count(right)
                for left, right in [('(', ')'), ('[', ']'), ('{', '}'),
                                    ('“', '”'), ('«', '»'), ('「', '」'), ('『', '』'), ('（', '）')]):
            return []  # punctuation inside an unfinished quotation or parenthesis
        if stop < end:
            # Latin punctuation requires whitespace; CJK punctuation does not.
            if punctuation in '.!?' and not following[0].isspace():
                return []
            lead = next_text.lstrip('"\'“‘«「『（(')
            if not lead or lead[0].islower():
                return []  # e.g. quoted dialogue followed by "she said"
        sentence_start = cursor
        while sentence_start < stop and text[sentence_start].isspace():
            sentence_start += 1
        if sentence_start >= stop or not any(c.isalnum() for c in text[sentence_start:punct_start]):
            return []
        spans.append((sentence_start, stop))
        cursor = stop
    if text[cursor:end].strip():
        return []  # never promote an unterminated tail to a sentence
    return spans


def source_units(record, *, _cache=None):
    """Exact paragraph units plus conservative sentences; whole source uses no unit ID."""
    text = _fresh(record, _cache)
    units = []
    cursor = 0
    for boundary in list(re.finditer(r'\r?\n[ \t]*\r?\n', text)) + [None]:
        stop = boundary.start() if boundary else len(text)
        block = text[cursor:stop]
        start = cursor + len(block) - len(block.lstrip())
        end = cursor + len(block.rstrip())
        if end > start:
            unit_id = 'p%d' % (len(units) + 1)
            units.append({'id': unit_id, 'unit_id': unit_id, 'kind': 'paragraph',
                          'start': start, 'end': end, 'text': text[start:end]})
        cursor = boundary.end() if boundary else stop
    sentences = []
    for paragraph in units:
        for number, (start, end) in enumerate(
                _sentence_spans(text, paragraph['start'], paragraph['end']), 1):
            unit_id = paragraph['id'] + '.s%d' % number
            sentences.append({'id': unit_id, 'unit_id': unit_id, 'kind': 'sentence',
                              'start': start, 'end': end, 'text': text[start:end]})
    return units + sentences


def _replay(data, selection, author=None, *, _cache=None):
    if not isinstance(selection, list) or not selection:
        raise ValueError('Selection must be a nonempty list')
    parts = []
    inputs = {}
    cache = {} if _cache is None else _cache
    for item in selection:
        if (not isinstance(item, dict) or set(item) not in ({'source_id'}, {'source_id', 'unit_id'})
                or not isinstance(item.get('source_id'), str)):
            raise ValueError('Malformed selection item')
        record = data['sources'].get(item['source_id'])
        if record is None:
            raise ValueError('Missing or forgotten source')
        if record['origin'] != 'human' or not record['evidence'].strip():
            raise ValueError('Strict requires human origin with asserted evidence')
        if author is not None and record['author'] != author:
            raise ValueError('Strict author mismatch')
        text = _fresh(record, cache)
        if 'unit_id' in item:
            if not isinstance(item['unit_id'], str):
                raise ValueError('Invalid unit ID')
            units = {unit['id']: unit for unit in source_units(record, _cache=cache)}
            if item['unit_id'] not in units:
                raise ValueError('Unknown unit ID')
            text = units[item['unit_id']]['text']
        parts.append(text)
        inputs[record['id']] = record['sha256']
    return SEPARATOR.join(parts).encode('utf-8'), inputs


def assemble(store, selection, output, author=None):
    output = Path(output).expanduser().absolute()
    sidecar = Path(str(output) + '.human.json')
    with _locked(store) as root:
        data = read_store(root)
        # Publishing must never change the store or an original, including via aliases.
        for target in (output, sidecar):
            resolved = target.resolve()
            if resolved == root or root in resolved.parents or any(
                    resolved == Path(r['path']).resolve() for r in data['sources'].values()):
                raise ValueError('Output collides with store or source')
            if target.exists() or target.is_symlink():
                raise ValueError('Output or sidecar already exists')
        raw, inputs = _replay(data, selection, author)
        receipt = {'version': VERSION, 'mode': 'strict', 'author': author,
                   'separator': SEPARATOR, 'selection': selection, 'inputs': inputs,
                   'output_sha256': digest(raw),
                   'scope': 'Exact reuse and asserted origin only; no rights or semantic certification'}
        _atomic(sidecar, encoded(receipt))
        try:
            _atomic(output, raw)
        except BaseException:
            sidecar.unlink()
            raise
    return receipt


def verify(store, output=None, author=None, require_anchors=False):
    if output is None and not require_anchors:
        raise ValueError('Verify requires output or require_anchors')
    if output is not None:
        output = Path(output).expanduser()
        receipt = json.loads(Path(str(output) + '.human.json').read_bytes())
        if (not isinstance(receipt, dict) or receipt.get('version') != VERSION
                or receipt.get('mode') != 'strict' or receipt.get('separator') != SEPARATOR
                or not isinstance(receipt.get('author'), (str, type(None)))):
            raise ValueError('Invalid strict sidecar')
        if author is not None and receipt['author'] != author:
            raise ValueError('Requested author does not match sidecar')
        author = receipt['author']
    with _locked(store):
        data, cache = read_store(store), {}
        if output is not None:
            expected, inputs = _replay(data, receipt.get('selection'), author, _cache=cache)
            if (output.read_bytes() != expected or receipt.get('output_sha256') != digest(expected)
                    or receipt.get('inputs') != inputs):
                raise ValueError('Output or sidecar hash/replay mismatch')
            records = [data['sources'][sid] for sid in inputs]
        else:
            records = [r for r in data['sources'].values() if author is None or r['author'] == author]
        statuses = {}
        for record in records:
            _fresh(record, cache)
            metadata = record.get('metadata', {})
            statuses[record['id']] = ('matched' if 'anchor' in metadata else
                                      'parent_hash_only' if 'parent_path' in metadata else 'missing')
        anchored = bool(statuses) and all(s == 'matched' for s in statuses.values())
        if require_anchors and not anchored:
            raise ValueError('Actual original anchors required for every selected source (nonempty selection)')
    return {'valid': True, 'author': author, 'source_ids': list(statuses),
            'mechanical_copy_verified': True if output is not None else None,
            'original_anchor_status': statuses, 'original_mapping_verified': anchored,
            'semantic_status': 'not_evaluated', 'completion_status': 'not_evaluated',
            'evidence_status': 'caller_assertion_not_independently_verified',
            'scope': 'Exact copying and available original anchors only; role, authorship, rights, '
                     'meaning and task completion are not certified. Parent hash alone is not an anchor.'}


def build_profile(store, author, register, include_attributed=False):
    if register not in REGISTERS:
        raise ValueError('Invalid register')
    with _locked(store) as root:
        records = [r for r in read_store(root)['sources'].values()
                   if r['author'] == author and r['register'] == register
                   and r['origin'] in (('human', 'attributed') if include_attributed else ('human',))]
        records.sort(key=lambda r: r['id'])
        cache = {}
        for record in records:
            _fresh(record, cache)
        inputs = {r['id']: r['sha256'] for r in records}
        examples = [{'source_id': r['id'], 'text': r['text'], 'origin': r['origin'],
                     'strict_eligible': r['origin'] == 'human', 'evidence': r['evidence'],
                     'evidence_status': r['evidence_status'], 'metadata': r['metadata']}
                    for r in records]
        lengths = [len(re.findall(r'\w+', r['text'], re.UNICODE)) for r in records]
        profile = {'version': VERSION, 'author': author, 'register': register,
                   'include_attributed': include_attributed, 'inputs': inputs,
                   'input_hash': digest(encoded(examples)),
                   'eligible_source_ids': [r['id'] for r in records if r['origin'] == 'human'],
                   'source_ids': list(inputs), 'examples': examples,
                   'stats': {'sources': len(records), 'characters': sum(len(r['text']) for r in records),
                             'words': sum(lengths), 'mean_words_per_source': statistics.mean(lengths) if lengths else 0},
                   'scope': 'Descriptive examples, not certified authorship or voice likeness'}
        name = digest(encoded(profile)) + '.json'
        path = root / 'profiles' / name
        if path.exists():
            if path.read_bytes() != encoded(profile):
                raise ValueError('Profile collision')
        else:
            _atomic(path, encoded(profile))
    return dict(profile, profile_path=str(path))


def _export_profile(store, profile, output):
    output = _private_path(output)
    with _locked(store) as root:
        data = read_store(root)
        cache = {}
        for source_id, checksum in profile['inputs'].items():
            record = data['sources'].get(source_id)
            if record is None or record['sha256'] != checksum:
                raise ValueError('Profile source changed or was forgotten before export')
            _fresh(record, cache)
        _atomic(output, encoded(profile))
        data.setdefault('profile_exports', {})[str(output)] = list(profile['inputs'])
        _atomic(root / 'store.json', encoded(data), replace=True)


def forget(store, source_id):
    with _locked(store) as root:
        data = read_store(root)
        record = data['sources'].get(source_id)
        if record is None:
            raise ValueError('Unknown source')
        identity = record['identity']
        removed = [r for r in data['sources'].values() if r['identity'] == identity]
        removed_ids = {r['id'] for r in removed}
        hashes = [r['sha256'] for r in removed]
        data['sources'] = {key: r for key, r in data['sources'].items() if r['identity'] != identity}
        data['forgotten'][identity] = {'source_id': source_id, 'content_hashes': sorted(set(hashes))}
        # Only the helper-owned profile cache is deleted; originals/exports remain.
        _private_path(root / 'profiles')
        deleted = []
        for profile in (root / 'profiles').glob('*.json'):
            _private_path(profile)
            profile.unlink()
            deleted.append(str(profile))
        retained_exports = sorted(path for path, ids in data.get('profile_exports', {}).items()
                                  if removed_ids.intersection(ids) and path not in deleted)
        _atomic(root / 'store.json', encoded(data), replace=True)
    return {'forgotten': source_id, 'revoked_source_ids': sorted(removed_ids),
            'retained_source_paths': sorted({r['path'] for r in removed}),
            'retained_parent_paths': sorted({r['metadata']['parent_path'] for r in removed
                                             if r.get('metadata', {}).get('parent_path')}),
            'deleted_cached_profiles': sorted(deleted),
            'retained_profile_exports': retained_exports,
            'erasure_scope': 'Store records revoked and owned profile cache removed. Original/import snapshot '
                            'files and external profile exports are not deleted. Only helper-recorded exports '
                            'are listed; other copies and strict outputs are not tracked or deleted.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', default=str(DEFAULT_STORE))
    commands = parser.add_subparsers(dest='command', required=True)
    add = commands.add_parser('add')
    add.add_argument('--file', required=True)
    add.add_argument('--author', required=True)
    add.add_argument('--origin', choices=ORIGINS, required=True)
    add.add_argument('--evidence', default='')
    add.add_argument('--register', choices=REGISTERS, default='general')
    add.add_argument('--uri', default='')
    add.add_argument('--restore', action='store_true')
    add.add_argument('--metadata', help='Path to a JSON metadata object')
    for name in ('list', 'search'):
        sub = commands.add_parser(name)
        sub.add_argument('--query', default='')
        sub.add_argument('--author')
        sub.add_argument('--register', choices=REGISTERS)
    for name in ('units', 'forget'):
        commands.add_parser(name).add_argument('--source', required=True)
    sub = commands.add_parser('assemble')
    sub.add_argument('--selection', required=True, help='Path to a JSON selection list')
    sub.add_argument('--output', required=True)
    sub.add_argument('--author')
    sub = commands.add_parser('verify')
    sub.add_argument('--output')
    sub.add_argument('--require-anchors', action='store_true')
    sub.add_argument('--author')
    sub = commands.add_parser('profile')
    sub.add_argument('--author', required=True)
    sub.add_argument('--register', choices=REGISTERS, required=True)
    sub.add_argument('--include-attributed', action='store_true')
    sub.add_argument('--output')
    args = parser.parse_args(argv)
    try:
        if args.command == 'add':
            result = add_source(args.store, args.file, args.author, args.origin, args.evidence,
                                args.register, args.uri,
                                metadata=json.loads(Path(args.metadata).read_bytes()) if args.metadata else None,
                                restore=args.restore)
        elif args.command in ('list', 'search'):
            result = [r for r in read_store(args.store)['sources'].values()
                      if (not args.author or r['author'] == args.author)
                      and (not args.register or r['register'] == args.register)
                      and args.query.casefold() in (r['text'] + ' ' + r['author']).casefold()]
        elif args.command == 'units':
            result = source_units(read_store(args.store)['sources'][args.source])
        elif args.command == 'assemble':
            result = assemble(args.store, json.loads(Path(args.selection).read_bytes()), args.output, args.author)
        elif args.command == 'verify':
            result = verify(args.store, args.output, args.author, args.require_anchors)
        elif args.command == 'forget':
            result = forget(args.store, args.source)
        else:
            if args.output:
                _private_path(args.output)
            result = build_profile(args.store, args.author, args.register, args.include_attributed)
            if args.output:
                _export_profile(args.store, result, args.output)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
