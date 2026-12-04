import json
import logging
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import sleep
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app import discovery, sourcing_metrics as metrics
from app.envelope import _request_id
from app.routers import sourcing
from app.sourcing_cache import EvidenceCache


def test_cache_expiry_capacity_and_defensive_copy():
    clock = [0]
    cache = EvidenceCache(capacity=2, ttl=10, clock=lambda: clock[0])
    original = {'items': [1]}
    cache.put('a', original)
    original['items'].append(2)
    assert cache.get('a') == {'items': [1]}
    copy = cache.get('a')
    copy['items'].append(3)
    assert cache.get('a') == {'items': [1]}
    cache.put('b', {})
    cache.get('a')
    cache.put('c', {})
    assert cache.get('b') is None and len(cache) == 2
    clock[0] = 10
    assert cache.get('a') is None and len(cache) == 0


@pytest.mark.parametrize('fail', [False, True])
def test_concurrent_load_is_shared_and_failure_releases_waiters(fail):
    cache = EvidenceCache(capacity=2, ttl=10)
    ready, release, barrier, calls = Event(), Event(), Barrier(4), []
    def loader():
        calls.append(1)
        ready.set()
        assert release.wait(2)
        if fail:
            raise ValueError('upstream failed')
        return {'value': [7]}
    def invoke():
        barrier.wait(timeout=2)
        return cache.get_or_load('same', loader)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(invoke) for _ in range(4)]
        assert ready.wait(2)
        sleep(.05)
        release.set()
        for future in futures:
            if fail:
                with pytest.raises(ValueError, match='upstream failed'):
                    future.result(timeout=2)
            else:
                assert future.result(timeout=2) == {'value': [7]}
    assert len(calls) == 1
    if fail:
        assert cache.get('same') is None
        assert cache.get_or_load('same', lambda: {'recovered': True}) == {'recovered': True}


def event(ident, **values):
    return {'id': ident, 'at': '2026-12-04T11:00:00+00:00', 'event': 'model_attempt',
            'request': ident, 'phase': 'brief', 'model': 'deepseek-flash', 'prompt': 'v1',
            'status': 'ok', 'http': 200, 'usage': 'complete', 'hit': 80, 'miss': 20,
            'output': 2, 'durationMs': 5, **values}


def test_usage_unknown_weighting_deduplication_and_zero_calls():
    assert metrics.parse_usage({}).hit is None
    assert metrics.parse_usage({'usage': {'prompt_cache_hit_tokens': True}}).state == 'invalid'
    partial = metrics.parse_usage({'usage': {'prompt_cache_hit_tokens': 0, 'prompt_cache_miss_tokens': 12}})
    assert partial.hit == 0 and partial.miss == 12 and partial.output is None
    rows = [event('a'), event('b', hit=0, miss=900), event('c', status='failed', usage='missing', hit=None, miss=None, output=None)]
    report = metrics.summarize([*rows, rows[0], {'id': 'reuse', 'event': 'app_cache', 'request': 'q', 'action': 'evidence_reused'}])
    assert report['model']['attempts'] == 3
    assert report['providerTokenCache']['weightedHitRatePct'] == 8
    assert report['providerTokenCache']['unknownInputAttempts'] == 1
    assert report['requests']['zeroModelCalls'] == 1
    unknown = metrics.summarize([rows[2]])
    assert unknown['model']['tokens']['cacheHit'] is None
    assert unknown['model']['tokens']['output'] is None


def test_app_events_correlate_request_without_recording_private_input(caplog):
    token = _request_id.set('case-123')
    try:
        with caplog.at_level(logging.INFO, logger=metrics.logger.name):
            metrics.record_app_event('evidence_reused')
    finally:
        _request_id.reset(token)
    recorded = metrics.events_from_lines(caplog.text.splitlines())
    assert recorded[0]['request'] == 'case-123' and recorded[0]['id']


def test_billing_is_unknown_for_missing_or_nonfinite_prices_or_other_providers():
    prices = {'hit': .02, 'miss': 1, 'output': 4, 'search': .005, 'currency': 'CNY',
              'model': 'deepseek-flash', 'validFrom': '2026-12-04T10:00:00Z', 'validTo': '2026-12-04T16:00:00Z'}
    period = {'start': '2026-12-04T10:00:00Z', 'end': '2026-12-04T16:00:00Z'}
    assert metrics.summarize([event('a')], live=True, pricing=prices, period=period)['cost']['status'] == 'computed'
    for changed in ({'hit': float('nan')}, {'output': float('inf')}, {'model': 'different-model'},
                    {'validTo': '2026-12-03T00:00:00Z'}):
        assert metrics.summarize([event('a')], live=True, pricing={**prices, **changed}, period=period)['cost']['status'] == 'unknown'
    assert metrics.summarize([event('bad', hit=-1)], live=True, pricing=prices, period=period)['cost']['status'] == 'unknown'
    zhihu = {'event': 'search_attempt', 'request': 'a', 'kind': 'zhihu', 'cache': 'miss', 'status': 'ok',
             'at': '2026-12-04T11:00:00Z', 'http': 200}
    assert metrics.summarize([event('a'), zhihu], live=True, pricing=prices, period=period)['cost']['status'] == 'unknown'


