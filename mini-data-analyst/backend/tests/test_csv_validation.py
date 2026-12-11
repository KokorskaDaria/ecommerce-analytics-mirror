from pathlib import Path
from copy import deepcopy
import pytest
from app.csv_validation import validate_files,parse_csv,CSVError,SCHEMA,MAX_FILE

@pytest.fixture
def files():
    return {p.stem:{'filename':p.name,'content':p.read_bytes()} for p in (Path(__file__).parent/'fixtures/csv-valid').glob('*.csv')}

def replace(files,table,column,value,row=0):
    import csv,io
    headers,records,_=parse_csv(files[table]['content']);records[row][column]=value
    text=io.StringIO();writer=csv.DictWriter(text,headers);writer.writeheader();writer.writerows(records)
    files[table]['content']=text.getvalue().encode()

def test_complete_valid(files):
    result=validate_files(files)
    assert result['valid'],result['errors']
    assert result['row_count']==20

def test_missing_table_is_reported_without_blocking_partial_import(files):
    del files['orders']
    result = validate_files(files)
    assert result['valid'] and 'orders' in result['missing_tables']

@pytest.mark.parametrize('table,column,value',[
 ('customers','email',''),('customers','age','abc'),('customers','age','13'),
 ('countries','code','uk'),('orders','discount_pct','101'),('orders','total_usd','NaN'),
 ('order_items','quantity','0'),('reviews','rating','6'),('events','qty','-1'),
 ('customers','signup_date','2026-02-30'),('sessions','start_time','2026-02-01T10:00:00Z'),
 ('customers','marketing_opt_in','yes'),('products','price_usd','1.999'),
 ('customers','customer_id','2147483648'),('products','cost_usd','-1'),
 ('reviews','review_time','2026-01-01 00:00:00'),('events','session_id','999'),
 ('reviews','product_id','999'),('devices','name','a'*21),
])
def test_invalid_values(files,table,column,value):
    replace(files,table,column,value)
    result=validate_files(files)
    assert not result['valid']
    assert any(e['table']==table and column in (e['column'] or '') for e in result['errors'])

def test_reordered_columns(files):
    import csv,io
    headers,rows,_=parse_csv(files['orders']['content']);stream=io.StringIO();writer=csv.DictWriter(stream,list(reversed(headers)));writer.writeheader();writer.writerows(rows)
    files['orders']['content']=stream.getvalue().encode()
    assert validate_files(files)['valid']

def test_generated_and_wrong_column(files):
    files['products']['content']=files['products']['content'].replace(b'cost_usd',b'margin_usd')
    result=validate_files(files);assert not result['valid']
    assert any('Обчислювана' in e['message'] for e in result['errors'])

def test_duplicate_primary(files):
    headers,rows,_=parse_csv(files['events']['content'])
    replace(files,'events','event_id','1',row=1)
    assert any('Дублікат' in e['message'] for e in validate_files(files)['errors'])

def test_duplicate_composite(files):
    raw=files['order_items']['content'];files['order_items']['content']=raw+raw.splitlines(keepends=True)[1]
    assert any(e['column']=='order_id, product_id' and 'Дублікат' in e['message'] for e in validate_files(files)['errors'])

def test_nulls_and_header_only(files):
    files['reviews']['content']=files['reviews']['content'].splitlines()[0]+b'\n'
    replace(files,'sessions','customer_id','')
    assert validate_files(files)['valid']

def test_unknown_header(files):
    files['orders']['content']=files['orders']['content'].replace(b'total_usd',b'total')
    result=validate_files(files)
    assert any(e['column']=='total' for e in result['errors'])
    assert any(e['column']=='total_usd' for e in result['errors'])

@pytest.mark.parametrize('raw',[b'',b'\xff',b'a,a\n1,2',b'a,b\n1,2,3',b'a,b\n"unterminated',b'a\x00,b'])
def test_malformed(raw):
    with pytest.raises(CSVError):parse_csv(raw)

def test_semicolon_multiline():
    h,r,lines=parse_csv(b'a;b\n1;"two\nlines"\n')
    assert r==[{'a':'1','b':'two\nlines'}] and lines==[3]

def test_size_and_errors_limit(files):
    with pytest.raises(CSVError):parse_csv(b'x'*(MAX_FILE+1))
    files['events']['content']=b'event_id,session_id,event_time,event_type_id\n'+b'wrong,1,no,1\n'*250
    result=validate_files(files);assert result['error_count']>200 and len(result['errors'])==200 and result['errors_truncated']

def test_original_not_mutated(files):
    original=deepcopy(files);validate_files(files);assert files==original

def test_all_tables_and_keys():
    assert len(SCHEMA)==14
    assert SCHEMA['order_items']['primary']==['order_id','product_id']
    assert SCHEMA['products']['columns']['margin_usd']['generated']
