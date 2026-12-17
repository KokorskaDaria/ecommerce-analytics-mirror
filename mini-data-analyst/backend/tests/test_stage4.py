"""Stage 4 scenarios using synthetic CSVs and a disposable local PostgreSQL database."""
import csv
import json
import os
import secrets
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict

from app import dataset_import
from app.csv_validation import validate_files
from app.dataset_schema import schema_for
from app.main import app

FIXTURES = Path(__file__).parent / 'fixtures' / 'stage4'
MODULE_IDS = (
    'conversion-funnel', 'abandoned-carts', 'traffic-sources', 'rfm-analysis',
    'cohort-analysis', 'discount-analysis', 'price-margin', 'abc-analysis',
)
AVAILABLE = {
    'orders_only': '4.1 4.2 4.3 4.4 4.5 5.1 5.2 5.3 5.4 6.3 6.6',
    'traffic_only': '3.5',
    'items_only': '7.1 7.4',
    'funnel_without_dimensions': '1.1 1.5 2.1 2.5 4.1 4.2 4.3 4.4 4.5 5.1 5.2 5.3 5.4 6.3 6.6',
    'no_discount_column': '4.1 4.2 4.3 4.4 4.5 5.1 5.2 5.3 5.4 7.1 7.4',
}


def files(folder):
    return {p.stem: {'filename': p.name, 'content': p.read_bytes()}
            for p in sorted((FIXTURES / folder).glob('*.csv'))}


def read_full(table):
    with (FIXTURES / 'full' / f'{table}.csv').open(encoding='utf-8', newline='') as source:
        return list(csv.DictReader(source))


