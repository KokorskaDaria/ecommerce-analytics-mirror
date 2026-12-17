from contextlib import contextmanager
from uuid import uuid4
from pathlib import Path
import pytest
from fastapi import HTTPException
from app import dataset_import as service
from app.dataset_schema import qualify,schema_for,check_schema,TEMPLATE,lock_key
from app.csv_validation import SCHEMA,parse_csv
from app.registry import MODULES,load_blocks

def test_dependency_order():
    assert len(service.ORDER)==14 and len(set(service.ORDER))==14
    for table in service.ORDER:
        for fk in SCHEMA[table]['foreign']:assert service.ORDER.index(fk['table'])<service.ORDER.index(table)

def test_query_mapping_changes_only_schema_identifiers():
    schema=schema_for(uuid4());query="-- ecommerce.orders\nSELECT 'ecommerce.orders' AS note, * FROM ecommerce.orders"
    result=qualify(query,schema)
    assert "'ecommerce.orders'" in result and '-- ecommerce.orders' in result
    assert f'FROM "{schema}".orders' in result
    for module in MODULES:
        for block in load_blocks(module):
            assert qualify(block['sql'],schema).replace('"'+schema+'"','ecommerce')==block['sql']
            assert qualify(block['sql'],'ecommerce')==block['sql']

@pytest.mark.parametrize('bad',['ecommerce','public','ds_bad','ds_'+'a'*32+';DROP SCHEMA ecommerce',''])
def test_schema_guard(bad):
    with pytest.raises(ValueError):check_schema(bad)

def test_schema_bound_to_uuid():
    uid=uuid4();assert check_schema(schema_for(uid),uid)==schema_for(uid)
    with pytest.raises(ValueError):check_schema(schema_for(uid),uuid4())
    assert -(2**63)<=lock_key(uid)<2**63

def test_template_is_complete_and_isolated():
    assert TEMPLATE.count('CREATE TABLE ')==14
    assert TEMPLATE.count('CREATE FUNCTION ')==2
    assert TEMPLATE.count('CREATE TRIGGER ')==2
    assert TEMPLATE.count('CREATE OR REPLACE VIEW ')==1
    assert 'NULL::integer AS session_id' not in TEMPLATE
    assert 'ecommerce' not in TEMPLATE and 'OWNER TO' not in TEMPLATE
    assert 'REFERENCES __DATASET_SCHEMA__.order_items(order_id, product_id)' in TEMPLATE

@pytest.fixture
def staged(monkeypatch):
    uid=uuid4();files=[dict(table_name=p.stem,filename=p.name,content=p.read_bytes()) for p in (Path(__file__).parent/'fixtures/csv-valid').glob('*.csv')]
    row={'id':uid,'status':'draft','revision':14,'validated_revision':14,'validation_report':{'valid':True,'missing_tables':[]}}
    calls=[];created=[];events=[]
    class Result:
        def __init__(self,value):self.value=value
        def fetchone(self):return self.value
        def fetchall(self):return self.value
    class Conn:
        def execute(self,query,args=()):
            calls.append((query,args))
            if query.startswith('SELECT * FROM app.datasets'):return Result(row or None)
            if query.startswith('SELECT * FROM app.dataset_files'):return Result(files)
            if query.startswith('SELECT COALESCE'):return Result({'n':0})
            return Result(None)
    @contextmanager
    def connection():
        try:yield Conn();events.append('commit')
        except BaseException:events.append('rollback');created.clear();raise
    monkeypatch.setattr(service,'write_connection',connection)
    monkeypatch.setattr(service,'rate_limit',lambda conn:None)
    monkeypatch.setattr(service,'create_schema',lambda conn,schema,tables:created.append(schema))
    monkeypatch.setattr(service,'write_tables',lambda conn,schema,files:{k:len(parse_csv(bytes(v['content']))[1]) for k,v in files.items()})
    return uid,row,calls,events,created

def test_import_commits_ready_metadata_and_removes_staging(staged):
    uid,row,calls,events,created=staged
    result=service.import_dataset(str(uid),14,'owner')
    assert result['row_count']==20 and result['status']=='ready'
    assert events==['commit'] and created==[schema_for(uid)]
    assert sum(q.startswith('INSERT INTO app.dataset_import_files') for q,_ in calls)==14
    assert any("status='ready'" in q for q,_ in calls)
    assert any(q.startswith('DELETE FROM app.dataset_files') for q,_ in calls)

def test_failed_write_rolls_back_and_does_not_mark_ready(staged,monkeypatch):
    uid,row,calls,events,created=staged
    def failed(*args):raise RuntimeError('simulated copy failure')
    monkeypatch.setattr(service,'write_tables',failed)
    with pytest.raises(RuntimeError):service.import_dataset(str(uid),14,'owner')
    assert events==['rollback'] and not created
    assert not any("status='ready'" in q or q.startswith('DELETE FROM app.dataset_files') for q,_ in calls)

def test_idempotent_and_stale_retry(staged):
    uid,row,calls,events,created=staged;row.update(status='ready',imported_revision=14,imported_rows=20)
    assert service.import_dataset(str(uid),14,'owner')['already_imported'] and not created
    with pytest.raises(HTTPException) as exc:service.import_dataset(str(uid),13,'owner')
    assert exc.value.status_code==409

def test_validation_required(staged):
    uid,row,calls,events,created=staged;row['validated_revision']=13
    with pytest.raises(HTTPException) as exc:service.import_dataset(str(uid),14,'owner')
    assert exc.value.status_code==409 and not created

def test_unknown_owner_before_creation(staged):
    uid,row,calls,events,created=staged;row.clear()
    with pytest.raises(HTTPException) as exc:service.import_dataset(str(uid),14,'different-owner')
    assert exc.value.status_code==404 and not created
