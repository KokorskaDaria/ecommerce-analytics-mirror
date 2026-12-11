from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import psycopg
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import main as routes
from app.analytics import normalize, run_block, combine_status
from app.registry import MODULES, load_blocks


def test_registered_sql_and_diagnostics_excluded():
    blocks=[b for key in MODULES for b in load_blocks(key)]
    assert len(blocks)==36
    assert len({b['id'] for b in blocks})==36
    assert all('current_database' not in b['sql'] for b in blocks)
    assert all(b['id'] not in {'6.1','6.2'} for b in blocks)
    assert all('ecommerce.' in b['sql'] for b in blocks)


def test_json_types():
    assert normalize({'amount':Decimal('12.25'),'day':date(2026,1,1),'duration':timedelta(seconds=30),'empty':None}) == {'amount':12.25,'day':'2026-01-01','duration':'0:00:30','empty':None}


def test_status_never_claims_all_available():
    assert combine_status([{'status':'available'},{'status':'unavailable'}])=='partial'
    assert combine_status([{'status':'unavailable'}])=='unavailable'
    assert combine_status([{'status':'available'}])=='available'
    assert combine_status([])=='unavailable'


def test_row_limit_and_null(monkeypatch):
    monkeypatch.setenv('ANALYTICS_ROW_LIMIT','2')
    conn=Mock()
    @contextmanager
    def transaction():yield
    conn.transaction=transaction
    conn.execute.return_value.description=[SimpleNamespace(name='revenue',type_code=1700)]
    conn.execute.return_value.fetchmany.return_value=[{'revenue':Decimal('10.00')},{'revenue':None},{'revenue':Decimal('5')}]
    result=run_block(conn,{'id':'x','title':'Test','sql':'SELECT 1'})
    assert result['truncated'] is True
    assert result['rows']==[{'revenue':10.0},{'revenue':None}]
    assert result['columns'][0]['type']=='number'
    conn.execute.return_value.fetchmany.assert_called_once_with(3)


def test_missing_column_does_not_leak_connection_string():
    conn=Mock()
    @contextmanager
    def transaction():yield
    conn.transaction=transaction
    conn.execute.side_effect=psycopg.errors.UndefinedColumn('secret-url-should-not-be-returned')
    result=run_block(conn,{'id':'x','title':'Test','sql':'SELECT 1'})
    assert result['status']=='unavailable'
    assert result['rows']==[]
    assert 'secret-url' not in str(result)


def test_health_unknown_routes_and_no_secrets(monkeypatch):
    monkeypatch.delenv('DATABASE_URL',raising=False)
    with TestClient(app) as client:
        assert client.get('/api/health').json()=={'status':'ok','database_configured':False}
        assert client.get('/api/datasets/another/dashboard').status_code==401
        assert client.get('/api/datasets/demo/analytics/no-such-module').status_code==404
        response=client.get('/api/datasets/demo/dashboard')
        assert response.status_code==503
        assert 'DATABASE_URL' in response.json()['detail']
        assert response.headers['cache-control']=='no-store'
        assert len(client.get('/api/modules').json())==8
        assert client.post('/api/datasets/demo/validate').status_code==401


def test_database_down_returns_safe_error(monkeypatch):
    @contextmanager
    def failed():
        raise psycopg.OperationalError('postgresql://name:password@private-host/db')
        yield
    monkeypatch.setattr(routes,'connection',failed)
    with TestClient(app) as client:
        response=client.get('/api/datasets/demo/dashboard')
        assert response.status_code==503
        assert 'password' not in response.text
        assert 'private-host' not in response.text

