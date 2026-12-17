"""Opt-in: use a SEPARATE test database with migration 001 applied."""
import os
import secrets
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from app import datasets

@pytest.mark.skipif(not os.getenv('DATASET_TEST_DATABASE_URL'),reason='Separate PostgreSQL test database not configured')
def test_postgres_isolation_and_deletion(monkeypatch):
    url=os.environ['DATASET_TEST_DATABASE_URL']
    @contextmanager
    def connect():
        with psycopg.connect(url,row_factory=dict_row) as conn:
            with conn.transaction():
                conn.execute("SET LOCAL statement_timeout='10s'")
                yield conn
    monkeypatch.setattr(datasets,'connection',connect)
    monkeypatch.setattr(datasets,'write_connection',connect)
    app=FastAPI();app.include_router(datasets.router)
    client=TestClient(app)
    a={'Authorization':'Bearer '+secrets.token_hex(32)}
    b={'Authorization':'Bearer '+secrets.token_hex(32)}
    uid=None
    try:
        response=client.post('/api/datasets',headers=a,json={'name':'Integration test'})
        assert response.status_code==201,response.text
        uid=response.json()['id']
        assert any(r['id']==uid for r in client.get('/api/datasets',headers=a).json())
        assert all(r['id']!=uid for r in client.get('/api/datasets',headers=b).json())
        assert client.delete('/api/datasets/'+uid,headers=b).status_code==404
        assert client.delete('/api/datasets/'+uid,headers=a).status_code==204
        assert all(r['id']!=uid for r in client.get('/api/datasets',headers=a).json())
    finally:
        if uid: client.delete('/api/datasets/'+uid,headers=a)
