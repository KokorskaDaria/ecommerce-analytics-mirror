from datetime import date, datetime, timedelta
from decimal import Decimal
import psycopg
from .config import settings
from .registry import MODULES, load_blocks, missing_inputs, module_availability
from .dataset_schema import qualify

LABELS = {
 'total_sessions':'Сесії','add_to_cart':'Додали в кошик','checkout':'Оформлення','purchases':'Покупки',
 'conversion_rate':'Конверсія, %','sessions_with_cart':'Сесії з кошиком','abandoned_carts':'Покинуті кошики',
 'completed_purchases':'Завершені покупки','abandonment_rate':'Покинуті кошики, %','revenue':'Виручка, USD',
 'total_orders':'Замовлення','avg_order_value':'Середній чек, USD','source':'Джерело','traffic_source':'Джерело',
 'device':'Пристрій','country':'Країна','stage':'Етап','lost':'Втрачено','entered':'Увійшли','continued':'Продовжили',
 'drop_off_rate':'Втрати, %','revenue_share_pct':'Частка виручки, %','gross_profit':'Валовий прибуток, USD',
 'total_cost':'Собівартість, USD','gross_margin_pct':'Валова маржа, %','customer_id':'ID клієнта',
 'recency':'Днів від останньої покупки','frequency':'Кількість покупок','monetary':'Сума покупок, USD',
 'customers_count':'Клієнти','segment':'Сегмент','customers_share_pct':'Частка клієнтів, %',
 'cohort_month':'Когорта','cohort_size':'Розмір когорти','retention_rate':'Утримання, %',
 'avg_retention_rate':'Середнє утримання, %','discount_pct':'Знижка, %','discount_group':'Група знижок',
 'price_segment':'Ціновий сегмент','product_id':'ID товару','units_sold':'Продано одиниць','abc_category':'ABC-категорія',
 'cumulative_share_pct':'Накопичувальна частка, %','revenue_usd':'Виручка, USD',
 'abandonment_stage':'Етап покидання','abandoned_sessions':'Покинуті сесії',
 'sessions_count':'Кількість сесій','total_discount_amount':'Сума знижок, USD',
 'revenue_before_discounts':'Виручка до знижок, USD',
 'gross_sales_before_discount_usd':'Продажі до знижок, USD',
 'month_number':'Місяць від першої покупки',
}

def normalize(value):
    if isinstance(value, Decimal): return float(value)
    if isinstance(value, (date,datetime)): return value.isoformat()
    if isinstance(value, timedelta): return str(value)
    if isinstance(value, dict): return {key:normalize(val) for key,val in value.items()}
    if isinstance(value, (list,tuple)): return [normalize(v) for v in value]
    return value

def combine_status(blocks):
    ready=sum(b['status']=='available' for b in blocks)
    return 'available' if ready==len(blocks) and ready else 'partial' if ready else 'unavailable'

def run_block(conn, spec, schema='ecommerce', supplied=None):
    base={key:spec.get(key) for key in ('id','title','source','chart')}
    limit=settings().row_limit
    empty_result = {**base, 'status': 'unavailable', 'columns': [], 'rows': [],
                    'truncated': False, 'row_limit': limit}
    missing = missing_inputs(spec.get('requires', ()), supplied)
    if missing:
        return {**empty_result, 'missing': missing}
    try:
        # Nested transaction = savepoint. A missing column must not abort other blocks.
        with conn.transaction():
            cur=conn.execute(qualify(spec['sql'],schema))
            raw=cur.fetchmany(limit+1)
            description=cur.description or []
        columns=[{'key':c.name,'label':LABELS.get(c.name,c.name),
                  'type':'number' if c.type_code in {20,21,23,700,701,1700} else 'date' if c.type_code in {1082,1114,1184} else 'string'} for c in description]
        return {**base,'status':'available','missing':[],'columns':columns,'rows':normalize(raw[:limit]),'truncated':len(raw)>limit,'row_limit':limit}
    except (psycopg.errors.UndefinedTable,psycopg.errors.UndefinedColumn) as error:
        # Error primary mentions only the missing relation/column; never expose connection details.
        reason=error.diag.message_primary or 'Для запиту немає потрібної таблиці або колонки.'
        return {**empty_result, 'missing':[{'table':error.diag.table_name or '', 'columns':[error.diag.column_name] if error.diag.column_name else [],'reason':reason}]}

def module_result(conn,module_id,dataset_id='demo',schema='ecommerce',supplied=None):
    blocks=[run_block(conn,spec,schema,supplied) for spec in load_blocks(module_id)]
    available=[b for b in blocks if b['status']=='available']
    insight=f"Виконано {len(available)} із {len(blocks)} SQL-блоків."
    # Facts from the actual segmentation result, without inferring from truncated rankings.
    segment_block=next((b for b in available if b['id'] in {'4.3','8.3'} and not b['truncated']),None)
    if segment_block:
        insight+=f" У результаті {len(segment_block['rows'])} груп."
    return {'dataset_id':dataset_id,'module_id':module_id,'status':combine_status(blocks),'is_mock':False,'metrics':[],'blocks':blocks,'insight':insight}

KPI_SPECS=[
 ('revenue','Загальна виручка','USD','orders','SELECT COALESCE(SUM(total_usd),0) AS value FROM ecommerce.orders'),
 ('orders','Кількість замовлень','count','orders','SELECT COUNT(*) AS value FROM ecommerce.orders'),
 ('customers','Кількість клієнтів','count','customers','SELECT COUNT(*) AS value FROM ecommerce.customers'),
 ('aov','Середній чек','USD','orders','SELECT ROUND(AVG(total_usd),2) AS value FROM ecommerce.orders'),
]

def dashboard_result(conn,dataset_id='demo',schema='ecommerce',supplied=None):
    metrics=[]
    for key,label,unit,table,query in KPI_SPECS:
        block=run_block(conn,{'id':key,'title':label,'sql':query,'source':'dashboard','requires':(table,)},schema,supplied)
        value=block['rows'][0]['value'] if block['rows'] else None
        metrics.append({'id':key,'label':label,'unit':unit,'value':value,'status':block['status'],'missing':block['missing']})
    trend=run_block(conn,{'id':'revenue-trend','title':'Динаміка виручки','source':'dashboard','requires':('orders',),
      'chart':{'kind':'line','x':'month','y':'revenue'},
      'sql':"SELECT date_trunc('month',order_time)::date AS month, ROUND(SUM(total_usd),2) AS revenue FROM ecommerce.orders GROUP BY 1 ORDER BY 1"},schema,supplied)
    traffic=run_block(conn,next(b for b in load_blocks('traffic-sources') if b['id']=='3.2'),schema,supplied)
    return {'dataset_id':dataset_id,'is_mock':False,'metrics':metrics,'revenue_trend':trend,'traffic_sources':traffic,
      'modules':[module_availability(key, supplied) for key in MODULES] if supplied is not None
                else [{'id':key,'status':'not_checked','missing':[]} for key in MODULES],
      'notes':['Клієнти — усі записи customers, включно з тими, хто не купував.',
               'Виручка та середній чек — фактичні orders.total_usd у USD.',
               'Джерела — SQL 3.2: замовлення без прив’язаної сесії сюди не входять. Частки нормовані на виручку пов’язаних сесій.']}

