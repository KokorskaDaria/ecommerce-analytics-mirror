from contextlib import asynccontextmanager
from datetime import datetime, timezone
import psycopg
from fastapi import FastAPI, HTTPException, Response, Header
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .db import connection, DatabaseNotConfigured
from .registry import MODULES, load_blocks, csv_columns
from .analytics import dashboard_result, module_result
from .datasets import router as datasets_router
from .csv_uploads import router as csv_router
from .dataset_import import router as import_router
from .dataset_edit import router as edit_router
from .access import owner_hash
from .dataset_schema import check_schema,lock_key
from uuid import UUID

@asynccontextmanager
async def lifespan(app):
    for module in MODULES:
        load_blocks(module)  # Fail startup on missing/invalid source files.
    yield

app=FastAPI(title='Міні дата-аналітик API',version='0.2.0',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=list(settings().origins),allow_methods=['GET','POST','DELETE'],allow_headers=['Content-Type','Authorization'])

@app.middleware('http')
async def no_store(request,call_next):
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    return response

@app.exception_handler(DatabaseNotConfigured)
async def no_database(request,error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503,content={'detail':'DATABASE_URL ще не налаштовано на backend. Додай рядок Neon у backend/.env.'})

@app.exception_handler(psycopg.OperationalError)
async def offline(request,error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503,content={'detail':'Не вдалося підключитися до PostgreSQL. Перевір налаштування Neon на сервері.'})

@app.exception_handler(psycopg.Error)
async def query_failed(request,error):
    from fastapi.responses import JSONResponse
    code=getattr(error,'sqlstate',None)
    if code=='57014':
        return JSONResponse(status_code=504,content={'detail':'SQL-запит перевищив час очікування. Повтори запит або перевір індекси БД.'})
    return JSONResponse(status_code=500,content={'detail':'Не вдалося виконати SQL-блок. Перевір відповідність схеми вихідному schema.sql.','code':code})

def resolve_dataset(conn,dataset_id,authorization):
    if dataset_id=='demo':return 'ecommerce', None
    owner=owner_hash(authorization)
    try:uid=UUID(dataset_id)
    except ValueError:raise HTTPException(404,'Набір не знайдено.') from None
    conn.execute('SELECT pg_advisory_xact_lock_shared(%s)',(lock_key(uid),))
    row=conn.execute('SELECT schema_name,status,validation_report FROM app.datasets WHERE id=%s AND owner_hash=%s',(uid,owner)).fetchone()
    if row is None:raise HTTPException(404,'Набір не знайдено.')
    if row['status']!='ready':raise HTTPException(409,'Набір ще не імпортовано. Відкрий його, перевір файли та підтвердь імпорт.')
    try:return check_schema(row['schema_name'],uid), csv_columns(row['validation_report'])
    except ValueError:raise HTTPException(503,'Набір тимчасово недоступний.') from None

def timestamp(result):
    return {**result,'generated_at':datetime.now(timezone.utc).isoformat()}

@app.get('/api/health')
def health():
    return {'status':'ok','database_configured':bool(settings().database_url)}

@app.get('/api/ready')
def ready():
    with connection() as conn:
        conn.execute('SELECT 1').fetchone()
        exists=conn.execute("SELECT to_regclass('ecommerce.orders') AS orders, to_regclass('ecommerce.customers') AS customers").fetchone()
    if not all(exists.values()):
        raise HTTPException(503,'З’єднання є, але схема ecommerce не містить orders та customers. Віднови свій датасет.')
    return {'status':'ready','schema':'ecommerce'}

app.include_router(datasets_router)
app.include_router(csv_router)
app.include_router(import_router)
app.include_router(edit_router)

@app.get('/api/modules')
def modules():
    return [{'id':key,'name':val[1],'blocks':[{'id':b['id'],'title':b['title'],'source':b['source']} for b in load_blocks(key)]} for key,val in MODULES.items()]

@app.get('/api/datasets/{dataset_id}/dashboard')
def dashboard(dataset_id:str,authorization:str|None=Header(default=None)):
    if dataset_id!='demo':owner_hash(authorization)
    context=connection() if dataset_id=='demo' else connection(repeatable=False)
    with context as conn:
        schema,supplied=resolve_dataset(conn,dataset_id,authorization)
        return timestamp(dashboard_result(conn,dataset_id,schema,supplied))

@app.get('/api/datasets/{dataset_id}/analytics/{module_id}')
def analysis(dataset_id:str,module_id:str,authorization:str|None=Header(default=None)):
    if dataset_id!='demo':owner_hash(authorization)
    if module_id not in MODULES:
        raise HTTPException(404,'Невідомий модуль')
    context=connection() if dataset_id=='demo' else connection(repeatable=False)
    with context as conn:
        schema,supplied=resolve_dataset(conn,dataset_id,authorization)
        return timestamp(module_result(conn,module_id,dataset_id,schema,supplied))


