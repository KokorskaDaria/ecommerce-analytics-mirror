from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,Query
from psycopg import sql
from .access import owner_hash
from .db import write_connection
from .csv_uploads import rate_limit,expect_revision
from .csv_validation import SCHEMA,parse_csv,convert,validate_files
from .dataset_schema import schema_for,create_schema,lock_key

router=APIRouter(prefix='/api/datasets')

def insertion_order():
    pending=set(SCHEMA);done=[]
    while pending:
        ready=sorted(t for t in pending if all(f['table'] not in pending for f in SCHEMA[t]['foreign']))
        if not ready:raise ValueError('Cyclic schema dependency')
        done.extend(ready);pending.difference_update(ready)
    return done

ORDER=insertion_order()

def write_tables(conn,schema,files,source_schema=None):
    counts={}
    for table in ORDER:
        if table not in files:
            continue
        file = files[table]
        if file.get('retained'):
            columns = sql.SQL(',').join(
                sql.Identifier(column) for column, spec in SCHEMA[table]['columns'].items()
                if not spec['generated']
            )
            statement = sql.SQL('INSERT INTO {}.{} ({}) SELECT {} FROM {}.{}').format(
                sql.Identifier(schema), sql.Identifier(table), columns, columns,
                sql.Identifier(source_schema), sql.Identifier(table),
            )
            counts[table] = conn.execute(statement).rowcount
        else:
            header, rows, _ = parse_csv(bytes(file['content']))
            columns = [column for column in header if not SCHEMA[table]['columns'][column]['generated']]
            if rows:
                statement = sql.SQL('COPY {}.{} ({}) FROM STDIN').format(
                    sql.Identifier(schema), sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, columns))
                )
                with conn.cursor() as cursor:
                    with cursor.copy(statement) as copy:
                        for row in rows:
                            copy.write_row([convert(row[column], SCHEMA[table]['columns'][column]) for column in columns])
            counts[table] = len(rows)
        # Preserve provided IDs but leave future generated IDs above the imported maximum.
        primary=SCHEMA[table]['primary']
        if len(primary)==1:
            column=primary[0]
            sequence=conn.execute('SELECT pg_get_serial_sequence(%s,%s) AS seq',(schema+'.'+table,column)).fetchone()['seq']
            if sequence:
                maximum=conn.execute(sql.SQL('SELECT max({}) AS n FROM {}.{}').format(sql.Identifier(column),sql.Identifier(schema),sql.Identifier(table))).fetchone()['n']
                conn.execute('SELECT setval(%s::regclass,%s,%s)',(sequence,max(1,maximum or 1),maximum is not None and maximum>=1))
    return counts

@router.post('/{dataset_id}/import')
def import_dataset(dataset_id:str,expected_revision:int=Query(ge=0),owner:str=Depends(owner_hash)):
    try:uid=UUID(dataset_id)
    except ValueError:raise HTTPException(404,'Набір не знайдено.') from None
    with write_connection() as conn:
        rate_limit(conn)  # Shared lock serialises import storage quota with other writes.
        conn.execute('SELECT pg_advisory_xact_lock(%s)',(lock_key(uid),))
        row=conn.execute('SELECT * FROM app.datasets WHERE id=%s AND owner_hash=%s FOR UPDATE',(uid,owner)).fetchone()
        if row is None:raise HTTPException(404,'Набір не знайдено.')
        if row['status']=='ready':
            if row['imported_revision']!=expected_revision:raise HTTPException(409,'Цей набір уже імпортовано з іншою ревізією.')
            return {'id':str(uid),'status':'ready','row_count':row['imported_rows'],'already_imported':True}
        expect_revision(row,expected_revision)
        validated = row['validation_report'] or {}
        if row['validated_revision']!=row['revision'] or not validated.get('valid'):
            raise HTTPException(409,'Спочатку успішно перевір CSV поточної ревізії.')
        files=conn.execute('SELECT * FROM app.dataset_files WHERE dataset_id=%s AND expires_at>now()',(uid,)).fetchall()
        by_table={f['table_name']:f for f in files}
        report=validate_files(by_table)
        if not report['valid'] or report['missing_tables'] != validated['missing_tables']:raise HTTPException(409,'Файли відсутні, прострочені або більше не проходять перевірку. Завантаж і перевір їх повторно.')
        size=sum(len(f['content']) for f in files)
        total=conn.execute('SELECT COALESCE(sum(imported_bytes),0) AS n FROM app.datasets WHERE status=%s',('ready',)).fetchone()['n']
        if total+size>100*1024*1024:raise HTTPException(413,'Досягнуто ліміту збережених імпортів застосунку.')
        schema=schema_for(uid)
        create_schema(conn,schema, by_table.keys())
        counts=write_tables(conn,schema,by_table)
        for f in files:
            conn.execute('INSERT INTO app.dataset_import_files(dataset_id,table_name,filename,row_count,size_bytes) VALUES (%s,%s,%s,%s,%s)',(uid,f['table_name'],f['filename'],counts[f['table_name']],len(f['content'])))
        conn.execute("UPDATE app.datasets SET status='ready',schema_name=%s,imported_revision=revision,imported_at=now(),imported_rows=%s,imported_bytes=%s WHERE id=%s",(schema,sum(counts.values()),size,uid))
        conn.execute('DELETE FROM app.dataset_files WHERE dataset_id=%s',(uid,))
    return {'id':str(uid),'status':'ready','row_count':sum(counts.values()),'already_imported':False}
