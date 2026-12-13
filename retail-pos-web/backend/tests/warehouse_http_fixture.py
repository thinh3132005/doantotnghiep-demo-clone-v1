"""Temporary Django warehouse for real HTTP tests. Never opens the production DB."""
import os
import sys
from pathlib import Path
from wsgiref.simple_server import make_server

root = Path(__file__).resolve().parents[3] / "warehouse-web" / "backend"
sys.path.insert(0, str(root))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
from django.conf import settings

settings.DATABASES = {"default":{"ENGINE":"django.db.backends.sqlite3","NAME":sys.argv[1]}}
settings.ALLOWED_HOSTS = ["127.0.0.1"]
settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
import django
django.setup()
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from inventory.test_counter_integration import fixture
from inventory.models import StockPosition, StockLot, InventoryCommandResult
from inventory.delivery_return_receiving import REQUIRED_CHECKS
from sales.models import Product
from decimal import Decimal
import json

from django.apps import apps
settings.MIGRATION_MODULES = {app.label:None for app in apps.get_app_configs()}
call_command("migrate",run_syncdb=True, interactive=False, verbosity=0)
actor, point, lots = fixture()
actor.set_password(os.environ["TEST_WAREHOUSE_PASSWORD"])
actor.save()
extra = Product.objects.create(sku="SECOND", name="Extra", base_unit=lots[0].product.base_unit,quantity_step=Decimal(1))
lot = StockLot.objects.create(product=extra,receipt_line_ref="extra")
StockPosition.objects.create(lot=lot,location=point,physical=Decimal(1))
with make_server("127.0.0.1", 0, get_wsgi_application()) as server:
    print(json.dumps(dict(port=server.server_port, actor=actor.username, early=lots[1].pk,
                          late=lots[0].pk, checks=dict.fromkeys(REQUIRED_CHECKS,"PASS"))),flush=True)
    server.serve_forever()
