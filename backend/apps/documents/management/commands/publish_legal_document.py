"""IP of Webby-Soft SRL. Publish a legal document from its folder in docs/legal (2026-12-07).

The folder holds the lawyers' source (.docx), the official PDF made from it, the page text
(body.md) and manifest.json (category, name, title, checkbox labels). The command uploads the
PDF and publishes a new version with the page text, as a superadmin would in the admin console
(Settings > Document templates). When the current published version already has the same
content (text, title, labels and PDF), it changes nothing.

Use: python backend/manage.py publish_legal_document docs/legal/platform-terms-of-use \
         --superadmin-email <superadmin email>
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from backend.apps.documents.services import (
    CreateDocumentTemplateVersionCommand,
    DocumentValidationError,
    create_document_template_version,
    get_current_document_template,
    template_pdf_bytes,
    upload_document_template_pdf,
)
from backend.apps.platform_core.domain.access import is_superadmin_actor


class Command(BaseCommand):
    help = "Publish a legal document (page text and official PDF) from its docs/legal folder."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("folder")
        parser.add_argument("--superadmin-email", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        folder = Path(str(options["folder"]))
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
            body = (folder / str(manifest["body_file"])).read_text(encoding="utf-8")
            pdf_path = folder / str(manifest["pdf_file"])
            pdf = pdf_path.read_bytes()
        except (OSError, KeyError, ValueError) as exc:
            raise CommandError(f"{folder} is not a legal document folder: {exc}") from exc
        superadmin = (
            get_user_model()
            .objects.filter(email=str(options["superadmin_email"]).strip().lower())
            .first()
        )
        if superadmin is None or not is_superadmin_actor(superadmin):
            raise CommandError(
                "An active superadmin account is required to publish legal documents."
            )

        category = str(manifest["category"])
        title = str(manifest["title"])
        labels = [str(label) for label in manifest.get("checkbox_labels", [])]
        pdf_sha256 = hashlib.sha256(pdf).hexdigest()
        try:
            current = get_current_document_template(category=category)
        except DocumentValidationError:
            current = None
        if (
            current is not None
            and current.title == title.strip()
            and current.body == body.strip()
            and list(current.checkbox_labels) == labels
            and current.document_file is not None
            and current.document_file.checksum_sha256 == pdf_sha256
        ):
            try:
                template_pdf_bytes(current)
            except DocumentValidationError as exc:
                raise CommandError(str(exc)) from exc
            self.stdout.write(f"Already current: {category} version {current.version_number}.")
            return

        try:
            with transaction.atomic():
                stored = upload_document_template_pdf(
                    actor=superadmin, filename=pdf_path.name, content=pdf
                )
                version = create_document_template_version(
                    CreateDocumentTemplateVersionCommand(
                        actor=superadmin,
                        category=category,
                        name=str(manifest["name"]),
                        description=str(manifest.get("description", "")),
                        title=title,
                        body=body,
                        checkbox_labels=labels,
                        publish_now=True,
                        legal_review_reference=str(manifest.get("legal_review_reference", "")),
                        metadata={
                            "source": "docs_legal_folder",
                            "source_version_label": str(manifest.get("version_label", "")),
                            "source_document_date": str(manifest.get("document_date", "")),
                            "pdf_sha256": pdf_sha256,
                        },
                        note=f"Published from {folder.name}.",
                        document_pdf_file_id=str(stored.pk),
                    )
                )
        except DocumentValidationError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Published {category} version {version.version_number} "
                f"(template_version_id={version.id}, pdf_sha256={pdf_sha256})."
            )
        )
