"""HTTP flow tests with a simulated staging store, not a substitute for PostgreSQL tests."""
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI,HTTPException
from fastapi.testclient import TestClient
import pytest
from app import csv_uploads as routes
from app.access import owner_hash

@pytest.fixture
def flow(monkeypatch):
    uid=str(uuid4());row={'id':uid,'revision':0,'validation_report':None,'validated_revision':None};files={}
    owner=owner_hash('Bearer '+'a'*64)
    class Result:
        def __init__(self,value=None):self.value=value
        def fetchone(self):return self.value
        def fetchall(self):return self.value or []
    class Conn:
        def execute(self,sql,args=()):
            if sql.startswith('DELETE FROM app.dataset_files WHERE expires_at'):return Result()
            if sql.startswith('UPDATE app.datasets SET revision=revision+1,validation_report=NULL,validated_revision=NULL WHERE id IN'):return Result()
            if sql.startswith('DELETE FROM app.dataset_files'):
                if 'expires_at' in sql:return Result([])
                old=files.pop(args[1],None);return Result({'table_name':args[1]} if old else None)
            if sql.startswith('SELECT COALESCE(sum(octet_length(content)),0) AS bytes'):
                other=[v for k,v in files.items() if k!=args[1]]
                return Result({'bytes':sum(len(v['content']) for v in other),'rows':sum(v['row_count'] for v in other)})
            if sql.startswith('SELECT COALESCE(sum(octet_length(content)),0) AS n'):return Result({'n':sum(len(v['content']) for k,v in files.items() if k!=args[1])})
            if sql.startswith('INSERT INTO app.dataset_files'):
                _,table,filename,raw,count=args
                saved={'table_name':table,'filename':filename,'content':raw,'row_count':count,'expires_at':datetime.now(timezone.utc)+timedelta(hours=24)}
                files[table]=saved;return Result(saved)
            if sql.startswith('UPDATE app.datasets SET revision=revision+1'):
                row.update(revision=row['revision']+1,validation_report=None,validated_revision=None);return Result({'revision':row['revision']})
            if sql.startswith('SELECT * FROM app.dataset_files'):return Result(list(files.values()))
            if sql.startswith('UPDATE app.datasets SET validation_report='):
                row.update(validation_report=args[0].obj,validated_revision=row['revision']);return Result()
            raise AssertionError(sql)
    @contextmanager
    def connection():yield Conn()
    def lock(conn,id,who):
        if id!=uid or who!=owner:raise HTTPException(404,'Набір не знайдено.')
        return row.copy()
    monkeypatch.setattr(routes,'write_connection',connection)
    monkeypatch.setattr(routes,'dataset_lock',lock)
    monkeypatch.setattr(routes,'rate_limit',lambda conn:None)
    app=FastAPI();app.include_router(routes.router)
    return TestClient(app),uid,{'Authorization':'Bearer '+'a'*64},files,row

def post(client,uid,headers,table,content,revision):
    return client.post(f'/api/datasets/{uid}/files/{table}',params={'filename':table+'.csv','expected_revision':revision},headers=headers,content=content)

def test_upload_validate_reload_replace_delete(flow):
    c,uid,h,files,row=flow
    fixture=Path(__file__).parent/'fixtures/csv-valid'
    revision=0
    for p in sorted(fixture.glob('*.csv')):
        r=post(c,uid,h,p.stem,p.read_bytes(),revision);assert r.status_code==200,r.text
        revision=r.json()['revision']
    assert revision==14
    r=c.post(f'/api/datasets/{uid}/validate?expected_revision={revision}',headers=h)
    assert r.status_code==200 and r.json()['valid'],r.text
    saved=c.get(f'/api/datasets/{uid}/files',headers=h).json()
    assert saved['validation']['valid'] and len(saved['files'])==14
    assert all('content' not in f for f in saved['files'])
    r=post(c,uid,h,'orders',b'bad\nvalue',revision);assert r.status_code==200
    revision=r.json()['revision'];assert row['validation_report'] is None
    r=c.post(f'/api/datasets/{uid}/validate?expected_revision={revision}',headers=h)
    assert not r.json()['valid']
    r=c.delete(f'/api/datasets/{uid}/files/orders?expected_revision={revision}',headers=h)
    assert r.status_code==200 and len(files)==13 and row['validation_report'] is None

def test_stale_revision_and_owner(flow):
    c,uid,h,files,row=flow
    assert post(c,uid,h,'orders',b'order_id\n',99).status_code==409
    assert post(c,uid,{'Authorization':'Bearer '+'b'*64},'orders',b'order_id\n',0).status_code==404
    assert c.get(f'/api/datasets/{uid}/files').status_code==401
    assert c.get(f'/api/datasets/{uid}/files',headers={'Authorization':'Bearer '+'b'*64}).status_code==404
    assert not files

def test_unknown_table_and_limits(flow):
    c,uid,h,_,_=flow
    assert post(c,uid,h,'orders;DROP',b'',0).status_code==422
    assert post(c,uid,h,'orders',b'x'*(2*1024*1024+1),0).status_code==413
    r=c.post(f'/api/datasets/{uid}/files/orders?filename=..%2Forders.csv&expected_revision=0',headers=h,content=b'')
    assert r.status_code==422

def test_format(flow):
    c,_,_,_,_=flow
    tables=c.get('/api/datasets/csv-format').json()['tables']
    assert len(tables)==14
    products=next(t for t in tables if t['name']=='products')
    assert 'margin_usd' not in [c['name'] for c in products['columns']]
