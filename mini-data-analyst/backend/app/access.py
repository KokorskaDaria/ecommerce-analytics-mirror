"""Anonymous browser capability. Never log the Authorization header or token."""
import hashlib
import re
from fastapi import Header, HTTPException

def owner_hash(authorization: str | None = Header(default=None)) -> str:
    match = re.fullmatch(r'Bearer ([0-9a-f]{64})', authorization or '')
    if not match:
        raise HTTPException(401, 'Для власних наборів потрібен автоматичний доступ браузера.')
    return hashlib.sha256(match[1].encode('ascii')).hexdigest()
