"""Explicit SQL-block registry. Files stay unchanged; no SQL accepted from the client."""
from functools import lru_cache
from pathlib import Path
import re
import sqlparse

ANALYTICS_DIR = Path(__file__).resolve().parents[2] / 'analytics'
MODULES = {
    'conversion-funnel': ('01_Conversion_funell.sql', 'Воронка конверсії', ['1.1','1.2','1.3','1.4','1.5']),
    'abandoned-carts': ('02_abandoned_carts.sql', 'Покинуті кошики', ['2.1','2.2','2.3','2.4','2.5']),
    'traffic-sources': ('03_traffic_sources.sql', 'Джерела трафіку', ['3.1','3.2','3.3','3.4','3.5']),
    'rfm-analysis': ('04_rfm_analysis.sql', 'RFM-аналіз', ['4.1','4.2','4.3','4.4','4.5']),
    'cohort-analysis': ('05_cohort_analysis.sql', 'Когортний аналіз', ['5.1','5.2','5.3','5.4']),
    'discount-analysis': ('06_discount_analysis.sql', 'Аналіз знижок', ['6.3','6.4','6.5','6.6']),
    'price-margin': ('07_price_margin_analysis.sql', 'Ціни та маржа', ['7.1','7.2','7.3','7.4']),
    'abc-analysis': ('08_abc_analysis.sql', 'ABC-аналіз', ['8.1','8.2','8.3','8.4']),
}
# Dependencies of the values each SELECT uses. The funnel view also joins
# lookup tables whose columns some queries do not select or filter on.
FUNNEL = ('sessions', 'events', 'event_types.funnel_step', 'orders.session_id')
DEVICE = ('devices', 'sessions.device_id')
SOURCE = ('traffic_sources', 'sessions.source_id')
COUNTRY = ('countries', 'sessions.country_id')
TRAFFIC_REVENUE = (*SOURCE, 'sessions', 'orders.session_id')
DISCOUNTED_ITEMS = ('orders.discount_pct', 'order_items')

REQUIREMENTS = {
    '1.1': FUNNEL,
    '1.2': (*FUNNEL, *DEVICE),
    '1.3': (*FUNNEL, *SOURCE),
    '1.4': (*FUNNEL, *COUNTRY),
    '1.5': FUNNEL,
    '2.1': FUNNEL,
    '2.2': (*FUNNEL, *DEVICE),
    '2.3': (*FUNNEL, *SOURCE),
    '2.4': (*FUNNEL, *COUNTRY),
    '2.5': FUNNEL,
    '3.1': TRAFFIC_REVENUE,
    '3.2': TRAFFIC_REVENUE,
    '3.3': (*TRAFFIC_REVENUE, 'order_items'),
    '3.4': (*TRAFFIC_REVENUE, *DEVICE),
    '3.5': SOURCE,
    '4.1': ('orders',),
    '4.2': ('orders',),
    '4.3': ('orders',),
    '4.4': ('orders',),
    '4.5': ('orders',),
    '5.1': ('orders',),
    '5.2': ('orders',),
    '5.3': ('orders',),
    '5.4': ('orders',),
    '6.3': ('orders.discount_pct',),
    '6.4': DISCOUNTED_ITEMS,
    '6.5': DISCOUNTED_ITEMS,
    '6.6': ('orders.discount_pct',),
    '7.1': ('order_items',),
    '7.2': DISCOUNTED_ITEMS,
    '7.3': DISCOUNTED_ITEMS,
    '7.4': ('order_items',),
    '8.1': DISCOUNTED_ITEMS,
    '8.2': DISCOUNTED_ITEMS,
    '8.3': DISCOUNTED_ITEMS,
    '8.4': DISCOUNTED_ITEMS,
}


def csv_columns(report):
    return {table['table']: set(table['columns']) for table in (report or {}).get('tables', [])}


def missing_inputs(required, supplied):
    if supplied is None:  # The demo reads directly from the original schema.
        return []

    missing = {}
    for requirement in sorted(set(required)):
        table, _, column = requirement.partition('.')
        if table not in supplied:
            missing[table] = []
        elif column and column not in supplied[table]:
            missing.setdefault(table, []).append(column)

    result = []
    for table, columns in missing.items():
        reason = (f'У {table}.csv бракує колонок: {", ".join(columns)}.'
                  if columns else f'Бракує файлу {table}.csv.')
        result.append({'table': table, 'columns': columns, 'reason': reason})
    return result