def test_evidence_compaction_preserves_full_moq_price_and_negative_qualifiers():
    filler = 'Our company offers a broad range of general services. ' * 20
    sentences = ['Acme manufactures 6061 enclosures.', 'MOQ 50 pieces.',
                 'This offer is not suitable for outdoor use.', 'Tolerance is ±0.05 mm.',
                 '100-199 pieces USD 10.00 per piece; shipping is not included.']
    row = {'title': 'Acme', 'url': 'https://factory.example/parts', 'excerpt': sentences[0] + ' ' + filler + ' '.join(sentences[1:])}
    compact = discovery.compact_source(row)
    assert len(compact['excerpt']) < len(row['excerpt'])
    assert all(sentence in compact['excerpt'] for sentence in sentences)


def test_source_payload_keeps_sources_before_changing_conditions(monkeypatch):
    page = {'title': 'Acme', 'url': 'https://factory.example/parts', 'excerpt': 'Acme manufactures enclosures.'}
    other = {'title': 'Other', 'url': 'https://maker.example/parts', 'excerpt': 'Other manufactures enclosures.'}
    batches = iter(([other, page, page], [page, other]))
    monkeypatch.setattr(discovery, 'retrieve', lambda *args: ({'web': 'live', 'zhihu': 'web'}, next(batches), []))
    payloads = []
    def ask(text, *args):
        payloads.append(text)
        return {}
    for requirements, known in [('阳极氧化', []), ('喷砂', [{'id': 'sample-directory-id'}])]:
        discovery.discover(sourcing.Brief(product='外壳', batchQty=50, unit='件', requirements=requirements),
                           'enclosure', known, None, ask)
    from os.path import commonprefix
    assert page['excerpt'] in commonprefix(payloads)
    assert json.loads(payloads[0])['pages'] == json.loads(payloads[1])['pages'] == [page, other]
    assert json.loads(payloads[0])['brief']['batchQty'] == 50


