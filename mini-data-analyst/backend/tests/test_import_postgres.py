"""Opt-in full integration test: separate PostgreSQL DB with migrations 001–003.
No production credentials should be used. Creates only its own datasets/schemas.
"""
import os,secrets
from pathlib import Path
import pytest
import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from app.main import app
from app.registry import MODULES,load_blocks
from app.analytics import normalize
from app.dataset_schema import schema_for,qualify
from app import dataset_import

@pytest.mark.skipif(not os.getenv('DATASET_TEST_DATABASE_URL'),reason='Separate PostgreSQL test database not configured')
def test_import_two_datasets_all_modules_rollback_retry_and_delete(monkeypatch):
    dsn=os.environ['DATASET_TEST_DATABASE_URL'];monkeypatch.setenv('DATABASE_URL',dsn)
    c=TestClient(app);h={'Authorization':'Bearer '+secrets.token_hex(32)};other={'Authorization':'Bearer '+secrets.token_hex(32)}
    ids=[]
    fixture=Path(__file__).parent/'fixtures/csv-valid'
    def stage(name,total):
        r=c.post('/api/datasets',headers=h,json={'name':name});assert r.status_code==201,r.text
        uid=r.json()['id'];ids.append(uid);revision=0
        for p in sorted(fixture.glob('*.csv')):
            raw=p.read_bytes()
            if p.name=='orders.csv':raw=raw.replace(b'90.00',total.encode())
            r=c.post(f'/api/datasets/{uid}/files/{p.stem}',headers=h,params={'filename':p.name,'expected_revision':revision},content=raw)
            assert r.status_code==200,r.text
            revision=r.json()['revision']
        r=c.post(f'/api/datasets/{uid}/validate?expected_revision={revision}',headers=h)
        assert r.status_code==200 and r.json()['valid'],r.text
        return uid,revision
    try:
        a,rev_a=stage('Store A','90.00')
        original=dataset_import.write_tables
        def failure(*args):raise RuntimeError('simulated import failure after schema creation')
        monkeypatch.setattr(dataset_import,'write_tables',failure)
        with pytest.raises(RuntimeError):c.post(f'/api/datasets/{a}/import?expected_revision={rev_a}',headers=h)
        with psycopg.connect(dsn,row_factory=dict_row) as conn:
            assert conn.execute('SELECT status FROM app.datasets WHERE id=%s',(a,)).fetchone()['status']=='draft'
            assert conn.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s',(schema_for(a),)).fetchone() is None
            assert conn.execute('SELECT count(*) AS n FROM app.dataset_files WHERE dataset_id=%s',(a,)).fetchone()['n']==14
        monkeypatch.setattr(dataset_import,'write_tables',original)
        r=c.post(f'/api/datasets/{a}/import?expected_revision={rev_a}',headers=h);assert r.status_code==200,r.text
        assert c.post(f'/api/datasets/{a}/import?expected_revision={rev_a}',headers=h).json()['already_imported']
        b,rev_b=stage('Store B','180.00')
        assert c.post(f'/api/datasets/{b}/import?expected_revision={rev_b}',headers=h).status_code==200
        for uid,revenue in [(a,90),(b,180)]:
            dash=c.get(f'/api/datasets/{uid}/dashboard',headers=h);assert dash.status_code==200,dash.text
            metrics={m['id']:m['value'] for m in dash.json()['metrics']}
            assert metrics=={'revenue':revenue,'orders':1,'customers':1,'aov':revenue}
            assert dash.json()['dataset_id']==uid
            assert c.get(f'/api/datasets/{uid}/dashboard',headers=other).status_code==404
            assert c.delete(f'/api/datasets/{uid}',headers=other).status_code==404
            for module in MODULES:
                response=c.get(f'/api/datasets/{uid}/analytics/{module}',headers=h)
                assert response.status_code==200,response.text
                assert response.json()['status']=='available',response.json()
                with psycopg.connect(dsn,row_factory=dict_row) as conn:
                    for spec,block in zip(load_blocks(module),response.json()['blocks']):
                        expected=normalize(conn.execute(qualify(spec['sql'],schema_for(uid))).fetchmany(block['row_limit']))
                        assert block['rows']==expected,(uid,module,spec['id'])
            assert c.post(f'/api/datasets/{uid}/validate?expected_revision=14',headers=h).status_code==409
        assert c.delete(f'/api/datasets/{a}',headers=h).status_code==204
        assert c.get(f'/api/datasets/{a}/dashboard',headers=h).status_code==404
        assert c.get(f'/api/datasets/{b}/dashboard',headers=h).status_code==200
        with psycopg.connect(dsn) as conn:
            assert conn.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s',(schema_for(a),)).fetchone() is None
    finally:
        for uid in ids:c.delete(f'/api/datasets/{uid}',headers=h)
