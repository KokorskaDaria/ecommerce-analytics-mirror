"""Stage 1: private dataset drafts. No CSV import or schema creation yet."""
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from .access import owner_hash
from .db import connection, write_connection
from .dataset_schema import drop_schema,lock_key
from .registry import MODULES, csv_columns, module_availability

router = APIRouter(prefix='/api/datasets')
DEMO = {'id':'demo','name':'Демонстраційний датасет','is_demo':True,
        'source':'PostgreSQL','validation_status':'not_checked','available_module_count':None,
        'status':'ready','file_count':0}

class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator('name')
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value or any(ord(c)<32 or ord(c)==127 for c in value):
            raise ValueError('Вкажи назву без службових символів.')
        return value

def public_dataset(row):
    available = 0
    if row['status'] == 'ready':
        supplied = csv_columns(row['validation_report'])
        available = sum(module_availability(key, supplied)['status'] != 'unavailable' for key in MODULES)
    updated_at = row.get('updated_at') or row['created_at']
    return {'updated_at':updated_at.isoformat(), 'row_count':row.get('row_count', 0),
            'id':str(row['id']), 'name':row['name'], 'created_at':row['created_at'].isoformat(),
            'status':row['status'], 'is_demo':False, 'source':'CSV', 'file_count':row.get('file_count',0),
            'validation_status':('valid' if row.get('validation_report',{}).get('valid') else 'invalid') if row.get('validation_report') else 'not_checked', 'available_module_count':available}

@router.get('')
def list_datasets(authorization: str | None = Header(default=None)):
    # Public demo remains accessible without a browser token.
    if authorization is None:
        return [DEMO]
    owner = owner_hash(authorization)
    with connection() as conn:
        rows = conn.execute("""SELECT d.id, d.name, d.status, d.created_at, d.updated_at,
                   CASE WHEN d.status='ready' OR
                          (d.validated_revision=d.revision AND NOT staged.expired)
                        THEN d.validation_report END AS validation_report,
                   CASE WHEN d.status='ready' THEN imported.file_count
                        ELSE staged.file_count END AS file_count,
                   CASE WHEN d.status='ready' THEN d.imported_rows
                        ELSE staged.row_count END AS row_count
            FROM app.datasets d
            CROSS JOIN LATERAL (
                SELECT count(*) AS file_count FROM app.dataset_import_files
                WHERE dataset_id=d.id
            ) imported
            CROSS JOIN LATERAL (
                SELECT count(*) FILTER (WHERE expires_at>now()) AS file_count,
                       COALESCE(sum(row_count) FILTER (WHERE expires_at>now()),0) AS row_count,
                       COALESCE(bool_or(expires_at<=now()),false) AS expired
                FROM app.dataset_files WHERE dataset_id=d.id
            ) staged
            WHERE d.owner_hash=%s ORDER BY d.created_at DESC,d.id
            """, (owner,)).fetchall()
    return [DEMO, *map(public_dataset, rows)]

class DatasetStart(DatasetCreate):
    request_id: UUID | None = None


@router.post('', status_code=201)
def create_dataset(body: DatasetStart, owner: str = Depends(owner_hash)):
    with write_connection() as conn:
        # Serialise quota checks across serverless instances, not only in process memory.
        conn.execute('SELECT pg_advisory_xact_lock(6724011)')
        request_id = getattr(body, 'request_id', None)
        if request_id is not None:
            existing = conn.execute(
                'SELECT id,name,status,created_at,updated_at,validation_report FROM app.datasets WHERE id=%s AND owner_hash=%s',
                (request_id, owner),
            ).fetchone()
            if existing:
                return public_dataset(existing)
        count = conn.execute('SELECT count(*) AS n FROM app.datasets WHERE owner_hash=%s', (owner,)).fetchone()['n']
        total = conn.execute('SELECT count(*) AS n FROM app.datasets').fetchone()['n']
        if count >= 10 or total >= 200:
            raise HTTPException(409, 'Досягнуто ліміту наборів. Видали непотрібну чернетку або звернися до власника застосунку.')
        conn.execute('INSERT INTO app.owners(token_hash) VALUES (%s) ON CONFLICT DO NOTHING', (owner,))
        row = conn.execute('INSERT INTO app.datasets(id,owner_hash,name) VALUES (%s,%s,%s) ON CONFLICT(id) DO NOTHING RETURNING id,name,status,created_at,updated_at', (request_id or uuid4(),owner,body.name)).fetchone()
        if row is None:
            raise HTTPException(409, 'Не вдалося створити чернетку. Відкрий вкладку завантаження повторно.')
    return public_dataset(row)

@router.delete('/{dataset_id}', status_code=204)
def delete_dataset(dataset_id: str, owner: str = Depends(owner_hash)):
    if dataset_id == 'demo':
        raise HTTPException(403, 'Демонстраційний набір не можна видалити.')
    try:
        uid = UUID(dataset_id)
    except ValueError:
        raise HTTPException(404, 'Набір не знайдено.') from None
    with write_connection() as conn:
        conn.execute('SELECT pg_advisory_xact_lock(%s)',(lock_key(uid),))
        current=conn.execute('SELECT schema_name FROM app.datasets WHERE id=%s AND owner_hash=%s FOR UPDATE',(uid,owner)).fetchone()
        if current is None:raise HTTPException(404,'Набір не знайдено.')
        if current['schema_name']:drop_schema(conn,current['schema_name'],uid)
        row = conn.execute('DELETE FROM app.datasets WHERE id=%s AND owner_hash=%s RETURNING id', (uid,owner)).fetchone()
        if row is None:
            raise HTTPException(404, 'Набір не знайдено.')
        conn.execute('DELETE FROM app.owners o WHERE token_hash=%s AND NOT EXISTS (SELECT 1 FROM app.datasets d WHERE d.owner_hash=o.token_hash)', (owner,))
    return Response(status_code=204)

