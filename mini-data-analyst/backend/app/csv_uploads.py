"""Persistent bounded staging. Nothing is written to ecommerce here."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.types.json import Jsonb
from .access import owner_hash
from .db import write_connection
from .csv_validation import SCHEMA,MAX_FILE,MAX_ROWS,CSVError,parse_csv,validate_files

router=APIRouter(prefix='/api/datasets')

def dataset_lock(conn,dataset_id,owner):
    try:uid=UUID(dataset_id)
    except ValueError:raise HTTPException(404,'Набір не знайдено.') from None
    row=conn.execute('SELECT id,revision,validation_report,validated_revision,status FROM app.datasets WHERE id=%s AND owner_hash=%s FOR UPDATE',(uid,owner)).fetchone()
    if row is None:raise HTTPException(404,'Набір не знайдено.')
    if row.get('status','draft')!='draft':raise HTTPException(409,'Набір уже імпортовано. Для інших даних створи новий набір.')
    return row

def expect_revision(row,expected):
    if row['revision']!=expected:raise HTTPException(409,'Набір змінено в іншому вікні. Онови список файлів і повтори дію.')

def invalidate(conn,uid):
    return conn.execute('UPDATE app.datasets SET revision=revision+1,validation_report=NULL,validated_revision=NULL WHERE id=%s RETURNING revision',(uid,)).fetchone()['revision']

def cleanup(conn,uid):
    deleted=conn.execute('DELETE FROM app.dataset_files WHERE dataset_id=%s AND expires_at<=now() RETURNING table_name',(uid,)).fetchall()
    if deleted:invalidate(conn,uid)
    return bool(deleted)

def metadata(row):
    try:
        columns,rows,_=parse_csv(bytes(row['content']))
        return {'table':row['table_name'],'filename':row['filename'],'size':len(row['content']),'row_count':len(rows),'columns':columns,'preview':[{k:v[:160] for k,v in r.items()} for r in rows[:5]],'parse_error':None,'expires_at':row['expires_at'].isoformat()}
    except CSVError as e:
        return {'table':row['table_name'],'filename':row['filename'],'size':len(row['content']),'row_count':0,'columns':[],'preview':[],'parse_error':str(e),'expires_at':row['expires_at'].isoformat()}

def rate_limit(conn):
    row=conn.execute("UPDATE app.csv_rate_limits SET requests=CASE WHEN bucket=date_trunc('minute',now()) THEN requests+1 ELSE 1 END,bucket=date_trunc('minute',now()) WHERE scope='global' RETURNING requests").fetchone()
    if row['requests']>120:raise HTTPException(429,'Забагато завантажень. Повтори за хвилину.')

@router.get('/csv-format')
def csv_format():
    return {'tables':[{'name':table,'columns':[{ 'name':name,**col} for name,col in spec['columns'].items() if not col['generated']]} for table,spec in SCHEMA.items()], 'max_file_bytes':MAX_FILE,'max_dataset_bytes':10*1024*1024,'max_rows':MAX_ROWS}

@router.get('/{dataset_id}/files')
def list_files(dataset_id:str,owner:str=Depends(owner_hash)):
    with write_connection() as conn:
        row=dataset_lock(conn,dataset_id,owner)
        expired=cleanup(conn,row['id'])
        files=conn.execute('SELECT * FROM app.dataset_files WHERE dataset_id=%s ORDER BY table_name',(row['id'],)).fetchall()
        revision=row['revision']+int(expired)
    return {'revision':revision,'files':[metadata(f) for f in files], 'validation':row['validation_report'] if not expired and row['validated_revision']==revision else None}

@router.post('/{dataset_id}/files/{table}')
async def upload(dataset_id:str,table:str,request:Request,filename:str=Query(min_length=1,max_length=120),expected_revision:int=Query(ge=0),owner:str=Depends(owner_hash)):
    if table not in SCHEMA:raise HTTPException(422,'Невідома таблиця. Обери таблицю зі списку.')
    if not filename.lower().endswith('.csv') or any(c in filename for c in '/\\\x00\r\n'):raise HTTPException(422,'Потрібна назва CSV-файлу без шляху.')
    # Check ownership before reading the body; it is checked again under a lock on write.
    with write_connection() as conn:dataset_lock(conn,dataset_id,owner)
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>MAX_FILE:raise HTTPException(413,'Максимальний розмір CSV — 2 МіБ.')
        raw.extend(chunk)
    try:_,rows,_=parse_csv(bytes(raw));count=len(rows)
    except CSVError:count=0  # Invalid files may be staged for a precise validation report.
    with write_connection() as conn:
        rate_limit(conn)  # Also serialises the global storage quota across instances.
        row=dataset_lock(conn,dataset_id,owner)
        expect_revision(row,expected_revision)
        conn.execute('UPDATE app.datasets SET revision=revision+1,validation_report=NULL,validated_revision=NULL WHERE id IN (SELECT dataset_id FROM app.dataset_files WHERE expires_at<=now())')
        conn.execute('DELETE FROM app.dataset_files WHERE expires_at<=now()')
        totals=conn.execute('SELECT COALESCE(sum(octet_length(content)),0) AS bytes,COALESCE(sum(row_count),0) AS rows FROM app.dataset_files WHERE dataset_id=%s AND table_name<>%s',(row['id'],table)).fetchone()
        global_bytes=conn.execute('SELECT COALESCE(sum(octet_length(content)),0) AS n FROM app.dataset_files WHERE NOT (dataset_id=%s AND table_name=%s)',(row['id'],table)).fetchone()['n']
        if totals['bytes']+len(raw)>10*1024*1024 or totals['rows']+count>MAX_ROWS:raise HTTPException(413,'Ліміт набору: 10 МіБ і 50 000 записів.')
        if global_bytes+len(raw)>100*1024*1024:raise HTTPException(413,'Тимчасове сховище заповнено. Повтори пізніше або видали зайві файли.')
        saved=conn.execute("INSERT INTO app.dataset_files(dataset_id,table_name,filename,content,row_count) VALUES (%s,%s,%s,%s,%s) ON CONFLICT(dataset_id,table_name) DO UPDATE SET filename=EXCLUDED.filename,content=EXCLUDED.content,row_count=EXCLUDED.row_count,uploaded_at=now(),expires_at=now()+interval '24 hours' RETURNING *",(row['id'],table,filename,bytes(raw),count)).fetchone()
        revision=invalidate(conn,row['id'])
    return {'revision':revision,'file':metadata(saved)}

@router.delete('/{dataset_id}/files/{table}')
def remove_file(dataset_id:str,table:str,expected_revision:int=Query(ge=0),owner:str=Depends(owner_hash)):
    with write_connection() as conn:
        row=dataset_lock(conn,dataset_id,owner);expect_revision(row,expected_revision)
        removed=conn.execute('DELETE FROM app.dataset_files WHERE dataset_id=%s AND table_name=%s RETURNING table_name',(row['id'],table)).fetchone()
        if removed is None:raise HTTPException(404,'Файл не знайдено.')
        revision=invalidate(conn,row['id'])
    return {'revision':revision}

@router.post('/{dataset_id}/validate')
def validate(dataset_id:str,expected_revision:int=Query(ge=0),owner:str=Depends(owner_hash)):
    with write_connection() as conn:
        rate_limit(conn)
        row=dataset_lock(conn,dataset_id,owner)
        if cleanup(conn,row['id']):
            # Commit expired-file cleanup, report a stale revision on the next call.
            return {'revision':row['revision']+1,'valid':False,'error_count':1,'errors':[{'table':'','file':'','row':None,'column':None,'message':'Строк зберігання файлів минув. Онови список і завантаж їх повторно.'}],'tables':[],'missing_tables':list(SCHEMA),'row_count':0,'errors_truncated':False}
        expect_revision(row,expected_revision)
        files=conn.execute('SELECT * FROM app.dataset_files WHERE dataset_id=%s',(row['id'],)).fetchall()
        result=validate_files({f['table_name']:f for f in files})
        # Keep response/report size bounded even for very long text cells.
        for table in result['tables']:
            table['preview']=[{k:v[:160] for k,v in r.items()} for r in table['preview']]
        result['revision']=row['revision']
        conn.execute('UPDATE app.datasets SET validation_report=%s,validated_revision=revision WHERE id=%s',(Jsonb(result),row['id']))
    return result

