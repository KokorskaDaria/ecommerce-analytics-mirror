import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / '.env', override=False)

@dataclass(frozen=True)
class Settings:
    database_url: str
    origins: tuple[str, ...]
    row_limit: int
    timeout_ms: int

def settings() -> Settings:
    return Settings(
        database_url=os.getenv('DATABASE_URL', ''),
        origins=tuple(x.strip().rstrip('/') for x in os.getenv('FRONTEND_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if x.strip()),
        row_limit=max(1, min(int(os.getenv('ANALYTICS_ROW_LIMIT', '500')), 5000)),
        timeout_ms=max(1000, min(int(os.getenv('STATEMENT_TIMEOUT_MS', '15000')), 60000)),
    )
