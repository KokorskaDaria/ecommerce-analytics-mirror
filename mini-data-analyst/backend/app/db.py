from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from .config import settings

class DatabaseNotConfigured(Exception):
    pass

@contextmanager
def connection(repeatable=True):
    config = settings()
    if not config.database_url:
        raise DatabaseNotConfigured()
    # No DSN or underlying connection errors are logged or returned to the browser.
    with psycopg.connect(config.database_url, connect_timeout=10, row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY' if repeatable else 'SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ ONLY')
            conn.execute("SELECT set_config('statement_timeout', %s, true)", (str(config.timeout_ms),))
            yield conn


@contextmanager
def write_connection():
    config = settings()
    if not config.database_url:
        raise DatabaseNotConfigured()
    with psycopg.connect(config.database_url, connect_timeout=10, row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('statement_timeout', %s, true)", (str(config.timeout_ms),))
            conn.execute("SET LOCAL lock_timeout = '5s'")
            yield conn

