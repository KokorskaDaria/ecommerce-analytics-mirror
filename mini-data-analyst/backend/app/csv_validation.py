"""Fixed ecommerce CSV format. No execution of SQL supplied by a user."""
import csv
import io
import json
import re
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

SCHEMA=json.loads(Path(__file__).with_name('csv_schema.json').read_text())
MAX_FILE=2*1024*1024
MAX_ROWS=50000
MAX_ERRORS=200
csv.field_size_limit(MAX_FILE)

class CSVError(ValueError): pass

def parse_csv(raw, *, retained=False):
    if not retained and len(raw)>MAX_FILE: raise CSVError('Файл перевищує 2 МіБ.')
    try: text=raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise CSVError('Збережи файл у кодуванні UTF-8.') from None
    if not text.strip(): raise CSVError('Файл порожній: потрібен рядок назв колонок.')
    if '\x00' in text: raise CSVError('Файл містить недопустимий нульовий символ.')
    # Header names contain no delimiters. Single-column CSV is valid for unknown-column errors.
    first=text.splitlines()[0]
    delimiter=max([',',';','\t'],key=first.count)
    try:
        reader=csv.reader(io.StringIO(text,newline=''),delimiter=delimiter,strict=True)
        header=next(reader)
        if any(len(x)>64 for x in header): raise CSVError('Назва колонки перевищує 64 символи. Використай шаблон.')
        if len(header)>32: raise CSVError('Забагато колонок: використай підтримуваний шаблон.')
        if any(not x for x in header) or len(header)!=len(set(header)):
            raise CSVError('Назви колонок порожні або дублюються.')
        rows=[]; lines=[]
        for row in reader:
            if not row: continue
            if len(row)!=len(header): raise CSVError(f'Рядок {reader.line_num}: кількість полів не відповідає заголовку.')
            rows.append(dict(zip(header,row)));lines.append(reader.line_num)
            if len(rows)>MAX_ROWS: raise CSVError('Забагато записів: максимум 50 000 на набір.')
        return header,rows,lines
    except (csv.Error,StopIteration) as e:
        raise CSVError('Некоректний CSV: перевір лапки та роздільники.') from e

def convert(value,col,missing=False):
    if missing:
        default=col['default']
        if default=='false':return False
        if default=='0':return Decimal(0)
        if default=='now()':return None  # Actual DEFAULT is evaluated on import; not invented in preview.
        if col['required']:raise ValueError('Обов’язкова колонка відсутня.')
        return None
    if value in ('','\\N'):
        if col['required']:raise ValueError('Обов’язкове значення порожнє.')
        return None
    typ=col['type']
    if typ in ('smallint','integer','bigint'):
        if not re.fullmatch(r'[+-]?\d+',value):raise ValueError('Потрібне ціле число.')
        number=int(value);bits={'smallint':16,'integer':32,'bigint':64}[typ]
        if not -(2**(bits-1))<=number<2**(bits-1):raise ValueError('Число поза діапазоном типу.')
        return number
    if typ.startswith('numeric'):
        try: number=Decimal(value)
        except InvalidOperation:raise ValueError('Потрібне десяткове число з крапкою.') from None
        precision,scale=map(int,re.findall(r'\d+',typ))
        if not number.is_finite() or abs(number)>=10**(precision-scale):raise ValueError('Число поза діапазоном типу.')
        if number!=number.quantize(Decimal(1).scaleb(-scale)):raise ValueError(f'Дозволено максимум {scale} знаки після крапки.')
        return number
    if typ=='boolean':
        if value.lower() not in ('true','false','1','0'):raise ValueError('Потрібно true, false, 1 або 0.')
        return value.lower() in ('true','1')
    if typ=='date':
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('Потрібна дата YYYY-MM-DD.')
        try:return date.fromisoformat(value)
        except ValueError:raise ValueError('Некоректна дата.') from None
    if typ.startswith('timestamp'):
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?',value):raise ValueError('Потрібно YYYY-MM-DD HH:MM:SS без часового поясу.')
        try:return datetime.fromisoformat(value)
        except ValueError:raise ValueError('Некоректний час.') from None
    if typ.startswith('character'):
        length=int(re.search(r'\d+',typ)[0])
        if len(value)>length:raise ValueError(f'Максимум {length} символів.')
        if typ.startswith('character('):return value.rstrip(' ')
    return value

