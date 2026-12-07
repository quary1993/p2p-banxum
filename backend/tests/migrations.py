"""IP of Webby-Soft SRL. Cleanup for tests that change the database schema."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def restore_current_schema() -> None:
    # Rolling back one app can also unapply migrations in other apps.
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
