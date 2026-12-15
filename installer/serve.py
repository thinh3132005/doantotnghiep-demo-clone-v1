"""Entry points for the isolated demo containers."""
import os

if os.environ["SERVICE"] == "warehouse":
    # Only create sample accounts in a fresh, local SQLite volume.
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    os.environ["DJANGO_DEBUG"] = "1"
    import django
    django.setup()
    from django.conf import settings
    from django.core.management import call_command
    from django.contrib.auth import get_user_model

    db = settings.DATABASES["default"]
    if db["ENGINE"] != "django.db.backends.sqlite3" or str(db["NAME"]) != "/data/warehouse.sqlite3":
        raise RuntimeError("Unexpected database target")
    db["HOST"] = "localhost"
    with open(os.devnull, "w") as sink:
        call_command("seed_warehouse_demo", stdout=sink)
    user = get_user_model().objects.get(username='demo-kho')
    user.set_password(os.environ['WAREHOUSE_SYNC_PASSWORD'])
    user.save(update_fields=['password'])
else:
    from app.main import app
    from fastapi.staticfiles import StaticFiles
    from starlette.exceptions import HTTPException

    class Frontend(StaticFiles):
        async def get_response(self, path, scope):
            try:
                return await super().get_response(path, scope)
            except HTTPException as exc:
                if exc.status_code != 404 or path.startswith("api/") or "." in path.split("/")[-1]:
                    raise
                return await super().get_response("index.html", scope)

    app.mount("/", Frontend(directory="static", html=True))