def test_public_source_card_reuses_only_live_identical_source_versions(monkeypatch):
    clock = [0]
    monkeypatch.setattr(discovery, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(discovery, '_source_cards', EvidenceCache(capacity=8, ttl=600, clock=lambda: clock[0]))
    page = {'url': 'https://factory.example/parts', 'title': 'Acme',
            'excerpt': 'Acme manufactures enclosures.', '_expiresAt': 10}
    first, hit = discovery.source_card(page)
    assert not hit and '_expiresAt' not in first
    assert discovery.source_card(page) == (first, True)
    for modified in (dict(page, url='https://factory.example/another'), dict(page, title='Another'),
                     dict(page, excerpt='Acme only supplies stock enclosures.')):
        assert not discovery.source_card(modified)[1]
    clock[0] = 10
    assert not discovery.source_card(page)[1]


def test_web_source_pack_reuses_original_grounding_for_price_and_moq(monkeypatch, caplog):
    page = {'url': 'https://factory.example/parts', 'title': 'Acme AX-42',
            'excerpt': ('Acme manufactures AX-42. ' + 'Our company offers a broad range of general services. ' * 23
                        + 'Minimum order 100 sets. 100-199 sets USD 10.00 per set.')}
    irrelevant = {'url': 'https://www.zhihu.com/question/42', 'title': '开箱测评',
                  'excerpt': '个人购买 AX-42'}
    monkeypatch.setattr(discovery, 'retrieve', lambda *a: ({'web': 'live'}, [page], [irrelevant]))
    payloads = []

    def ask(text, *_):
        payloads.append(json.loads(text))
        return {'leads': [{'page': 0, 'name': 'Acme', 'product': 'AX-42',
                           'role': 'manufacturer', 'quote': 'made up capability'},
                          {'page': 0, 'name': 'Acme', 'product': 'AX-42', 'role': 'manufacturer',
                           'quote': 'Acme manufactures AX-42.', 'minQty': 100,
                           'minQuote': 'Minimum order 100 sets.'}],
                'prices': [{'page': 0, 'id': '0', 'spec': 'AX-42', 'quote': '100-199 sets USD 10.00 per set.'}]}

    with caplog.at_level(logging.INFO, logger=metrics.logger.name):
        result = discovery.discover(sourcing.Brief(product='AX-42', role='manufacturer', batchQty=20, unit='套'),
                                    'dispenser', [], None, ask)
    compact, = payloads
    assert compact['zhihu'] == []
    assert len(compact['pages'][0]['excerpt']) < len(page['excerpt'])
    assert len(result['records']) == 1 and result['records'][0]['moq'] == 100
    assert result['matches'][0]['conflict']
    assert result['supplierPrices'][result['records'][0]['id']][0]['maxQty'] == 199
    counts = metrics.summarize(metrics.events_from_lines(caplog.messages))['applicationCache']['webSourcePacks']
    assert counts['requests'] == 1 and counts['packedSourceBytes'] < counts['originalSourceBytes']


def test_reference_prefilter_keeps_title_and_original_quote_context():
    post = {'title': 'Industrial', 'excerpt': 'PC manufacturer with quality control. OEM follow-up.'}
    assert discovery.relevant_reference(post, 'Industrial PC')
    assert not discovery.relevant_reference(post, 'CNC enclosure')


@pytest.mark.parametrize('failure', ['constructor', 'http', 'output', 'usage', 'fenced', 'empty'])
def test_every_model_failure_or_unknown_usage_is_recorded_once(monkeypatch, caplog, failure):
    class Response:
        status = 429 if failure == 'http' else 200
        def request(self, *args, **kwargs):
            pass
        def getresponse(self):
            return self
        def read(self, *args):
            return json.dumps({'usage': None if failure == 'usage' else {
                'prompt_cache_hit_tokens': 8, 'prompt_cache_miss_tokens': 2, 'completion_tokens': 1},
                'choices': [{'message': {'content': 'bad json' if failure == 'output' else '```json\n{}\n```' if failure == 'fenced' else '   ' if failure == 'empty' else '{}'}}]}).encode()
        def close(self):
            pass
    def connection(*args, **kwargs):
        if failure == 'constructor':
            raise TimeoutError('must not log private details')
        return Response()
    monkeypatch.setattr(sourcing, 'HTTPSConnection', connection)
    settings = sourcing.Settings(deepseek_api_key=SecretStr('private-key'))
    with caplog.at_level(logging.INFO, logger=metrics.logger.name):
        if failure in {'usage', 'fenced'}:
            assert sourcing.deepseek_json('private-order', 'rules', settings) == {}
        else:
            with pytest.raises((TimeoutError, ValueError)):
                sourcing.deepseek_json('private-order', 'rules', settings)
    records = metrics.events_from_lines(caplog.text.splitlines())
    assert len(records) == 1 and records[0]['event'] == 'model_attempt'
    assert 'private-key' not in caplog.text and 'private-order' not in caplog.text
    if failure == 'http':
        assert records[0]['hit'] == 8 and records[0]['status'] == 'failed'


def test_search_constructor_failure_is_observable(monkeypatch, caplog):
    monkeypatch.setattr(discovery, '_web_evidence', EvidenceCache(capacity=2, ttl=10))
    def fail(*args, **kwargs):
        raise TimeoutError('private search failure')
    monkeypatch.setattr(discovery, 'HTTPSConnection', fail)
    with caplog.at_level(logging.INFO, logger=metrics.logger.name), pytest.raises(TimeoutError):
        discovery.web_search('private-query', sourcing.Settings(deepseek_api_key=SecretStr('private-key')))
    records = metrics.events_from_lines(caplog.text.splitlines())
    assert len(records) == 1 and records[0]['status'] == 'failed'
    assert 'private-query' not in caplog.text and 'private-key' not in caplog.text


def test_log_summary_cli_keeps_unknowns(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    log = tmp_path / 'sourcing.log'
    log.write_text(metrics.EVENT_PREFIX + json.dumps(event('unknown', usage='missing', hit=None, miss=None, output=None)), encoding='utf-8')
    command = [sys.executable, str(Path(__file__).resolve().parents[1] / 'scripts/sourcing_acceptance.py'), str(log)]
    run = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert run.returncode == 0, run.stderr
    report = json.loads(run.stdout)
    assert report['providerTokenCache']['cacheHitTokens'] is None
    assert report['cost']['status'] == 'unknown'


def test_malformed_event_records_prevent_claiming_complete_accounting():
    events = metrics.events_from_lines([metrics.EVENT_PREFIX + '{broken', metrics.EVENT_PREFIX + json.dumps(event('ok'))])
    report = metrics.summarize(events, live=True)
    assert report['window']['invalidRecords'] == 1
    assert not report['providerTokenCache']['recordCoverageComplete']
    assert report['cost']['status'] == 'unknown'


@pytest.mark.parametrize('pending', ['', '请确认接口要求？'])
def test_quantity_reuse_and_invalidations(app, client, monkeypatch, pending):
    clock, calls = [0], []
    app.state.settings.deepseek_api_key = SecretStr('mock-only')
    monkeypatch.setattr(sourcing, '_guest_calls', deque())
    monkeypatch.setattr(sourcing, '_search_evidence', EvidenceCache(capacity=20, ttl=600, clock=lambda: clock[0]))
    monkeypatch.setattr(sourcing, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(discovery, 'monotonic', lambda: clock[0])
    page = {'title': 'Acme custom boards', 'url': 'https://factory.example/boards',
            'excerpt': 'Acme manufactures custom boards. MOQ 50 boards.', '_expiresAt': 50}
    def retrieve(*args):
        calls.append('search')
        return {'web': 'live', 'zhihu': 'web'}, [page], []
    def model(text, instructions, settings, **kwargs):
        phase = kwargs.get('phase')
        calls.append(phase)
        if phase == 'web_evidence':
            return {'leads': [{'page': 0, 'name': 'Acme', 'product': '主板', 'role': 'manufacturer',
                               'quote': 'Acme manufactures custom boards.', 'minQty': 50, 'minQuote': 'MOQ 50 boards.'}]}
        return {'brief': {'product': '主板', 'market': '德国', 'role': 'manufacturer', 'sampleQty': 2,
                          'batchQty': 100, 'unit': '块'}, 'matches': [], 'webQuery': 'custom boards', 'question': pending}
    monkeypatch.setattr(discovery, 'retrieve', retrieve)
    monkeypatch.setattr(sourcing, 'deepseek_json', model)
    url = '/api/v1/public/sourcing-assistant/search'
    first = client.post(url, json={'text': '德国定制主板，打样2块，首批100块'}).json()['data']
    assert first['searchSnapshot'] and first['candidates'][0]['firstChoice']
    def follow(previous, text):
        return client.post(url, json={'text': text, 'previous': previous['brief'],
                                     'previousQuestion': previous.get('question', ''),
                                     'previousSearch': previous['searchSnapshot']}).json()['data']
    before = len(calls)
    low = follow(first, '只把首批数量改为20块，其余不变。')
    high = follow(low, '首批改为150块')
    assert len(calls) == before and low['evidenceReused'] and high['evidenceReused']
    assert low['question'] == pending and high['question'] == pending
    assert low['candidates'][0]['conflict'] and not low['candidates'][0].get('firstChoice')
    assert not high['candidates'][0]['conflict'] and '150' in high['candidates'][0]['firstChoice']
    for field, changed in [('market', '法国'), ('role', 'oem'), ('unit', '套'), ('requirements', '增加网口'), ('product', 'CPU')]:
        previous = {**first, 'brief': {**first['brief'], field: changed}}
        assert not follow(previous, '首批改为20' + previous['brief']['unit']).get('evidenceReused')
    # A different request must not destroy the original step's still-valid snapshot.
    assert follow(first, '首批改为150块').get('evidenceReused')
    original_catalog = sourcing.public_catalog
    monkeypatch.setattr(sourcing, 'public_catalog', lambda settings: original_catalog(settings).model_copy(update={'version': 'changed'}))
    assert not follow(first, '首批改为150块').get('evidenceReused')
    monkeypatch.setattr(sourcing, 'public_catalog', original_catalog)
    invalid = {**first, 'searchSnapshot': str(uuid4())}
    assert not follow(invalid, '首批改为150块').get('evidenceReused')
    # The underlying source lifetime must not be extended by creating a later snapshot.
    clock[0] = 51
    assert not follow(first, '首批改为150块').get('evidenceReused')
    clock[0] = 600
    assert not follow(first, '首批改为20块').get('evidenceReused')


@pytest.mark.parametrize('text, expected', [
    ('采购100件LM358P，PDIP-8封装', {'batchQty': 100, 'unit': '件'}),
    ('首批600件，打样3件', {'batchQty': 600, 'sampleQty': 3, 'unit': '件'}),
    ('首批200套，先做3套样品', {'batchQty': 200, 'sampleQty': 3, 'unit': '套'}),
    ('采购LM358P运放，PDIP-8封装', {}),
    ('首批100-200件', {}),
    ('首批100件以内', {}),
    ('至少首批100件', {}),
    ('首批100件或200件', {}),
    ('首批100件，改成首批200件', {}),
    ('首批100套，打样2台', {}),
])
def test_explicit_counts_are_preserved_without_inference(text, expected):
    before = sourcing.Brief()
    actual = sourcing.preserve_explicit_quantities(before, text).model_dump(exclude_defaults=True)
    assert actual == expected
