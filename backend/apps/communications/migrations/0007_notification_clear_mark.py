# QA 2026-12-07: "Clear" in the notification bell (append-only clear marks).

import uuid

from django.db import migrations, models

CLEAR_MARK_TABLE = "communications_notificationclearmark"


def install_clear_mark_append_only_guard(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    table = CLEAR_MARK_TABLE
    with schema_editor.connection.cursor() as cursor:
        if vendor == "postgresql":
            cursor.execute(
                f"""
                DROP TRIGGER IF EXISTS {table}_append_only_guard ON {table};
                CREATE TRIGGER {table}_append_only_guard
                BEFORE UPDATE OR DELETE ON {table}
                FOR EACH ROW
                EXECUTE FUNCTION platform_core_prevent_append_only_mutation();
                """
            )
        elif vendor == "sqlite":
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_append_only_update_guard;")
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_append_only_delete_guard;")
            cursor.execute(
                f"""
                CREATE TRIGGER {table}_append_only_update_guard
                BEFORE UPDATE ON {table}
                BEGIN
                    SELECT RAISE(ABORT, 'append-only table cannot be updated');
                END;
                """
            )
            cursor.execute(
                f"""
                CREATE TRIGGER {table}_append_only_delete_guard
                BEFORE DELETE ON {table}
                BEGIN
                    SELECT RAISE(ABORT, 'append-only table cannot be deleted');
                END;
                """
            )


def uninstall_clear_mark_append_only_guard(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    table = CLEAR_MARK_TABLE
    with schema_editor.connection.cursor() as cursor:
        if vendor == "postgresql":
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_append_only_guard ON {table};")
        elif vendor == "sqlite":
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_append_only_update_guard;")
            cursor.execute(f"DROP TRIGGER IF EXISTS {table}_append_only_delete_guard;")


class Migration(migrations.Migration):
    dependencies = [
        ("communications", "0006_support_request_key_per_investor"),
    ]

    operations = [
        migrations.CreateModel(
            name="NotificationClearMark",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("investor_user_id", models.UUIDField()),
                ("cleared_through_outbox_id", models.BigIntegerField()),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("investor", "Cleared by the investor"),
                            ("qa_reset", "Cleared by a QA reset"),
                        ],
                        default="investor",
                        max_length=16,
                    ),
                ),
                ("cleared_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ["-cleared_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["investor_user_id", "cleared_through_outbox_id"],
                        name="communicati_investo_c42f1e_idx",
                    )
                ],
            },
        ),
        migrations.RunPython(
            install_clear_mark_append_only_guard,
            uninstall_clear_mark_append_only_guard,
        ),
    ]
