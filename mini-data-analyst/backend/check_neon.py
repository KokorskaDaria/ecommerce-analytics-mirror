"""Run locally after filling backend/.env. Prints counts only, never DSNs or customer rows."""
import sys
from app.db import connection,DatabaseNotConfigured
from app.analytics import dashboard_result,module_result
from app.registry import MODULES
import psycopg

def main():
    try:
        with connection() as conn:
            dashboard=dashboard_result(conn)
            for metric in dashboard['metrics']:
                print(f"{metric['label']}: {metric['value']} [{metric['status']}]")
            for key in MODULES:
                result=module_result(conn,key)
                print(f"{key}: {result['status']} | {result['insight']}")
            print('Готово. Порівняй KPI з DBeaver; детальні таблиці доступні через /docs.')
        return 0
    except DatabaseNotConfigured:
        print('Заповни DATABASE_URL у backend/.env.');return 1
    except psycopg.Error as error:
        print(f'Перевірка БД не пройшла. SQLSTATE: {error.sqlstate or "connection-error"}. Перевір .env та схему ecommerce.');return 1

if __name__=='__main__':
    sys.exit(main())
