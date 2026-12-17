"""Stage individual replacement files, then publish the complete candidate atomically."""
import csv
import io
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import Field

from .access import owner_hash
from .csv_uploads import expect_revision, rate_limit
from .csv_validation import MAX_FILE, SCHEMA, validate_files
from .dataset_import import write_tables
from .dataset_schema import check_schema, create_schema, drop_schema, lock_key, schema_for
from .datasets import DatasetCreate, public_dataset
from .db import connection, write_connection

router = APIRouter(prefix='/api/datasets')
MAX_DATASET_BYTES = 10 * 1024 * 1024
MAX_STORAGE_BYTES = 100 * 1024 * 1024


class EditPlan(DatasetCreate):
    replace: list[str] = Field(default_factory=list, max_length=len(SCHEMA))
    remove: list[str] = Field(default_factory=list, max_length=len(SCHEMA))


def get_dataset(conn, uid, owner, *, allow_draft=False, for_update=False):
    query = 'SELECT * FROM app.datasets WHERE id=%s AND owner_hash=%s'
    row = conn.execute(query + (' FOR UPDATE' if for_update else ''), (uid, owner)).fetchone()
    if row is None:
        raise HTTPException(404, 'Набір не знайдено.')
    if row['status'] != 'ready' and not allow_draft:
        raise HTTPException(409, 'Спочатку імпортуй набір.')
    return row


def lock_ready(conn, uid, owner, revision=None, *, allow_draft=False):
    conn.execute('SELECT pg_advisory_xact_lock(%s)', (lock_key(uid),))
    row = get_dataset(conn, uid, owner, allow_draft=allow_draft, for_update=True)
    if revision is not None:
        expect_revision(row, revision)
    return row


def manifest(conn, uid):
    return {file['table_name']: file for file in conn.execute(
        'SELECT table_name,filename,row_count,size_bytes FROM app.dataset_import_files '
        'WHERE dataset_id=%s ORDER BY table_name', (uid,)
    ).fetchall()}


@router.get('/{uid}/edit')
def edit_state(uid: UUID, owner: str = Depends(owner_hash)):
    with connection() as conn:
        row = get_dataset(conn, uid, owner, allow_draft=True)
        return {'name': row['name'], 'revision': row['revision'],
                'files': list(manifest(conn, uid).values())}


@router.post('/{uid}/edit/{edit_id}/files/{table}')
async def stage_file(uid: UUID, edit_id: UUID, table: str, request: Request,
                     filename: str = Query(min_length=1, max_length=120),
                     expected_revision: int = Query(ge=0), owner: str = Depends(owner_hash)):
    if table not in SCHEMA:
        raise HTTPException(422, 'Обери відому таблицю.')
    if not filename.lower().endswith('.csv') or any(c in filename for c in '/\\\x00\r\n'):
        raise HTTPException(422, 'Обери CSV-файл із коректною назвою.')
    with connection() as conn:
        expect_revision(get_dataset(conn, uid, owner), expected_revision)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_FILE:
            raise HTTPException(413, 'Максимальний розмір CSV — 2 МіБ.')
        raw.extend(chunk)
    with write_connection() as conn:
        rate_limit(conn)
        lock_ready(conn, uid, owner, expected_revision)
        conn.execute('DELETE FROM app.dataset_edit_files WHERE expires_at<=now()')
        usage = conn.execute(
            'SELECT COALESCE(sum(octet_length(content)),0) AS total, '
            'COALESCE(sum(octet_length(content)) FILTER (WHERE dataset_id=%s AND edit_id=%s),0) AS edit '
            'FROM app.dataset_edit_files WHERE (dataset_id,edit_id,table_name)<>(%s,%s,%s)',
            (uid, edit_id, uid, edit_id, table),
        ).fetchone()
        if usage['edit'] + len(raw) > MAX_DATASET_BYTES or usage['total'] + len(raw) > MAX_STORAGE_BYTES:
            raise HTTPException(413, 'Недостатньо місця для файлів. Ліміт одного набору — 10 МіБ.')
        conn.execute(
            "INSERT INTO app.dataset_edit_files(dataset_id,edit_id,table_name,filename,content) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT(dataset_id,edit_id,table_name) DO UPDATE SET filename=EXCLUDED.filename,"
            "content=EXCLUDED.content,expires_at=now()+interval '24 hours'",
            (uid, edit_id, table, filename, bytes(raw)),
        )
    return {'table': table}


@router.delete('/{uid}/edit/{edit_id}', status_code=204)
def cancel_edit(uid: UUID, edit_id: UUID, owner: str = Depends(owner_hash)):
    with write_connection() as conn:
        lock_ready(conn, uid, owner)
        clear_edit(conn, uid, edit_id)
    return Response(status_code=204)


def clear_edit(conn, uid, edit_id):
    conn.execute('DELETE FROM app.dataset_edit_files WHERE dataset_id=%s AND edit_id=%s',
                 (uid, edit_id))


def retain_table(conn, schema, table, columns, meta):
    # CSV headers retain their original meaning for SQL availability. Typed rows
    # are copied directly on save, retaining defaults from the original import.
    header = sql.SQL(',').join(map(sql.Identifier, columns))
    cursor = conn.execute(sql.SQL('SELECT {} FROM {}.{}').format(
        header, sql.Identifier(schema), sql.Identifier(table)
    ))
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(columns)
    for row in cursor:
        writer.writerow([str(row[column]).lower() if isinstance(row[column], bool)
                         else row[column] for column in columns])
    return {**meta, 'content': buffer.getvalue().encode(), 'retained': True}


