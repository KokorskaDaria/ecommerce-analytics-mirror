"""HTTP contract tests with an explicitly simulated DB; integration tests below use PostgreSQL."""
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from app import datasets

TOKEN_A='a'*64
TOKEN_B='b'*64

@pytest.fixture
def client(monkeypatch):
    rows={}
    class Result:
        def __init__(self, data): self.data=data
        def fetchone(self): return self.data
        def fetchall(self): return self.data
    class Conn:
        def execute(self, query, args=()):
            if query.startswith('SELECT pg_advisory') or query.startswith('INSERT INTO app.owners') or query.startswith('DELETE FROM app.owners'):
                return Result(None)
            if query.startswith('SELECT count(*)'):
                return Result({'n':sum(r['owner_hash']==args[0] for r in rows.values()) if args else len(rows)})
            if query.startswith('INSERT INTO app.datasets'):
                uid,owner,name=args
                row=dict(id=uid,owner_hash=owner,name=name,status='draft',created_at=datetime.now(timezone.utc))
                rows[uid]=row
                return Result(row)
            if (query.startswith('SELECT id,name') or query.startswith('SELECT d.id')):
                return Result([r for r in rows.values() if r['owner_hash']==args[0]])
            if query.startswith('SELECT schema_name'):
                uid,owner=args
                r=rows.get(uid)
                return Result({'schema_name':None} if r and r['owner_hash']==owner else None)
            if query.startswith('DELETE FROM app.datasets'):
                uid,owner=args
                row=rows.get(uid)
                return Result(rows.pop(uid) if row and row['owner_hash']==owner else None)
            raise AssertionError(query)
    @contextmanager
    def connection(): yield Conn()
    monkeypatch.setattr(datasets,'connection',connection)
    monkeypatch.setattr(datasets,'write_connection',connection)
    app=FastAPI();app.include_router(datasets.router)
    return TestClient(app)

def auth(token=TOKEN_A): return {'Authorization':'Bearer '+token}

def test_public_demo(client):
    assert client.get('/api/datasets').json()==[datasets.DEMO]

def test_auto_access_required(client):
    for header in [{},{'Authorization':'Bearer short'},{'Authorization':'Bearer '+'A'*64}]:
        assert client.post('/api/datasets',headers=header,json={'name':'Test'}).status_code==401

def test_create_list_and_delete(client):
    response=client.post('/api/datasets',headers=auth(),json={'name':'  Магазин  '})
    assert response.status_code==201
    row=response.json(); UUID(row['id']);assert row['name']=='Магазин'
    assert row['status']=='draft' and row['file_count']==0
    assert 'owner_hash' not in row
    assert len(client.get('/api/datasets',headers=auth()).json())==2
    assert client.delete('/api/datasets/'+row['id'],headers=auth()).status_code==204
    assert len(client.get('/api/datasets',headers=auth()).json())==1

def test_owner_isolation(client):
    uid=client.post('/api/datasets',headers=auth(),json={'name':'Private'}).json()['id']
    assert len(client.get('/api/datasets',headers=auth(TOKEN_B)).json())==1
    assert client.delete('/api/datasets/'+uid,headers=auth(TOKEN_B)).status_code==404
    assert client.delete('/api/datasets/'+uid,headers=auth()).status_code==204

def test_demo_protected_and_invalid_id(client):
    assert client.delete('/api/datasets/demo',headers=auth()).status_code==403
    assert client.delete('/api/datasets/not-a-uuid',headers=auth()).status_code==404

@pytest.mark.parametrize('name',['',' '*3,'x'*101,'test\nname'])
def test_bad_names(client,name):
    assert client.post('/api/datasets',headers=auth(),json={'name':name}).status_code==422

def test_quota(client):
    for i in range(10): assert client.post('/api/datasets',headers=auth(),json={'name':str(i)}).status_code==201
    assert client.post('/api/datasets',headers=auth(),json={'name':'11'}).status_code==409


def test_cors_allows_automatic_access(monkeypatch):
    monkeypatch.setenv('FRONTEND_ORIGINS','https://ecommerce-analytics-coursework.vercel.app')
    from app.main import app
    c=TestClient(app)
    origin=next(m.kwargs['allow_origins'][0] for m in app.user_middleware if 'allow_origins' in m.kwargs)
    response=c.options('/api/datasets',headers={
        'Origin':origin,
        'Access-Control-Request-Method':'POST',
        'Access-Control-Request-Headers':'authorization,content-type',
    })
    assert response.status_code==200
    assert response.headers['access-control-allow-origin']==origin
    assert 'DELETE' in response.headers['access-control-allow-methods']
    assert c.get('/api/datasets').json()==[datasets.DEMO]
    assert c.get('/api/datasets/not-demo/dashboard').status_code==401

