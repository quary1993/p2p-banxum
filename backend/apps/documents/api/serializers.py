from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from backend.apps.documents.models import (
    DocumentAcceptanceEvidence,
    DocumentArtifactOutputFormat,
    DocumentCategory,
    DocumentTemplate,
    DocumentTemplateVersion,
)
from backend.apps.documents.services import acceptance_disclosure_snapshot
from backend.apps.documents.transaction_consent import STATEMENTS


class DocumentTemplateSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    category = serializers.CharField()
    template_key = serializers.CharField()
    language = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField()
    current_published_version_id = serializers.UUIDField(allow_null=True)
    created_by_superadmin_id = serializers.UUIDField()
    updated_by_superadmin_id = serializers.UUIDField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class DocumentTemplatePdfSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    original_filename = serializers.CharField()
    size_bytes = serializers.IntegerField()
    checksum_sha256 = serializers.CharField()
    scan_status = serializers.CharField()


class DocumentTemplateVersionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    template = DocumentTemplateSerializer()
    version_number = serializers.IntegerField()
    status = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField()
    checkbox_labels = serializers.JSONField()
    variable_schema = serializers.JSONField()
    content_hash = serializers.CharField()
    created_by_superadmin_id = serializers.UUIDField()
    source_version_id = serializers.UUIDField(allow_null=True)
    published_at = serializers.DateTimeField(allow_null=True)
    legal_review_reference = serializers.CharField()
    metadata = serializers.JSONField()
    # 2026-12-07: the official PDF of the version (null when the platform makes the PDF).
    document_pdf = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    @extend_schema_field(DocumentTemplatePdfSerializer(allow_null=True))
    def get_document_pdf(self, obj: DocumentTemplateVersion) -> dict[str, Any] | None:
        stored = obj.document_file
        if stored is None:
            return None
        return dict(DocumentTemplatePdfSerializer(stored).data)


class PublicDocumentTemplateVersionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    category = serializers.CharField(source="template.category")
    template_key = serializers.CharField(source="template.template_key")
    language = serializers.CharField(source="template.language")
    version_number = serializers.IntegerField()
    title = serializers.CharField()
    body = serializers.CharField()
    checkbox_labels = serializers.JSONField()
    content_hash = serializers.CharField()
    published_at = serializers.DateTimeField(allow_null=True)
    has_official_pdf = serializers.SerializerMethodField()

    def get_has_official_pdf(self, obj: DocumentTemplateVersion) -> bool:
        return obj.document_file_id is not None


class DocumentAcceptanceEvidenceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    category = serializers.CharField()
    template_id = serializers.UUIDField(source="template.id")
    template_version_id = serializers.UUIDField(source="template_version.id")
    template_version_number = serializers.IntegerField()
    template_hash = serializers.CharField()
    context_type = serializers.CharField()
    context_id = serializers.CharField()
    accepted_checkbox_labels = serializers.JSONField()
    data_snapshot = serializers.SerializerMethodField()

    def get_data_snapshot(self, obj: DocumentAcceptanceEvidence) -> dict[str, Any]:
        return acceptance_disclosure_snapshot(obj)

    accepted_at = serializers.DateTimeField()
    ip_address = serializers.IPAddressField(allow_null=True)
    user_agent = serializers.CharField()
    idempotency_key = serializers.CharField(allow_null=True)
    metadata = serializers.JSONField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class DocumentCurrentTemplateQuerySerializer(serializers.Serializer[Any]):
    category = serializers.ChoiceField(choices=DocumentCategory.choices)
    template_key = serializers.CharField(required=False, default="default", max_length=128)
    language = serializers.CharField(required=False, default="en", max_length=8)


class DocumentTemplatePreviewArtifactResponseSerializer(serializers.Serializer[Any]):
    template_version_id = serializers.UUIDField()
    category = serializers.CharField()
    title = serializers.CharField()
    version_number = serializers.IntegerField()
    content_hash = serializers.CharField()
    content_type = serializers.CharField()
    content_encoding = serializers.CharField()
    filename = serializers.CharField()
    content = serializers.CharField()


