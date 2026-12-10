# IP of Webby-Soft SRL.
from django.db import migrations


def set_contract_margin(apps, db):
    key = "funding.payout_margin_business_days"
    settings = apps.get_model("platform_core", "PlatformSetting").objects.using(db)
    row = settings.filter(key=key).first()
    if row is None or row.value == 5:
        return
    previous = row.value
    row.value = 5
    row.current_version += 1
    row.save(using=db, update_fields=["value", "current_version", "updated_at"])
    reason = "Contract decision 04.17: five settlement days after the funding deadline."
    actor = "migration:platform_core.0014"
    apps.get_model("platform_core", "PlatformSettingVersion").objects.using(db).create(
        key=key,
        version=row.current_version,
        value=5,
        value_type=row.value_type,
        changed_by_type="system",
        changed_by_id=actor,
        reason=reason,
    )
    apps.get_model("platform_core", "AuditEvent").objects.using(db).create(
        actor_type="system",
        actor_id=actor,
        action="platform_setting.updated",
        target_type="PlatformSetting",
        target_id=key,
        metadata={
            "version": row.current_version,
            "previous_value": previous,
            "value": 5,
            "reason": reason,
        },
    )


def forwards(apps, schema_editor):
    set_contract_margin(apps, schema_editor.connection.alias)


class Migration(migrations.Migration):
    dependencies = [("platform_core", "0013_calendar_revision")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
