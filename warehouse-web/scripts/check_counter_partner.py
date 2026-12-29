"""Run the Warehouse partner tests in a disposable PostgreSQL 17 container only."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SUITES = (
    'partner_contract counter_discovery transfers counter_integration late_receipt counter_demand '
    'demand_forecasts forecast_explanation purchase_replenishment replenishment_math '
    'replenishment_preview analytics_read_contracts purchase_orders purchase_workflow'
).split()


def main():
    if (ROOT / '.env').exists():
        raise SystemExit('Use a clean Warehouse test copy without .env')
    env = dict(os.environ, DATABASE_URL='', DJANGO_DB_ENGINE='postgresql', POSTGRES_HOST='127.0.0.1',
               POSTGRES_DB='warehouse_partner', POSTGRES_USER='warehouse_partner',
               POSTGRES_PASSWORD=secrets.token_urlsafe(32), DJANGO_SECRET_KEY=secrets.token_urlsafe(40),
               WAREHOUSE_COUNTER_DISCOVERY='0', PYTHONDONTWRITEBYTECODE='1',
               DJANGO_SETTINGS_MODULE='config.settings', PYTHONUTF8='1')
    env.pop('PYTHONPATH', None)
    docker = ['docker', '--context', 'desktop-linux']
    endpoint = subprocess.check_output(docker + ['context', 'inspect', 'desktop-linux', '--format',
                                                '{{.Endpoints.docker.Host}}'], text=True).strip()
    if endpoint != 'npipe:////./pipe/dockerDesktopLinuxEngine':
        raise SystemExit('Windows Docker Desktop local engine required')
    name = 'warehouse-partner-' + secrets.token_hex(6)
    cid = subprocess.check_output(docker + [
        'run', '--rm', '--pull', 'never', '-d', '--name', name, '--tmpfs', '/var/lib/postgresql/data:rw',
        '-p', '127.0.0.1::5432', '-e', 'POSTGRES_PASSWORD', '-e', 'POSTGRES_USER', '-e', 'POSTGRES_DB',
        'postgres:17'], text=True, env=env).strip()
    try:
        info = json.loads(subprocess.check_output(docker + ['inspect', cid]))[0]
        binding, = info['NetworkSettings']['Ports']['5432/tcp']
        if (info['Name'] != '/' + name or info['Mounts'] or binding['HostIp'] != '127.0.0.1'
                or binding['HostPort'] == '55432' or '/var/lib/postgresql/data' not in info['HostConfig']['Tmpfs']):
            raise SystemExit('Unexpected test container')
        env['POSTGRES_PORT'] = binding['HostPort']
        for _ in range(40):
            if not subprocess.call(docker + ['exec', cid, 'pg_isready', '-q', '-h', '127.0.0.1',
                                             '-U', 'warehouse_partner', '-d', 'warehouse_partner']):
                break
            time.sleep(1)
        else:
            raise SystemExit('PostgreSQL not ready')

        with tempfile.TemporaryDirectory() as folder:
            env['QC_PRIVATE_ROOT'] = folder
            def python(*args):
                subprocess.run([sys.executable, *args], env=env, cwd=ROOT / 'backend', check=True)

            python('-c', """
import os, django
from django.conf import settings
d = settings.DATABASES['default']
if (set(settings.DATABASES) != {'default'} or d['HOST'] != '127.0.0.1'
        or d['PORT'] != os.environ['POSTGRES_PORT'] or d['NAME'] != 'warehouse_partner'
        or d['USER'] != 'warehouse_partner' or d.get('TEST', {}).get('NAME')):
    raise SystemExit('Wrong DB configuration')
django.setup()
from django.db import connection
with connection.cursor() as cur:
    cur.execute("select current_database(), current_user, current_setting('server_version_num')::int / 10000")
    if cur.fetchone() != ('warehouse_partner','warehouse_partner',17):
        raise SystemExit('Wrong test DB')
print(d['HOST'], d['PORT'], d['NAME'], d['USER'], 'PG17')
""")
            python('manage.py', 'makemigrations', '--check', '--dry-run')
            python('manage.py', 'test', *['inventory.test_' + s for s in SUITES], '-v', '2', '--noinput')
    finally:
        subprocess.run(docker + ['stop', cid], check=True, stdout=subprocess.DEVNULL)
        print('Stopped temporary container', name)


if __name__ == '__main__':
    main()