class AdminDocumentTemplateVersionListQuerySerializer(DocumentCurrentTemplateQuerySerializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=255)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=250, default=100)


class DocumentTemplateVersionCreateRequestSerializer(serializers.Serializer[Any]):
    category = serializers.ChoiceField(choices=DocumentCategory.choices)
    template_key = serializers.CharField(required=False, default="default", max_length=128)
    language = serializers.CharField(required=False, default="en", max_length=8)
    name = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True)
    title = serializers.CharField(max_length=255)
    body = serializers.CharField()
    # Empty only for a document published for reading (the Fee Schedule).
    checkbox_labels = serializers.ListField(child=serializers.CharField(), allow_empty=True)
    variable_schema = serializers.JSONField(required=False)
    publish_now = serializers.BooleanField(required=False, default=False)
    legal_review_reference = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.JSONField(required=False)
    note = serializers.CharField(required=False, allow_blank=True)
    document_pdf_file_id = serializers.IntegerField(required=False, allow_null=True)


class DocumentTemplatePdfUploadRequestSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()


class DocumentTemplateVersionPublishRequestSerializer(serializers.Serializer[Any]):
    legal_review_reference = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.JSONField(required=False)
    note = serializers.CharField(required=False, allow_blank=True)


class DocumentAcceptanceCreateRequestSerializer(serializers.Serializer[Any]):
    category = serializers.ChoiceField(choices=DocumentCategory.choices)
    template_key = serializers.CharField(required=False, default="default", max_length=128)
    language = serializers.CharField(required=False, default="en", max_length=8)
    expected_template_version_id = serializers.UUIDField(required=False)
    accepted_checkbox_labels = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=False,
    )
    context_type = serializers.CharField(max_length=64)
    context_id = serializers.CharField(max_length=128)
    data_snapshot = serializers.JSONField(required=False)
    idempotency_key = serializers.CharField(max_length=160)
    metadata = serializers.JSONField(required=False)


class DocumentAcceptanceArtifactRequestSerializer(serializers.Serializer[Any]):
    output_format = serializers.ChoiceField(
        choices=DocumentArtifactOutputFormat.choices,
        required=False,
        default=DocumentArtifactOutputFormat.PDF,
    )


class DocumentArtifactResponseSerializer(serializers.Serializer[Any]):
    rendered_artifact_id = serializers.UUIDField()
    content_type = serializers.CharField()
    filename = serializers.CharField()
    content_encoding = serializers.CharField()
    content = serializers.CharField()
    content_sha256 = serializers.CharField()
    manifest = serializers.JSONField()


def serialize_template(template: DocumentTemplate) -> dict[str, Any]:
    return dict(DocumentTemplateSerializer(template).data)


def serialize_template_version(version: DocumentTemplateVersion) -> dict[str, Any]:
    return dict(DocumentTemplateVersionSerializer(version).data)


def serialize_public_template_version(version: DocumentTemplateVersion) -> dict[str, Any]:
    payload = dict(PublicDocumentTemplateVersionSerializer(version).data)
    if statements := STATEMENTS.get(version.template.category):
        payload["checkbox_labels"] = list(statements)
    return payload


def serialize_acceptance(acceptance: DocumentAcceptanceEvidence) -> dict[str, Any]:
    return dict(DocumentAcceptanceEvidenceSerializer(acceptance).data)


def serialize_rendered_artifact(artifact: Any) -> dict[str, Any]:
    return {
        "rendered_artifact_id": str(artifact.rendered_artifact.id),
        "content_type": artifact.content_type,
        "filename": artifact.filename,
        "content_encoding": artifact.content_encoding,
        "content": artifact.content,
        "content_sha256": artifact.content_sha256,
        "manifest": artifact.manifest,
    }
