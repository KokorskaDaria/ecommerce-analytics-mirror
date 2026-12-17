"""Run only against a separate database with migrations 001 and 002 applied."""
import os,secrets
from pathlib import Path
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from app import datasets,csv_uploads

@pytest.mark.skipif(not os.getenv('DATASET_TEST_DATABASE_URL'),reason='Separate PostgreSQL test database not configured')
def test_persistent_csv_flow(monkeypatch):
    @contextmanager
    def connect():
        with psycopg.connect(os.environ['DATASET_TEST_DATABASE_URL'],row_factory=dict_row) as conn:
            with conn.transaction():
                conn.execute("SET LOCAL statement_timeout='15s'")
                yield conn
    for module in (datasets,csv_uploads):
        monkeypatch.setattr(module,'write_connection',connect)
    monkeypatch.setattr(datasets,'connection',connect)
    app=FastAPI();app.include_router(datasets.router);app.include_router(csv_uploads.router)
    c=TestClient(app);h={'Authorization':'Bearer '+secrets.token_hex(32)};other={'Authorization':'Bearer '+secrets.token_hex(32)}
    uid=None
    try:
        response=c.post('/api/datasets',headers=h,json={'name':'CSV integration test'});assert response.status_code==201,response.text
        uid=response.json()['id'];revision=0
        for p in sorted((Path(__file__).parent/'fixtures/csv-valid').glob('*.csv')):
            r=c.post(f'/api/datasets/{uid}/files/{p.stem}',params={'filename':p.name,'expected_revision':revision},headers=h,content=p.read_bytes())
            assert r.status_code==200,r.text
            revision=r.json()['revision']
        assert c.get(f'/api/datasets/{uid}/files',headers=other).status_code==404
        result=c.post(f'/api/datasets/{uid}/validate?expected_revision={revision}',headers=h)
        assert result.status_code==200 and result.json()['valid'],result.text
        assert c.get(f'/api/datasets/{uid}/files',headers=h).json()['validation']['valid']
        rows=c.get('/api/datasets',headers=h).json();entry=next(x for x in rows if x['id']==uid)
        assert entry['file_count']==14 and entry['validation_status']=='valid'
        stale=c.delete(f'/api/datasets/{uid}/files/orders?expected_revision=0',headers=h)
        assert stale.status_code==409
        assert c.delete(f'/api/datasets/{uid}/files/orders?expected_revision={revision}',headers=h).status_code==200
        assert c.get(f'/api/datasets/{uid}/files',headers=h).json()['validation'] is None
        assert c.delete(f'/api/datasets/{uid}',headers=h).status_code==204
        with connect() as conn:
            assert conn.execute('SELECT count(*) AS n FROM app.dataset_files WHERE dataset_id=%s',(uid,)).fetchone()['n']==0
    finally:
        if uid:c.delete(f'/api/datasets/{uid}',headers=h)
