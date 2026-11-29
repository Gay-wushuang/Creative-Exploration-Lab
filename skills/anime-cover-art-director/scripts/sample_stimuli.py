#!/usr/bin/env python3
"""Reproducible local sampling of a real, caller-supplied public catalog snapshot. No network."""
import argparse
import hashlib
import json
import random
import secrets
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

def sample(rows, count, seed):
    if not isinstance(rows, list) or not 1 <= count <= len(rows):
        raise ValueError('count must be within a nonempty list')
    seen = set()
    for item in rows:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip() for k in ('title','source','url')):
            raise ValueError('each item needs nonempty title, source and url')
        u = urlsplit(item['url'])
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
            raise ValueError('public HTTP(S) source URL required')
        key = (item['title'].strip(), item['url'].strip())
        if key in seen:
            raise ValueError('duplicate catalog item; clean snapshot before sampling')
        seen.add(key)
    canonical = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',',':')).encode('utf-8')
    indices = random.Random(seed).sample(range(len(rows)), count)
    return {'scope':'supplied catalog snapshot only','seed':seed,'population':len(rows),'snapshot_sha256':hashlib.sha256(canonical).hexdigest(),'sample':[{'index':i,'item':rows[i]} for i in indices]}

def plan(seed):
    """Randomize sampling methods, not the knowledge universe or the provider results."""
    routes = ['provider_random', 'catalog_snapshot', 'link_walk']
    return {'scope':'sampling-method order only', 'seed':seed,
            'routes':random.Random(seed).sample(routes,len(routes)),
            'note':'Host must fetch real public records; this plan does not sample live knowledge.'}

# The host supplies evidence; this module NEVER fetches URLs.
SOURCE_LIMITS = {'catalog_snapshot': 3, 'link_walk': 1, 'provider_random': 1}
ITEM_LIMIT = 4
SOURCE_FAILURES = {'failed', 'blocked', 'empty', 'repeated'}
ITEM_FAILURES = {'unreadable', 'blocked', 'directory', 'duplicate', 'unsafe'}


def url_key(value):
    if not isinstance(value, str):
        raise ValueError('URL must be a string')
    u = urlsplit(value.strip())
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
        raise ValueError('public HTTP(S) URL required')
    return urlunsplit((u.scheme.lower(), u.netloc.lower(), u.path or '/', u.query, ''))


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def unique_rows(rows):
    if not isinstance(rows, list):
        raise ValueError('rows must be a list')
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) or not row[k].strip()
                                            for k in ('title', 'source', 'url')):
            raise ValueError('row requires title, source, url')
        key = url_key(row['url'])
        if key not in seen:
            seen.add(key)
            result.append(dict(row, url=key))
    return result


def source_order(sources, seed):
    """Prefer HTML catalogs; shuffle within each route, with host diversity first."""
    rows = unique_rows(sources)
    if any(row.get('kind') not in SOURCE_LIMITS for row in rows):
        raise ValueError('unknown source kind')
    rng = random.Random(seed)
    order = []
    for kind, limit in SOURCE_LIMITS.items():
        group = sorted((r for r in rows if r['kind'] == kind), key=lambda r: r['url'])
        rng.shuffle(group)
        first, rest, hosts = [], [], set()
        for row in group:
            host = urlsplit(row['url']).hostname.removeprefix('www.')
            (rest if host in hosts else first).append(row)
            hosts.add(host)
        order.extend((first + rest)[:limit])
    return order


