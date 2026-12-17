import psycopg
import pytest

from app import dataset_edit
from app.csv_validation import validate_files
from app.dataset_schema import schema_for
from test_stage4 import body, dsn, files, import_valid, token, workspace


def test_empty_tables_and_missing_headers():
    source = files('partial/orders_only')
    orders = source['orders']
    empty = {**orders, 'content': orders['content'].splitlines()[0] + b'\n'}
    result = validate_files({'orders': empty})
    assert not result['valid'] and result['row_count'] == 0
    assert result['error_count'] == 1
    reviews = files('full')['reviews']
    result = validate_files({**source, 'reviews': {
        **reviews, 'content': reviews['content'].splitlines()[0] + b'\n',
    }})
    assert result['valid']
    result = validate_files(files('invalid/missing_column'))
    assert [(e['column'], e['row']) for e in result['errors']] == [('total_usd', 1)]


def open_edit(client, path, auth):
    from uuid import uuid4
    current = body(client.get(path+'/edit', headers=auth))
    return path+'/edit/'+str(uuid4()), {'expected_revision': current['revision']}


def upload(client, edit, params, auth, table, file):
    body(client.post(f'{edit}/files/{table}', headers=auth,
                     params={**params, 'filename': file['filename']}, content=file['content']))


def revenue(client, path, auth):
    metrics = body(client.get(path+'/dashboard', headers=auth))['metrics']
    return next(metric['value'] for metric in metrics if metric['id'] == 'revenue')


@pytest.fixture
def editing(workspace, dsn):
    # Keep the existing shared API rate limit from depending on test execution order.
    # dsn has already verified that this points to the dedicated local test database.
    with psycopg.connect(dsn) as conn:
        conn.execute("UPDATE app.csv_rate_limits SET requests=0 WHERE scope='global'")
    client, auth, stage = workspace
    path, revision = stage(files('partial/orders_only'))
    import_valid(client, path, revision, auth)
    return client, auth, path


def test_add_replace_remove_and_rename_keeps_id(editing, dsn):
    client, auth, path = editing
    uid = path.rsplit('/', 1)[-1]
    edit, params = open_edit(client, path, auth)
    upload(client, edit, params, auth, 'order_items', files('full')['order_items'])
    plan = {'name': 'Оновлений набір', 'replace': ['order_items']}
    assert body(client.post(edit+'/validate', params=params, headers=auth, json=plan))['valid']
    assert revenue(client, path, auth) == 6632.90
    result = body(client.post(edit+'/save', params=params, headers=auth, json=plan))
    assert (result['id'], result['name'], result['file_count']) == (uid, plan['name'], 2)
    assert body(client.get(path+'/analytics/abc-analysis', headers=auth))['status'] == 'available'
    assert revenue(client, path, auth) == 6632.90
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT to_regnamespace(%s)', (schema_for(uid),)).fetchone()[0] is None

    edit, params = open_edit(client, path, auth)
    source = files('full')
    changed = source['orders']['content'].replace(b',12.00', b',13.00')
    assert changed != source['orders']['content']
    upload(client, edit, params, auth, 'orders', {**source['orders'], 'content': changed})
    upload(client, edit, params, auth, 'customers', source['customers'])
    plan = {'name': 'Продажі', 'replace': ['orders', 'customers'], 'remove': ['order_items']}
    result = body(client.post(edit+'/save', params=params, headers=auth, json=plan))
    assert result['id'] == uid and result['file_count'] == 2
    assert body(client.get(path+'/analytics/abc-analysis', headers=auth))['status'] == 'unavailable'
    assert revenue(client, path, auth) == 6633.90


def test_edit_cancel_and_stale_revision(editing):
    client, auth, path = editing
    edit, params = open_edit(client, path, auth)
    upload(client, edit, params, auth, 'order_items', files('full')['order_items'])
    assert client.delete(edit, headers=auth).status_code == 204
    plan = {'name': 'Зміни', 'replace': ['order_items']}
    body(client.post(edit+'/save', params=params, headers=auth, json=plan), 409)
    body(client.get(path+'/edit', headers=token()), 404)
    body(client.post(edit+'/save', params=params, headers=token(), json={'name': 'Інший'}), 404)
    assert revenue(client, path, auth) == 6632.90
    assert body(client.post(edit+'/save', params=params, headers=auth, json={'name': 'Продажі'}))['name'] == 'Продажі'
    body(client.post(edit+'/save', params=params, headers=auth, json={'name': 'Інша версія'}), 409)


def test_edit_rejects_invalid_and_rolls_back_after_copy(editing, monkeypatch, dsn):
    client, auth, path = editing
    edit, params = open_edit(client, path, auth)
    upload(client, edit, params, auth, 'orders', files('invalid/wrong_type')['orders'])
    plan = {'name': 'Не застосовувати', 'replace': ['orders']}
    result = body(client.post(edit+'/save', params=params, headers=auth, json=plan))
    assert not result['validation']['valid']
    assert revenue(client, path, auth) == 6632.90
    assert body(client.get(path+'/edit', headers=auth))['name'] == 'Stage 4 synthetic'
    empty = body(client.post(edit+'/save', params=params, headers=auth,
                             json={'name': 'Порожній', 'remove': ['orders']}))
    assert not empty['validation']['valid']

    upload(client, edit, params, auth, 'order_items', files('full')['order_items'])
    original = dataset_edit.write_tables

    def fail_after_copy(*args):
        assert original(*args)['order_items'] == 61
        raise psycopg.errors.CheckViolation('simulated failure')

    monkeypatch.setattr(dataset_edit, 'write_tables', fail_after_copy)
    plan = {'name': 'Спроба', 'replace': ['order_items']}
    body(client.post(edit+'/save', params=params, headers=auth, json=plan), 500)
    assert revenue(client, path, auth) == 6632.90
    metadata = body(client.get(path+'/edit', headers=auth))
    assert metadata['revision'] == params['expected_revision'] and len(metadata['files']) == 1
    uid = path.rsplit('/', 1)[-1]
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT to_regnamespace(%s)', (f"{schema_for(uid)}_v{metadata['revision']+1}",)).fetchone()[0] is None
    monkeypatch.setattr(dataset_edit, 'write_tables', original)
    assert body(client.post(edit+'/save', params=params, headers=auth, json=plan))['file_count'] == 2