def candidate(conn, row, edit_id, plan, current):
    replace, remove = set(plan.replace), set(plan.remove)
    if replace & remove or not replace <= SCHEMA.keys() or not remove <= current.keys():
        raise HTTPException(422, 'Перевір список замінених і видалених таблиць.')
    staged = {file['table_name']: file for file in conn.execute(
        'SELECT table_name,filename,content,octet_length(content) AS size_bytes '
        'FROM app.dataset_edit_files WHERE dataset_id=%s AND edit_id=%s '
        'AND table_name=ANY(%s) AND expires_at>now()', (row['id'], edit_id, list(replace))
    ).fetchall()}
    if staged.keys() != replace:
        raise HTTPException(409, 'Частина файлів тимчасового редагування відсутня. Завантаж їх повторно.')
    old_schema = check_schema(row['schema_name'], row['id'])
    headers = {table['table']: table['columns'] for table in row['validation_report']['tables']}
    for table in current.keys() - replace - remove:
        staged[table] = retain_table(conn, old_schema, table, headers[table], current[table])
    size = sum(file['size_bytes'] for file in staged.values())
    if size > MAX_DATASET_BYTES:
        raise HTTPException(413, 'Загальний розмір CSV перевищує 10 МіБ.')
    report = validate_files(staged)
    for table in report['tables']:
        table['preview'] = [{key: value[:160] for key, value in item.items()} for item in table['preview']]
    return staged, size, report


@router.post('/{uid}/edit/{edit_id}/validate')
def validate_edit(uid: UUID, edit_id: UUID, plan: EditPlan, expected_revision: int = Query(ge=0),
                  owner: str = Depends(owner_hash)):
    with connection(repeatable=False) as conn:
        # Share the same lock as analytics so schema and metadata stay in step.
        conn.execute('SELECT pg_advisory_xact_lock_shared(%s)', (lock_key(uid),))
        row = get_dataset(conn, uid, owner)
        expect_revision(row, expected_revision)
        if not (plan.replace or plan.remove):
            return {**row['validation_report'], 'revision': expected_revision}
        _, _, report = candidate(conn, row, edit_id, plan, manifest(conn, uid))
        return {**report, 'revision': expected_revision}


@router.post('/{uid}/edit/{edit_id}/save')
def save_edit(uid: UUID, edit_id: UUID, plan: EditPlan, expected_revision: int = Query(ge=0),
              owner: str = Depends(owner_hash)):
    try:
        with write_connection() as conn:
            rate_limit(conn)
            rename_only = not (plan.replace or plan.remove)
            row = lock_ready(conn, uid, owner, expected_revision, allow_draft=rename_only)
            current = manifest(conn, uid)
            revision = row['revision'] + 1
            if rename_only:
                updated = conn.execute(
                    'UPDATE app.datasets SET name=%s,revision=%s,validated_revision='
                    'CASE WHEN validated_revision=revision THEN %s ELSE validated_revision END,'
                    'validation_report=CASE WHEN validated_revision=revision AND validation_report IS NOT NULL '
                    "THEN jsonb_set(validation_report,'{revision}',to_jsonb(%s::int)) ELSE validation_report END "
                    'WHERE id=%s RETURNING updated_at',
                    (plan.name, revision, revision, revision, uid),
                ).fetchone()
                clear_edit(conn, uid, edit_id)
                counts = {'file_count': len(current), 'row_count': row['imported_rows']}
                if row['status'] == 'draft':
                    counts = conn.execute(
                        'SELECT count(*) AS file_count, COALESCE(sum(row_count),0) AS row_count '
                        'FROM app.dataset_files WHERE dataset_id=%s AND expires_at>now()', (uid,)
                    ).fetchone()
                return public_dataset({**row, **updated, **counts, 'name': plan.name})
            files, size, report = candidate(conn, row, edit_id, plan, current)
            if not report['valid']:
                return {'validation': {**report, 'revision': expected_revision}}
            total = conn.execute(
                "SELECT COALESCE(sum(imported_bytes),0) AS n FROM app.datasets WHERE status='ready' AND id<>%s",
                (uid,),
            ).fetchone()['n']
            if total + size > MAX_STORAGE_BYTES:
                raise HTTPException(413, 'Досягнуто ліміту збережених імпортів.')
            old_schema = check_schema(row['schema_name'], uid)
            schema = f'{schema_for(uid)}_v{revision}'
            create_schema(conn, schema, files.keys())
            counts = write_tables(conn, schema, files, old_schema)
            conn.execute('DELETE FROM app.dataset_import_files WHERE dataset_id=%s', (uid,))
            with conn.cursor() as cursor:
                cursor.executemany(
                    'INSERT INTO app.dataset_import_files(dataset_id,table_name,filename,row_count,size_bytes) '
                    'VALUES (%s,%s,%s,%s,%s)',
                    [(uid, table, file['filename'], counts[table], file['size_bytes'])
                     for table, file in files.items()],
                )
            report['revision'] = revision
            updated = conn.execute(
                'UPDATE app.datasets SET name=%s,schema_name=%s,revision=%s,validated_revision=%s,'
                'imported_revision=%s,validation_report=%s,imported_rows=%s,imported_bytes=%s,imported_at=now() '
                'WHERE id=%s RETURNING updated_at', (plan.name, schema, revision, revision, revision, Jsonb(report),
                               sum(counts.values()), size, uid),
            ).fetchone()
            drop_schema(conn, old_schema, uid)
            clear_edit(conn, uid, edit_id)
            return public_dataset({**row, **updated, 'name': plan.name, 'file_count': len(files), 'row_count': sum(counts.values()), 'validation_report': report})
    except psycopg.Error as exc:
        status = 503 if isinstance(exc, psycopg.OperationalError) else 500
        raise HTTPException(status, 'Не вдалося оновити набір. Попередні дані збережено.') from exc
