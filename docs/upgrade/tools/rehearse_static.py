"""Offline OpsPilot UI artifact rehearsal. Inputs are read-only, output is temporary."""

import argparse
import hashlib
import json
import os
import re
import tempfile
from html.parser import HTMLParser
from pathlib import Path


class EntryAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and 'src' in attrs:
            url = attrs['src']
        elif tag == 'link' and set((attrs.get('rel') or '').lower().split()) & {'stylesheet', 'modulepreload', 'preload'}:
            url = attrs.get('href')
        else:
            return
        if not url or not url.startswith('/assets/'):
            raise ValueError('unsupported entry asset URL')
        self.paths.add(url[1:])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stage(release, entry, store, sandbox):
    manifest = release['candidate_manifest']
    html = entry.read_bytes()
    if digest(html) != manifest['index.html'] or digest(html) != release['released_index_sha256']:
        raise ValueError('entry digest mismatch')
    parser = EntryAssets()
    parser.feed(html.decode('utf-8'))
    parser.close()
    if not parser.paths or not parser.paths.issubset(manifest):
        raise ValueError('entry references assets not in manifest')
    for name, expected in manifest.items():
        if name == 'index.html':
            continue
        if not re.fullmatch(r'assets/[a-zA-Z0-9_.-]+', name) or name.split('/')[1] in ('.', '..'):
            raise ValueError('unsupported asset path')
        source = store / name
        if source.resolve() != store.resolve() / name or not source.is_file():
            raise ValueError(f'missing or linked asset: {name}')
        dest = sandbox / name
        # Keep already-published URLs immutable, including for existing sessions.
        data = dest.read_bytes() if dest.exists() else source.read_bytes()
        if digest(data) != expected:
            raise ValueError(f'asset digest mismatch: {name}')
        if not dest.exists():
            dest.write_bytes(data)
    return html


def switch(sandbox, html, release):
    incoming = sandbox / 'index.next'
    incoming.write_bytes(html)
    os.replace(incoming, sandbox / 'index.html')
    for name, expected in release['candidate_manifest'].items():
        if digest((sandbox / name).read_bytes()) != expected:
            raise ValueError(f'served artifact mismatch: {name}')


def rehearse(old, new, old_entry, new_entry, store):
    if not old['release_id'] or not new['release_id'] or old['release_id'] == new['release_id'] or new['previous_release_id'] != old['release_id'] or new['before_index_sha256'] != old['released_index_sha256']:
        raise ValueError('release ancestry mismatch')
    with tempfile.TemporaryDirectory(prefix='opspilot-static-', dir='/tmp') as root:
        sandbox = Path(root)
        (sandbox / 'assets').mkdir()
        a = stage(old, old_entry, store, sandbox)
        switch(sandbox, a, old)
        b = stage(new, new_entry, store, sandbox)
        switch(sandbox, b, new)
        switch(sandbox, a, old)
        # Newer tabs can still lazy-load their original chunks after rollback.
        for name, expected in new['candidate_manifest'].items():
            if name != 'index.html' and digest((sandbox / name).read_bytes()) != expected:
                raise ValueError(f'asset not retained: {name}')
        return {'from': old['release_id'], 'to': new['release_id'], 'restored': digest(a),
                'files_before': len(old['candidate_manifest']), 'files_after': len(new['candidate_manifest']),
                'retained_asset_files': len(list((sandbox / 'assets').iterdir()))}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ['previous_record', 'next_record', 'previous_entry', 'next_entry', 'asset_store']:
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    print(json.dumps(rehearse(json.loads(args.previous_record.read_bytes()), json.loads(args.next_record.read_bytes()),
                              args.previous_entry, args.next_entry, args.asset_store)))
