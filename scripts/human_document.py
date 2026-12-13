#!/usr/bin/env python3
"""Check required-document coverage against final text; not semantic certification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def extract(path):
    """Canonical readback for supported artifacts, without modifying the original."""
    path = Path(path)
    if path.suffix.lower() == '.pdf':
        return subprocess.run(['pdftotext', '-layout', str(path), '-'],
                              check=True, capture_output=True).stdout
    if path.suffix.lower() == '.docx':
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read('word/document.xml'))
            styles = ET.fromstring(z.read('word/styles.xml')) if 'word/styles.xml' in z.namelist() else None
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        # XML presence is not visible reader coverage. Do not guess at Word's
        # visibility/style or tracked-revision rendering; require final PDF readback.
        unsupported = {'vanish', 'webHidden', 'specVanish', 'del', 'moveFrom', 'moveTo',
                       'ins', 'txbxContent', 'altChunk'}
        w = '{' + ns['w'] + '}'
        unsupported_tags = {w + name for name in unsupported}
        for tree in (root, styles):
            if tree is not None and any(e.tag in unsupported_tags for e in tree.iter()):
                raise ValueError('DOCX visibility/revision feature needs rendered PDF readback')
        paragraphs = [''.join(t.text or '' for t in p.iterfind('.//w:t', ns))
                      for p in root.iterfind('.//w:p', ns)]
        return ('\n'.join(paragraphs) + '\n').encode('utf-8')
    if path.suffix.lower() in ('.txt', '.md'):
        return path.read_bytes()
    raise ValueError('No native text extractor for this format; use PDF, DOCX, TXT or MD')


def check(requirements_path, mapping_path, text_path, artifact=None):
    req_raw, map_raw, raw = (Path(p).read_bytes() for p in (requirements_path, mapping_path, text_path))
    req, mapping, text = json.loads(req_raw), json.loads(map_raw), raw.decode('utf-8')
    if not isinstance(req, dict) or type(req.get('version')) is not int or req['version'] != 1 or not isinstance(req.get('requirements'), list):
        raise ValueError('Requirements need version 1 and a requirements array')
    required, ids = [], set()
    for item in req['requirements']:
        if (not isinstance(item, dict) or not isinstance(item.get('id'), str)
                or not item['id'].strip() or item['id'] in ids
                or not isinstance(item.get('description'), str) or not item['description'].strip()
                or type(item.get('required', True)) is not bool):
            raise ValueError('Each requirement needs a unique ID, description and boolean required flag')
        ids.add(item['id'])
        if item.get('required', True):
            required.append(item['id'])
    if not required:
        raise ValueError('At least one required item must be fixed before selecting wording')
    if not isinstance(mapping, dict) or type(mapping.get('version')) is not int or mapping['version'] != 1 or not isinstance(mapping.get('items'), list):
        raise ValueError('Coverage needs version 1 and an items array')
    if mapping.get('requirements_sha256') != sha(req_raw) or mapping.get('output_sha256') != sha(raw):
        raise ValueError('Requirements or final text changed; refresh coverage evidence')
    native = mapping.get('artifact')
    if artifact is not None or native is not None:
        if not isinstance(native, dict) or not isinstance(native.get('path'), str) or not Path(native['path']).is_absolute():
            raise ValueError('Final artifact requires absolute path and SHA256 in mapping.artifact')
        path = Path(native['path']).resolve()
        if artifact is not None and path != Path(artifact).resolve():
            raise ValueError('Requested final artifact differs from coverage artifact')
        if native.get('sha256') != sha(path.read_bytes()):
            raise ValueError('Final artifact changed')
        if extract(path) != raw:
            raise ValueError('Text does not match native final-artifact extraction')
    covered, gaps, seen = [], {}, set()
    for item in mapping['items']:
        if not isinstance(item, dict) or item.get('id') not in ids or item['id'] in seen:
            raise ValueError('Coverage contains unknown or duplicate requirement IDs')
        seen.add(item['id'])
        if item.get('status') == 'gap':
            if not isinstance(item.get('reason'), str) or not item['reason'].strip():
                raise ValueError('A gap requires a visible, specific reason')
            gaps[item['id']] = item['reason']
        elif item.get('status') == 'covered':
            start, end, quote = item.get('start'), item.get('end'), item.get('quote')
            if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
                    or not isinstance(quote, str) or not quote.strip() or text[start:end] != quote):
                raise ValueError('Covered item must map to an exact nonempty final-text span')
            covered.append(item['id'])
        else:
            raise ValueError('Coverage status must be covered or gap')
    missing = [i for i in required if i not in covered]
    return {'mechanical_coverage': not missing, 'required': len(required),
            'covered_required': len(required) - len(missing), 'missing': missing,
            'gaps': gaps, 'artifact_readback': native is not None,
            'completion': 'not_certified', 'semantic_review': 'required',
            'rendered_visibility': 'not_evaluated',
            'scope': 'Exact output-span and required-ID coverage only; does not prove meaning, factual truth, authorship or literal reuse'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    e = sub.add_parser('extract', help='Extract final PDF/DOCX/TXT/MD text, refusing overwrite')
    e.add_argument('--artifact', required=True); e.add_argument('--output', required=True)
    c = sub.add_parser('check', help='Validate coverage; missing items exit 2. See references/documents.md for schema.')
    c.add_argument('--requirements', required=True); c.add_argument('--mapping', required=True)
    c.add_argument('--text', required=True); c.add_argument('--artifact')
    args = p.parse_args()
    try:
        if args.command == 'extract':
            raw = extract(args.artifact)
            target = Path(args.output).expanduser()
            # Do not publish personal readback into the portable skill repo.
            root = Path(__file__).resolve().parents[1]
            if target.resolve() == root or root in target.resolve().parents:
                raise ValueError('Readback belongs outside the installed HUMAN repository')
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(raw)
            print(json.dumps({'output': str(target.resolve()), 'sha256': sha(raw)}))
            return 0
        report = check(args.requirements, args.mapping, args.text, args.artifact)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report['mechanical_coverage'] else 2
    except (OSError, ValueError, TypeError, KeyError, ET.ParseError, zipfile.BadZipFile,
            subprocess.CalledProcessError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
