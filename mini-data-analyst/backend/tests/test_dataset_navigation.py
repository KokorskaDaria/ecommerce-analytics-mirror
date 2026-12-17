from datetime import datetime
from uuid import uuid4

from test_stage4 import body, dsn, files, workspace


def test_creation_retries_and_metadata_share_one_postgres_record(workspace):
    client, auth, _ = workspace
    name = 'Навігація QA'
    payload = {'name': name, 'request_id': str(uuid4())}
    first = body(client.post('/api/datasets', headers=auth, json=payload), 201)
    uid = first['id']
    path = f'/api/datasets/{uid}'

    def metadata():
        matches = [row for row in body(client.get('/api/datasets', headers=auth)) if row['id'] == uid]
        assert len(matches) == 1
        return matches[0]

    try:
        retry = body(client.post('/api/datasets', headers=auth, json=payload), 201)
        assert retry['id'] == uid
        assert metadata()['updated_at'] == first['created_at']
        orders = files('partial/orders_only')['orders']
        upload = body(client.post(path+'/files/orders', headers=auth, content=orders['content'],
                                  params={'filename': 'orders.csv', 'expected_revision': 0}))
        params = {'expected_revision': upload['revision']}
        assert body(client.post(path+'/validate', headers=auth, params=params))['valid']
        draft = metadata()
        assert (draft['status'], draft['file_count'], draft['row_count']) == ('draft', 1, 46)
        edit = f'{path}/edit/{uuid4()}/save'
        renamed = body(client.post(edit, headers=auth, params=params, json={'name': 'Чернетка QA'}))
        assert renamed['name'] == 'Чернетка QA'
        state = body(client.get(path+'/files', headers=auth))
        assert state['validation']['revision'] == state['revision']
        imported = body(client.post(path+'/import', headers=auth, params={'expected_revision': state['revision']}))
        assert imported['row_count'] == 46
        ready = metadata()
        assert (ready['status'], ready['file_count'], ready['row_count']) == ('ready', 1, 46)
        assert datetime.fromisoformat(ready['updated_at']) > datetime.fromisoformat(draft['updated_at'])
        assert ready['created_at'] == first['created_at']
        state = body(client.get(path+'/edit', headers=auth))
        renamed = body(client.post(edit, headers=auth, params={'expected_revision': state['revision']},
                                  json={'name': 'Імпортовано QA'}))
        assert renamed['row_count'] == 46
        assert metadata() == renamed
        assert datetime.fromisoformat(renamed['updated_at']) > datetime.fromisoformat(ready['updated_at'])
        assert body(client.get(path+'/dashboard', headers=auth))['dataset_id'] == uid
    finally:
        assert client.delete(path, headers=auth).status_code == 204
