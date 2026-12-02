"""IP of Webby-Soft SRL. Configure only the private staging regression logins."""

import json
import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from backend.apps.platform_core.services.qa_regression import RegressionAccounts
from backend.apps.platform_core.services.qa_seed_access import configure


class Command(BaseCommand):
    help = (
        "Configure staging seed sign-in access from private JSON on stdin. Does not reset any data."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--actor-email", required=True)
        parser.add_argument("--confirm", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        if options["confirm"] != "CONFIGURE STAGING QA SEED ACCESS":
            raise CommandError("The offline staging access confirmation does not match.")
        try:
            data = json.loads(sys.stdin.buffer.read(8193))
            if (
                not isinstance(data, dict)
                or set(data) != {"admin", "user1", "user2", "user3", "investor_password"}
                or not all(isinstance(v, str) and v for v in data.values())
            ):
                raise ValueError
            password = data.pop("investor_password")
            configure(
                accounts=RegressionAccounts(**data),
                password=password,
                actor_email=options["actor_email"],
            )
        except (ValueError, KeyError, OSError):
            # Never include input, passwords, database rows or hash values in CLI errors.
            raise CommandError(
                "Cannot configure seed access. Check staging, the operator and the seed mapping."
            ) from None
        self.stdout.write(
            "Configured three investor logins and the regular admin's staff roles on staging. "
            "No dataset reset."
        )
