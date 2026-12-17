"""Optional integration tests against the user's restored dataset (read-only)."""
import os
from pathlib import Path
import pytest
import psycopg
from psycopg.rows import dict_row
from app.analytics import run_block, normalize
from app.registry import MODULES,load_blocks

DSN=os.getenv('TEST_DATABASE_URL')
pytestmark=pytest.mark.skipif(not DSN,reason='TEST_DATABASE_URL is not configured; no real-dataset checks performed')


def test_all_sql_matches_direct_postgresql(monkeypatch):
    # The actual source SQL and the API result must match on the same snapshot.
    monkeypatch.setenv('ANALYTICS_ROW_LIMIT','500')
    with psycopg.connect(DSN,row_factory=dict_row) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        conn.execute("SET LOCAL statement_timeout='30s'")
        for module in MODULES:
            for spec in load_blocks(module):
                actual=run_block(conn,spec)
                assert actual['status']=='available', spec['source']
                expected=normalize(conn.execute(spec['sql']).fetchmany(501))
                assert actual['rows']==expected[:500], spec['source']
                assert actual['truncated']==(len(expected)>500)


def test_missing_field_rolls_back_only_savepoint():
    with psycopg.connect(DSN,row_factory=dict_row) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        invalid=run_block(conn,{'id':'missing','title':'Test','sql':'SELECT missing_test_column FROM ecommerce.orders'})
        assert invalid['status']=='unavailable'
        valid=run_block(conn,{'id':'valid','title':'Test','sql':'SELECT COUNT(*) AS value FROM ecommerce.orders'})
        assert valid['status']=='available'