def module_availability(module_id, supplied):
    missing = [missing_inputs(REQUIREMENTS[block], supplied) for block in MODULES[module_id][2]]
    available = sum(not problems for problems in missing)
    status = ('available' if available == len(missing) else 'partial' if available else 'unavailable')
    reasons = {item['reason']: item for problems in missing for item in problems}
    return {'id': module_id, 'status': status, 'missing': list(reasons.values())}


# Only chart axes, never formulas or thresholds.
CHARTS = {
 '1.1': {'kind':'funnel','fields':['total_sessions','add_to_cart','checkout','purchases']},
 '1.2': {'kind':'bar','x':'device','y':'conversion_rate'},
 '1.3': {'kind':'bar','x':'source','y':'conversion_rate'},
 '1.4': {'kind':'bar','x':'country','y':'conversion_rate'},
 '1.5': {'kind':'bar','x':'stage','y':'drop_off_rate'},
 '2.1': {'kind':'funnel','fields':['sessions_with_cart','abandoned_carts','completed_purchases']},
 '2.2': {'kind':'bar','x':'device','y':'abandonment_rate'},
 '2.3': {'kind':'bar','x':'source','y':'abandonment_rate'},
 '2.4': {'kind':'bar','x':'country','y':'abandonment_rate'},
 '2.5': {'kind':'bar','x':'abandonment_stage','y':'abandoned_sessions'},
 '3.1': {'kind':'bar','x':'source','y':'revenue'},
 '3.2': {'kind':'pie','x':'source','y':'revenue'},
 '3.3': {'kind':'bar','x':'source','y':'gross_profit'},
 '3.5': {'kind':'bar','x':'traffic_source','y':'sessions_count'},
 '4.3': {'kind':'bar','x':'segment','y':'customers_count'},
 '4.4': {'kind':'bar','x':'frequency','y':'customers_count'},
 '5.1': {'kind':'bar','x':'cohort_month','y':'customers_count'},
 '5.3': {'kind':'heatmap','x':'cohort_month'},
 '5.4': {'kind':'line','x':'month_number','y':'avg_retention_rate'},
 '6.3': {'kind':'bar','x':'discount_pct','y':'revenue'},
 '6.4': {'kind':'bar','x':'discount_pct','y':'gross_profit'},
 '6.5': {'kind':'bar','x':'discount_pct','y':'total_discount_amount'},
 '6.6': {'kind':'bar','x':'discount_group','y':'revenue_usd'},
 '7.1': {'kind':'bar','x':'price_segment','y':'revenue_before_discounts'},
 '7.2': {'kind':'bar','x':'price_segment','y':'gross_margin_pct'},
 '7.3': {'kind':'bar','x':'price_segment','y':'gross_profit'},
 '7.4': {'kind':'bar','x':'price_segment','y':'gross_sales_before_discount_usd'},
 '8.2': {'kind':'pareto','x':'product_id','y':'revenue','line':'cumulative_share_pct'},
 '8.3': {'kind':'bar','x':'abc_category','y':'revenue'},
}

@lru_cache(maxsize=8)
def load_blocks(module_id: str) -> list[dict]:
    filename, _, wanted = MODULES[module_id]
    text = (ANALYTICS_DIR / filename).read_text(encoding='utf-8')
    matches = list(re.finditer(r'^--\s*(\d+\.\d+)\.\s*(.+)$', text, re.MULTILINE))
    result = []
    for i, match in enumerate(matches):
        block_id = match.group(1)
        if block_id not in wanted:
            continue
        section = text[match.start():matches[i+1].start() if i+1<len(matches) else len(text)]
        # A section may also contain manual diagnostics, e.g. current_database().
        statements = sqlparse.split(section)
        statement = statements[0]
        parsed = sqlparse.parse(statement)
        if len(parsed)!=1 or parsed[0].get_type()!='SELECT':
            raise ValueError(f'Expected a single SELECT in {filename}:{block_id}')
        title_lines = []
        for line in section.splitlines():
            if line.startswith('--'):
                title_lines.append(re.sub(r'^--\s*(?:\d+\.\d+\.\s*)?', '', line).strip())
            elif line.strip():
                break
        result.append({'id':block_id, 'title':' '.join(title_lines), 'sql':statement,
                       'source':f'analytics/{filename}#{block_id}', 'chart':CHARTS.get(block_id),
                       'requires':REQUIREMENTS[block_id]})
    if {b['id'] for b in result} != set(wanted):
        raise ValueError(f'Missing registered SQL blocks in {filename}')
    return result
