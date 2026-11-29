"""Offline deterministic regression tests; no network or model calls."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/anime-cover-art-director/scripts/sample_stimuli.py'
spec = importlib.util.spec_from_file_location('sampler', SCRIPT)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def row(name, kind=None):
    result = {'title': name, 'source': 'synthetic fixture', 'url': f'https://{name}.example/'}
    if kind:
        result['kind'] = kind
    return result


def state(sources, target=2):
    return {'seed': 3781550981901407029, 'target': target, 'sources': sources,
            'source_results': {}, 'item_results': {}}


def source_ok(st, action, rows, freshness='unknown'):
    st['source_results'][action['source']['url']] = {'status': 'ok', 'items': rows, 'freshness': freshness}


class SamplingTests(unittest.TestCase):
    def test_legacy_plan(self):
        self.assertEqual(s.plan(3781550981901407029)['routes'],
                         ['catalog_snapshot', 'provider_random', 'link_walk'])

    def test_legacy_sample(self):
        rows = [row('x'), row('y'), row('z')]
        self.assertEqual(s.sample(rows, 2, 3), s.sample(rows, 2, 3))
        self.assertEqual(len({r['index'] for r in s.sample(rows, 2, 3)['sample']}), 2)

    def test_source_order_reproducible_and_html_first(self):
        sources = [row('a', 'catalog_snapshot'), row('b', 'catalog_snapshot'),
                   row('c', 'provider_random'), row('d', 'link_walk')]
        expected = s.source_order(sources, 7)
        self.assertEqual(expected, s.source_order(list(reversed(sources)), 7))
        self.assertEqual([r['kind'] for r in expected],
                         ['catalog_snapshot', 'catalog_snapshot', 'link_walk', 'provider_random'])

    def test_host_diversity(self):
        a = row('a', 'catalog_snapshot')
        b = dict(a, url='https://a.example/another')
        c = row('c', 'catalog_snapshot')
        result = s.source_order([a, b, c], 5)
        self.assertNotEqual(s.urlsplit(result[0]['url']).hostname, s.urlsplit(result[1]['url']).hostname)

    def test_catalog_failure_tries_another_catalog(self):
        st = state([row('a', 'catalog_snapshot'), row('b', 'catalog_snapshot'), row('c', 'provider_random')])
        first = s.next_action(st)
        st['source_results'][first['source']['url']] = {'status': 'failed', 'reason': 'simulated timeout'}
        second = s.next_action(st)
        self.assertEqual(second['source']['kind'], 'catalog_snapshot')
        self.assertNotEqual(first['source']['url'], second['source']['url'])

    def test_end_to_end_failover_and_partial(self):
        st = state([row('a', 'catalog_snapshot'), row('b', 'catalog_snapshot'), row('c', 'provider_random')], 3)
        a = s.next_action(st)
        st['source_results'][a['source']['url']] = {'status': 'blocked', 'reason': 'simulated blocked'}
        b = s.next_action(st)
        source_ok(st, b, [row('x'), row('y')], 'cached')
        item = s.next_action(st)
        st['item_results'][item['item']['url']] = {'status': 'directory', 'reason': 'not body'}
        item = s.next_action(st)
        st['item_results'][item['item']['url']] = {'status': 'usable', 'evidence': 'synthetic body evidence'}
        c = s.next_action(st)
        self.assertEqual(c['source']['kind'], 'provider_random')
        st['source_results'][c['source']['url']] = {'status': 'failed', 'reason': 'synthetic API failure'}
        end = s.next_action(st)
        self.assertEqual(end['action'], 'partial')
        self.assertEqual(len(end['selected']), 1)
        self.assertEqual(end['selected'][0]['source_freshness'], 'cached')
        self.assertEqual(end, s.next_action(copy.deepcopy(st)))

    def test_repeated_provider_batch(self):
        st = state([row('p', 'provider_random')])
        rows = [row('x'), row('y')]
        source_ok(st, s.next_action(st), rows, 'cached')
        st['previous_batch_hashes'] = [s.digest(sorted(r['url'] for r in rows))]
        result = s.next_action(st)
        self.assertEqual(result['action'], 'exhausted')
        self.assertEqual(result['log'][0]['status'], 'repeated_provider_batch')

    def test_duplicate_urls_and_previous_items(self):
        st = state([row('a', 'catalog_snapshot')], 1)
        source_ok(st, s.next_action(st), [row('x'), dict(row('x'), url='https://x.example/#foo'), row('y')])
        st['previous_item_urls'] = ['https://x.example/']
        a = s.next_action(st)
        self.assertEqual(a['item']['url'], 'https://y.example/')
        self.assertEqual(a['log'][0]['duplicate_rows'], 1)
        st['item_results'][a['item']['url']] = {'status': 'usable', 'evidence': 'synthetic evidence'}
        self.assertEqual(s.next_action(st)['action'], 'complete')

    def test_empty_snapshot(self):
        st = state([row('a', 'catalog_snapshot')])
        source_ok(st, s.next_action(st), [])
        self.assertEqual(s.next_action(st)['action'], 'exhausted')

    def test_usable_requires_evidence(self):
        st = state([row('a', 'catalog_snapshot')])
        source_ok(st, s.next_action(st), [row('x')])
        a = s.next_action(st)
        st['item_results'][a['item']['url']] = {'status': 'usable'}
        with self.assertRaises(ValueError):
            s.next_action(st)

    def test_bounded_item_attempts(self):
        st = state([row('a', 'catalog_snapshot')])
        source_ok(st, s.next_action(st), [row(f'x{i}') for i in range(10)])
        for _ in range(s.ITEM_LIMIT):
            a = s.next_action(st)
            self.assertEqual(a['action'], 'fetch_item')
            st['item_results'][a['item']['url']] = {'status': 'unreadable', 'reason': 'fixture'}
        self.assertEqual(s.next_action(st)['action'], 'exhausted')

    def test_source_budget(self):
        st = state([row(f'a{i}', 'catalog_snapshot') for i in range(10)])
        for _ in range(3):
            a = s.next_action(st)
            st['source_results'][a['source']['url']] = {'status': 'failed', 'reason': 'fixture'}
        self.assertEqual(s.next_action(st)['action'], 'exhausted')

    def test_complete_stops_before_provider(self):
        st = state([row('a', 'catalog_snapshot'), row('p', 'provider_random')], 1)
        source_ok(st, s.next_action(st), [row('x')])
        a = s.next_action(st)
        st['item_results'][a['item']['url']] = {'status': 'usable', 'evidence': 'fixture'}
        self.assertEqual(s.next_action(st)['action'], 'complete')
        self.assertEqual(len(st['source_results']), 1)

    def test_invalid_state(self):
        for invalid in ({}, {'seed': 3, 'target': 4}, {'seed': '3'}):
            with self.assertRaises(ValueError):
                s.next_action(invalid)

    def test_cli_state_roundtrip(self):
        st = state([row('a', 'catalog_snapshot')])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'state.json'
            p.write_text(json.dumps(st), encoding='utf-8')
            out = subprocess.check_output([sys.executable, str(SCRIPT), '--next', str(p)], text=True, encoding='utf-8')
            self.assertEqual(json.loads(out), s.next_action(st))


if __name__ == '__main__':
    unittest.main()