CHECKS={
 'countries':{'code':lambda v:bool(re.fullmatch('[A-Z]{2}',v))},
 'customers':{'age':lambda v:14<=v<=120},
 'event_types':{'funnel_step':lambda v:v>0},
 'events':{'qty':lambda v:v>0,'cart_size':lambda v:v>=0},
 'order_items':{'unit_price_usd':lambda v:v>=0,'unit_cost_usd':lambda v:v>=0,'quantity':lambda v:v>0},
 'orders':{'discount_pct':lambda v:0<=v<=100,'total_usd':lambda v:v>=0},
 'products':{'price_usd':lambda v:v>=0,'cost_usd':lambda v:v>=0},
 'reviews':{'rating':lambda v:1<=v<=5},
}

def validate_files(files):
    errors=[];error_count=0;data={};summary=[];row_count=0
    def issue(table,file,line,column,message):
        nonlocal error_count
        error_count+=1
        if len(errors)<MAX_ERRORS:errors.append(dict(table=table,file=file,row=line,column=column,message=message))
    if not files:
        issue('', '', None, None, 'Завантаж хоча б один CSV-файл.')
    for table,file in files.items():
        if table not in SCHEMA:continue
        filename=file['filename']
        try:headers,raw,lines=parse_csv(bytes(file['content']), retained=file.get('retained', False))
        except CSVError as e:
            issue(table,filename,None,None,str(e));continue
        row_count+=len(raw)
        cols=SCHEMA[table]['columns']
        for column in headers:
            if column not in cols:issue(table,filename,1,column,'Невідома колонка. Використай назву із шаблону.')
            elif cols[column]['generated']:issue(table,filename,1,column,'Обчислювана колонка: прибери її з CSV.')
        missing = {column for column, col in cols.items()
                   if col['required'] and not col['generated'] and col['default'] is None and column not in headers}
        for column in sorted(missing):
            issue(table,filename,1,column,f'Додай обов’язкову колонку «{column}» до заголовка CSV.')
        converted=[]
        for record,line in zip(raw,lines):
            row={}
            for column,col in cols.items():
                if col['generated'] or column in missing:continue
                try:
                    value=convert(record.get(column),col,column not in headers)
                    row[column]=value
                    if value is not None and column in CHECKS.get(table,{}) and not CHECKS[table][column](value):
                        issue(table,filename,line,column,'Значення поза допустимим діапазоном або має неправильний формат.')
                except (ValueError,InvalidOperation) as e:
                    issue(table,filename,line,column,str(e) if isinstance(e,ValueError) else 'Некоректне десяткове число.')
            converted.append((line,row))
        data[table]=converted
        summary.append({'table':table,'filename':filename,'row_count':len(raw),'columns':headers,'preview':raw[:5]})
    if files and not row_count and not error_count:
        issue('', '', None, None, 'У файлах є лише заголовки. Додай хоча б один рядок даних до будь-якої таблиці.')
    if row_count>MAX_ROWS:issue('', '',None,None,'Перевищено 50 000 записів на набір.')
    indexes={}
    for table,rows in data.items():
        for columns in SCHEMA[table]['unique']:
            seen=set()
            for line,row in rows:
                key=tuple(row.get(c) for c in columns)
                if any(x is None for x in key):continue
                if key in seen:issue(table,files[table]['filename'],line,', '.join(columns),'Дублікат: це значення вже використано в іншому рядку. Ідентифікатор має бути унікальним.')
                seen.add(key)
            indexes[table,tuple(columns)]=seen
    for table,rows in data.items():
        for foreign in SCHEMA[table]['foreign']:
            if foreign['table'] not in files:
                continue
            target=indexes.get((foreign['table'],tuple(foreign['targets'])),set())
            for line,row in rows:
                key=tuple(row.get(c) for c in foreign['columns'])
                if all(x is not None for x in key) and key not in target:
                    issue(table,files[table]['filename'],line,', '.join(foreign['columns']),f"Немає відповідного запису в {foreign['table']}.")
    orders={r.get('order_id'):r for _,r in data.get('orders',[])}
    for line,review in data.get('reviews',[]):
        order=orders.get(review.get('order_id'),{})
        if review.get('review_time') and order.get('order_time') and review['review_time']<order['order_time']:
            issue('reviews',files['reviews']['filename'],line,'review_time','Відгук не може передувати замовленню.')
    return {'valid':error_count==0,'errors':errors,'error_count':error_count,'errors_truncated':error_count>len(errors),'tables':summary,'row_count':row_count,'missing_tables':sorted(set(SCHEMA)-set(files))}