def next_action(state):
    """Deterministic bounded failover from caller-provided public-source evidence.

    Save the input state between calls; append actual source/item results only.
    The returned action is a request for the host, NOT a network operation.
    """
    if not isinstance(state, dict):
        raise ValueError('state must be an object')
    seed, target = state.get('seed'), state.get('target', 3)
    if type(seed) is not int or type(target) is not int or not 1 <= target <= 3:
        raise ValueError('integer seed and target 1..3 required')
    order = source_order(state.get('sources', []), seed)
    sources, items = state.get('source_results', {}), state.get('item_results', {})
    if not isinstance(sources, dict) or not isinstance(items, dict):
        raise ValueError('result maps must be objects keyed by normalized URL')
    prior_urls = {url_key(u) for u in state.get('previous_item_urls', [])}
    prior_batches = set(state.get('previous_batch_hashes', []))
    selected, used, log = [], set(prior_urls), []
    def emit(action, **extra):
        return {'action': action, 'seed': seed, 'target': target,
                'source_order': order, 'selected': selected, 'log': log,
                'limits': {'sources_by_kind': SOURCE_LIMITS, 'items_per_source': ITEM_LIMIT}, **extra}
    for source in order:
        sid = source['url']
        if sid not in sources:
            return emit('fetch_source', source=source)
        result = sources[sid]
        if not isinstance(result, dict):
            raise ValueError('source result must be object')
        status = result.get('status')
        if status in SOURCE_FAILURES:
            log.append({'source': sid, 'status': status, 'reason': result.get('reason', '')})
            continue
        if status != 'ok':
            raise ValueError('invalid source status')
        raw = result.get('items', [])
        rows = unique_rows(raw)
        freshness = result.get('freshness', 'unknown')
        if freshness not in ('fresh', 'cached', 'unknown'):
            raise ValueError('invalid freshness')
        batch_hash = digest(sorted(r['url'] for r in rows))
        record = {'source': sid, 'status': 'ok', 'freshness': freshness,
                  'population': len(rows), 'duplicate_rows': len(raw)-len(rows),
                  'snapshot_sha256': digest(raw), 'batch_hash': batch_hash}
        log.append(record)
        if not rows:
            record['status'] = 'empty'
            continue
        if source['kind'] == 'provider_random' and batch_hash in prior_batches:
            record['status'] = 'repeated_provider_batch'
            continue
        # Fix the complete eligible snapshot and its random order before inspection.
        # The source seed is stable across Python processes and appended evidence.
        item_seed = int(digest([seed, sid]), 16)
        candidates = sorted(rows, key=lambda r: r['url'])
        random.Random(item_seed).shuffle(candidates)
        record['item_seed'] = item_seed
        record['attempts'] = []
        inspected = 0
        for item in candidates:
            uid = item['url']
            if uid in used:
                record['attempts'].append({'url': uid, 'status': 'duplicate'})
                continue
            if inspected >= ITEM_LIMIT:
                break
            inspected += 1
            if uid not in items:
                return emit('fetch_item', source=source, item=item)
            outcome = items[uid]
            if not isinstance(outcome, dict):
                raise ValueError('item result must be object')
            istatus = outcome.get('status')
            if istatus in ITEM_FAILURES:
                record['attempts'].append({'url': uid, 'status': istatus,
                                           'reason': outcome.get('reason', '')})
                continue
            if istatus != 'usable' or not isinstance(outcome.get('evidence'), str) or not outcome['evidence'].strip():
                raise ValueError('usable item requires nonempty host evidence')
            record['attempts'].append({'url': uid, 'status': 'usable'})
            used.add(uid)
            selected.append({'item': item, 'source_url': sid, 'source_kind': source['kind'],
                             'source_freshness': freshness, 'evidence': outcome['evidence']})
            if len(selected) == target:
                return emit('complete')
    return emit('partial' if selected else 'exhausted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path, nargs='?', help='local JSON array of publicly sourced title/source/url objects')
    parser.add_argument('--plan', action='store_true', help='legacy random method order (reproduction only)')
    parser.add_argument('--next', action='store_true', help='read a host evidence state JSON and choose the next bounded action')
    parser.add_argument('--seed', type=int, default=None)
    parser.add_argument('--count', type=int, default=1)
    args = parser.parse_args()
    if args.plan == (args.snapshot is not None) or (args.next and args.plan):
        parser.error('choose --plan, snapshot file, or --next state.json')
    if args.next and (args.seed is not None or args.count != 1):
        parser.error('--next uses seed and target in state JSON')
    seed = args.seed if args.seed is not None else secrets.randbits(64)
    try:
        if args.next:
            result = next_action(json.loads(args.snapshot.read_text(encoding='utf-8')))
        else:
            result = plan(seed) if args.plan else sample(json.loads(args.snapshot.read_text(encoding='utf-8')), args.count, seed)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError,OSError,TypeError) as e:
        parser.error(str(e))
if __name__ == '__main__':
    main()
