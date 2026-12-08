import re
from django.db.backends.signals import connection_created


def _patch_sqlite_posix_regexp(sender, connection, **kwargs):
    if connection.vendor == "sqlite":
        def _regexp(expr, item):
            if item is None:
                return False
            py_expr = expr.replace("[:space:]", r"\s")
            return re.search(py_expr, str(item)) is not None

        connection.connection.create_function("REGEXP", 2, _regexp)


connection_created.connect(_patch_sqlite_posix_regexp)
