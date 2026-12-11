"""Only trusted server SQL can be mapped to a registered, generated schema."""
import re
from pathlib import Path
from uuid import UUID
import sqlparse
from sqlparse.tokens import Name
from psycopg import sql

TEMPLATE=Path(__file__).with_name('dataset_template.sql').read_text()

def schema_for(dataset_id):
    return 'ds_'+UUID(str(dataset_id)).hex

def check_schema(schema,dataset_id=None):
    match = re.fullmatch(r'(ds_[0-9a-f]{32})(?:_v[1-9][0-9]{0,9})?', schema or '')
    if not match or (dataset_id is not None and match[1] != schema_for(dataset_id)):
        raise ValueError('Invalid dataset schema')
    return schema

def qualify(query,schema):
    if schema=='ecommerce':return query
    check_schema(schema)
    result=[]
    for statement in sqlparse.parse(query):
        tokens=list(statement.flatten())
        for i,token in enumerate(tokens):
            if token.ttype in Name and token.value=='ecommerce' and i+1<len(tokens) and tokens[i+1].value=='.':
                result.append('"'+schema+'"')
            else:result.append(token.value)
    return ''.join(result)

def create_schema(conn,schema,tables=None):
    check_schema(schema)
    conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    conn.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM PUBLIC').format(sql.Identifier(schema)))
    # Template comes from versioned schema.sql, never from an uploaded file.
    for statement in sqlparse.split(TEMPLATE):
        if tables is not None:
            foreign = re.match(
                r'ALTER TABLE (?:ONLY )?__DATASET_SCHEMA__\.(\w+)\s+'
                r'ADD CONSTRAINT \w+ FOREIGN KEY \([^)]*\) REFERENCES __DATASET_SCHEMA__\.(\w+)',
                statement,
            )
            if foreign and any(table not in tables for table in foreign.groups()):
                continue
        conn.execute(statement.replace('__DATASET_SCHEMA__', '"'+schema+'"'))

def drop_schema(conn,schema,dataset_id):
    check_schema(schema,dataset_id)
    conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))

def lock_key(dataset_id):
    return int.from_bytes(UUID(str(dataset_id)).bytes[:8],byteorder='big',signed=True)