def body(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def token():
    return {'Authorization': 'Bearer ' + secrets.token_hex(32)}


@pytest.fixture
def dsn(monkeypatch):
    url = os.getenv('STAGE4_TEST_DATABASE_URL')
    if not url:
        pytest.skip('STAGE4_TEST_DATABASE_URL is unset')
    info = conninfo_to_dict(url)
    assert info.get('host') in {'localhost', '127.0.0.1', '::1'}
    assert not info.get('hostaddr') and not info.get('service')
    assert info.get('dbname') == 'stage4_test'
    monkeypatch.setenv('DATABASE_URL', url)
    return url


@pytest.fixture
def workspace(dsn):
    auth = token()
    created = []
    with TestClient(app) as client:
        def stage(source, headers=auth):
            dataset = body(client.post('/api/datasets', json={'name': 'Stage 4 synthetic'}, headers=headers), 201)
            path = '/api/datasets/' + dataset['id']
            created.append((path, headers))
            revision = 0
            for table, file in source.items():
                uploaded = body(client.post(
                    f'{path}/files/{table}', content=file['content'], headers=headers,
                    params={'filename': file['filename'], 'expected_revision': revision},
                ))
                revision = uploaded['revision']
            return path, {'expected_revision': revision}
        try:
            yield client, auth, stage
        finally:
            for path, headers in created:
                assert client.delete(path, headers=headers).status_code in {204, 404}


def import_valid(client, path, params, auth):
    report = body(client.post(path+'/validate', params=params, headers=auth))
    assert report['valid'], report['errors']
    result = body(client.post(path+'/import', params=params, headers=auth))
    assert result['row_count'] == report['row_count']
    return params


def analysis(client, path, auth):
    return {module: body(client.get(f'{path}/analytics/{module}', headers=auth))
            for module in MODULE_IDS}


def block_map(results):
    return {block['id']: block for result in results.values() for block in result['blocks']}


@pytest.mark.parametrize('folder,table,column,row', [
    ('wrong_type', 'orders', 'total_usd', 2),
    ('missing_column', 'orders', 'total_usd', 1),
    ('duplicate_key', 'orders', 'order_id', 3),
    ('broken_fk', 'orders', 'customer_id', 2),
])
def test_stage4_invalid_csv(folder, table, column, row):
    result = validate_files(files(f'invalid/{folder}'))
    assert not result['valid']
    assert (table, column, row) in {(e['table'], e['column'], e['row']) for e in result['errors']}


@pytest.mark.parametrize('folder', AVAILABLE)
def test_stage4_partial_blocks(workspace, folder):
    client, auth, stage = workspace
    path, params = stage(files(f'partial/{folder}'))
    import_valid(client, path, params, auth)
    results = analysis(client, path, auth)
    blocks = block_map(results)
    expected = set(AVAILABLE[folder].split())
    assert len(blocks) == 36
    assert {key for key, block in blocks.items() if block['status'] == 'available'} == expected
    dashboard = body(client.get(path+'/dashboard', headers=auth))
    for block in blocks.values():
        if block['id'] not in expected:
            assert block['status'] == 'unavailable' and not block['rows']
            assert all(item['reason'] for item in block['missing']) and block['missing']
    assert all(metric['value'] is None for metric in dashboard['metrics']
               if metric['status'] == 'unavailable')
    if folder == 'no_discount_column':
        assert {'table': 'orders', 'columns': ['discount_pct']} in [
            {key: item[key] for key in ('table', 'columns')} for item in blocks['6.3']['missing']
        ]
    if folder == 'orders_only':
        assert any(row['discount_pct'] == 0 for row in blocks['6.3']['rows'])


def test_stage4_all_sql_blocks(workspace):
    client, auth, stage = workspace
    path, params = stage(files('full'))
    import_valid(client, path, params, auth)
    blocks = block_map(analysis(client, path, auth))
    assert len(blocks) == 36
    assert all(block['status'] == 'available' and block['rows'] and not block['truncated']
               for block in blocks.values())
    # Captured rows are for regression. Independent calculations are checked separately.
    expected = json.loads((FIXTURES / 'expected_rows.json').read_text(encoding='utf-8'))
    assert set(expected) == set(blocks)
    for key, rows in expected.items():
        assert canonical_rows(blocks[key]['rows']) == canonical_rows(rows), key
    assert_business_totals(client, path, auth, blocks)
    assert_totals_by_block(blocks)


def canonical_rows(rows):
    return sorted(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows)


def assert_business_totals(client, path, auth, blocks):
    """Recalculate business totals directly from CSV fields, without querying PostgreSQL."""
    orders = read_full('orders')
    revenue = sum(Decimal(row['total_usd']) for row in orders)
    dashboard = body(client.get(path+'/dashboard', headers=auth))
    values = {metric['id']: metric['value'] for metric in dashboard['metrics']}
    assert values['revenue'] == float(revenue)
    assert values['orders'] == len(orders)
    assert values['customers'] == len(read_full('customers'))
    assert values['aov'] == pytest.approx(float(revenue / len(orders)), abs=0.005)
    funnel = blocks['1.1']['rows'][0]
    steps = {}
    for event in read_full('events'):
        session_id = event['session_id']
        steps[session_id] = max(steps.get(session_id, 0), int(event['event_type_id']))
    purchased = {order['session_id'] for order in orders if order['session_id']}
    assert [funnel[key] for key in ('total_sessions', 'add_to_cart', 'checkout', 'purchases')] == [
        len(read_full('sessions')), sum(step >= 2 for step in steps.values()),
        sum(step >= 3 for step in steps.values()), len(purchased),
    ]
    assert blocks['2.1']['rows'][0]['abandoned_carts'] == sum(
        step >= 2 and sid not in purchased for sid, step in steps.items()
    )
    assert sum(row['revenue'] for row in blocks['3.2']['rows']) == pytest.approx(
        float(sum(Decimal(order['total_usd']) for order in orders if order['session_id']))
    )
    assert sum(row['monetary'] for row in blocks['4.1']['rows']) == pytest.approx(float(revenue))
    assert sum(row['revenue_usd'] for row in blocks['8.4']['rows']) == pytest.approx(float(revenue))



def assert_totals_by_block(blocks):
    orders = read_full('orders')
    items = read_full('order_items')
    customers = Counter(row['customer_id'] for row in orders)
    sessions = read_full('sessions')
    session_orders = [row for row in orders if row['session_id']]
    revenue = sum(Decimal(row['total_usd']) for row in orders)
    tracked_revenue = sum(Decimal(row['total_usd']) for row in session_orders)
    gross = sum(Decimal(row['unit_price_usd']) * int(row['quantity']) for row in items)
    cost = sum(Decimal(row['unit_cost_usd']) * int(row['quantity']) for row in items)

    def total(block, field):
        return sum(row[field] for row in blocks[block]['rows'])

    checks = {
        **{key: ('total_sessions', len(sessions)) for key in ('1.1', '1.2', '1.3', '1.4')},
        **{key: ('abandoned_carts', 20) for key in ('2.1', '2.2', '2.3', '2.4')},
        '1.5': ('lost', len(sessions)-len(session_orders)),
        '2.5': ('abandoned_sessions', 20),
        '3.1': ('revenue', tracked_revenue), '3.2': ('total_orders', len(session_orders)),
        '3.3': ('gross_profit', tracked_revenue - (cost - Decimal(5))),
        '3.4': ('revenue', tracked_revenue), '3.5': ('sessions_count', len(sessions)),
        '4.1': ('frequency', len(orders)), '4.2': ('frequency', len(orders)),
        '4.3': ('total_revenue', revenue), '4.4': ('customers_count', len(customers)),
        '4.5': ('orders_count', len(orders)), '5.1': ('customers_count', len(customers)),
        '6.3': ('total_orders', len(orders)), '6.4': ('gross_profit', revenue-cost),
        '6.5': ('total_discount_amount', gross-revenue), '6.6': ('revenue_usd', revenue),
        '7.1': ('revenue_before_discounts', gross), '7.2': ('gross_profit', revenue-cost),
        '7.3': ('gross_profit', revenue-cost), '7.4': ('gross_sales_before_discount_usd', gross),
        '8.1': ('gross_profit', revenue-cost), '8.2': ('revenue', revenue),
        '8.3': ('products_count', len({row['product_id'] for row in items})),
        '8.4': ('revenue_usd', revenue),
    }
    for block, (field, value) in checks.items():
        assert total(block, field) == pytest.approx(float(value), abs=0.01), block

    active_months = defaultdict(set)
    for order in orders:
        active_months[order['customer_id']].add(date.fromisoformat(order['order_time'][:7] + '-01'))
    sizes = Counter(min(months) for months in active_months.values())
    activity = Counter((min(months), month_offset(min(months), month))
                       for months in active_months.values() for month in months)
    for row in blocks['5.2']['rows']:
        cohort = date.fromisoformat(row['cohort_month'])
        assert row['active_customers'] == activity[cohort, row['month_number']]
        assert row['retention_rate'] == pytest.approx(
            100 * row['active_customers'] / sizes[cohort], abs=0.005
        )
    last = max(max(months) for months in active_months.values())
    for row in blocks['5.3']['rows']:
        cohort = date.fromisoformat(row['cohort_month'])
        for offset in range(month_offset(cohort, last) + 1):
            assert row[f'm{offset}'] == pytest.approx(100 * activity[cohort, offset] / sizes[cohort], abs=0.005)
    for row in blocks['5.4']['rows']:
        offset = row['month_number']
        observed = [cohort for cohort in sizes if month_offset(cohort, last) >= offset]
        denominator = sum(sizes[cohort] for cohort in observed)
        numerator = sum(activity[cohort, offset] for cohort in observed)
        assert row['cohorts_count'] == len(observed)
        assert row['avg_retention_rate'] == pytest.approx(100 * numerator / denominator, abs=0.005)


def month_offset(start, end):
    return (end.year-start.year) * 12 + end.month-start.month


def test_stage4_unobserved_cohort_month_is_not_zero(workspace):
    client, auth, stage = workspace
    path, params = stage(files('partial/orders_only'))
    import_valid(client, path, params, auth)
    result = body(client.get(path+'/analytics/cohort-analysis', headers=auth))
    matrix = next(block for block in result['blocks'] if block['id'] == '5.3')
    march = next(row for row in matrix['rows'] if row['cohort_month'] == '2026-03-01')
    assert march['m12'] is None
    assert march['m0'] == 100
    january = next(row for row in matrix['rows'] if row['cohort_month'] == '2026-01-01')
    assert january['m5'] == 0


def test_stage4_persists_across_new_connection_and_keeps_owners_separate(workspace, dsn):
    client, auth, stage = workspace
    other = token()
    first, rev1 = stage(files('partial/orders_only'))
    second, rev2 = stage(files('partial/items_only'), other)
    import_valid(client, first, rev1, auth)
    import_valid(client, second, rev2, other)
    with TestClient(app) as fresh_client:
        for path, owner, stranger in [(first, auth, other), (second, other, auth)]:
            own = body(fresh_client.get('/api/datasets', headers=owner))
            assert {row['id'] for row in own} == {'demo', path.rsplit('/', 1)[-1]}
            body(fresh_client.get(path+'/dashboard', headers=owner))
            body(fresh_client.get(path+'/dashboard', headers=stranger), 404)
    uid = first.rsplit('/', 1)[-1]
    assert client.delete(first, headers=auth).status_code == 204
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT to_regnamespace(%s)', (schema_for(uid),)).fetchone()[0] is None
    body(client.get(second+'/dashboard', headers=other))


def test_stage4_expired_file_does_not_silently_shrink_import(workspace, dsn):
    client, auth, stage = workspace
    path, params = stage(files('partial/traffic_only'))
    assert body(client.post(path+'/validate', params=params, headers=auth))['valid']
    uid = path.rsplit('/', 1)[-1]
    with psycopg.connect(dsn) as conn:
        conn.execute("UPDATE app.dataset_files SET expires_at=now()-interval '1 second' "
                     "WHERE dataset_id=%s AND table_name='traffic_sources'", (uid,))
    body(client.post(path+'/import', params=params, headers=auth), 409)
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT to_regnamespace(%s)', (schema_for(uid),)).fetchone()[0] is None
        assert conn.execute('SELECT status FROM app.datasets WHERE id=%s', (uid,)).fetchone()[0] == 'draft'



def test_stage4_copy_rollback_and_retry(workspace, dsn, monkeypatch):
    client, auth, stage = workspace
    path, params = stage(files('partial/orders_only'))
    assert body(client.post(path+'/validate', params=params, headers=auth))['valid']
    copy = dataset_import.write_tables

    def fail_after_copy(conn, schema, uploaded):
        assert copy(conn, schema, uploaded) == {'orders': 46}
        raise psycopg.errors.CheckViolation('stage4 injected failure after COPY')

    monkeypatch.setattr(dataset_import, 'write_tables', fail_after_copy)
    error = body(client.post(path+'/import', params=params, headers=auth), 500)
    assert 'injected' not in error['detail']
    uid = path.rsplit('/', 1)[-1]
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT to_regnamespace(%s)', (schema_for(uid),)).fetchone()[0] is None
        for table, expected in [('dataset_files', 1), ('dataset_import_files', 0)]:
            statement = {
                'dataset_files': 'SELECT count(*) FROM app.dataset_files WHERE dataset_id=%s',
                'dataset_import_files': 'SELECT count(*) FROM app.dataset_import_files WHERE dataset_id=%s',
            }[table]
            assert conn.execute(statement, (uid,)).fetchone()[0] == expected
    monkeypatch.setattr(dataset_import, 'write_tables', copy)
    assert body(client.post(path+'/import', params=params, headers=auth))['row_count'] == 46
    assert body(client.post(path+'/import', params=params, headers=auth))['already_imported']


def test_stage4_invalid_csv_api_blocks_import(workspace):
    client, auth, stage = workspace
    path, params = stage(files('invalid/broken_fk'))
    report = body(client.post(path+'/validate', params=params, headers=auth))
    assert not report['valid']
    assert any(error['column'] == 'customer_id' for error in report['errors'])
    body(client.post(path+'/import', params=params, headers=auth), 409)


def test_stage4_local_performance_25000_orders(workspace, capsys):
    client, auth, stage = workspace
    header = 'order_id,customer_id,order_time,discount_pct,total_usd\n'
    records = ''.join(f'{i},{i%2000+1},2026-{i%6+1:02}-01 10:00:00,0,10.00\n'
                      for i in range(1, 25001))
    start = perf_counter()
    path, params = stage({'orders': {'filename': 'orders.csv', 'content': (header + records).encode()}})
    uploaded = perf_counter()
    import_valid(client, path, params, auth)
    imported = perf_counter()
    dashboard = body(client.get(path+'/dashboard', headers=auth))
    loaded = perf_counter()
    rfm = body(client.get(path+'/analytics/rfm-analysis', headers=auth))
    finished = perf_counter()
    assert dashboard['metrics'][0]['value'] == 250000
    assert any(block['truncated'] for block in rfm['blocks'])
    with capsys.disabled():
        print(f'\n25k orders, seconds: upload={uploaded-start:.3f}, '
              f'validate+import={imported-uploaded:.3f}, dashboard={loaded-imported:.3f}, '
              f'RFM={finished-loaded:.3f}')
