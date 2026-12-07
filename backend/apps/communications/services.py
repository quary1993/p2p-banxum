# ruff: noqa: E501

from __future__ import annotations

import base64
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, cast

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from backend.apps.communications.models import (
    CommunicationEvent,
    CommunicationEventType,
    EmailDeliveryRecord,
    EmailDeliveryStatus,
    NotificationClearMark,
    NotificationClearReason,
    NotificationReadReceipt,
)
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.domain.money import clean_number_format, localize_number_text
from backend.apps.platform_core.domain.time import now_utc, to_business_time
from backend.apps.platform_core.models import OutboxMessage
from backend.apps.platform_core.models.events import OutboxStatus
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    mark_outbox_failed,
    mark_outbox_processed,
    record_domain_event,
)


class CommunicationsError(RuntimeError):
    pass


class UnsupportedEmailTopicError(CommunicationsError):
    pass


class EmailProviderError(CommunicationsError):
    pass


class EmailNotNeededError(CommunicationsError):
    """The email is no longer wanted (for example the subscriber left): close it unsent."""


@dataclass(frozen=True, slots=True)
class EmailAttachment:
    filename: str
    content_type: str
    content_base64: str
    disposition: str = "attachment"


@dataclass(frozen=True, slots=True)
class RenderedEmail:
    recipient_email: str
    subject: str
    body_text: str
    body_html: str
    template_key: str
    metadata: dict[str, Any] = field(default_factory=dict)
    attachments: tuple[EmailAttachment, ...] = ()
    # Optional extras. Only providers that support them safely apply them (SendGrid); the
    # others ignore them, so content must never depend on them.
    reply_to: str = ""
    headers: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class EmailProviderResult:
    provider_message_id: str


@dataclass(frozen=True, slots=True)
class EmailButton:
    label: str
    url: str
    variant: str = "primary"


@dataclass(frozen=True, slots=True)
class EmailListItem:
    """One linked entry of a list section, for example a new project."""

    title: str
    detail: str
    url: str
    link_label: str


@dataclass(frozen=True, slots=True)
class EmailTemplateContent:
    notice_label: str
    preheader: str
    status_label: str
    status_tone: str
    headline: str
    paragraphs: tuple[str, ...]
    data_rows: tuple[tuple[str, str], ...] = ()
    buttons: tuple[EmailButton, ...] = ()
    fine_print: str = ""
    # One value shown large above the details, for example a confirmation code.
    highlight: tuple[str, str] | None = None
    # Data values typed by someone outside BANXUM: escaped, never turned into links, and
    # left-aligned so long text stays readable.
    plain_data_values: bool = False
    items: tuple[EmailListItem, ...] = ()
    # Replace the account-holder footer for emails to people without an account (public
    # site) and for internal emails. Empty keeps the default footer.
    footer_note: str = ""
    footer_links: tuple[tuple[str, str], ...] = ()
    # Q14: the one-click "Stop these alerts" link of an alert email (label, URL).
    stop_link: tuple[str, str] | None = None


class EmailProvider(Protocol):
    provider_name: str

    def send(self, email: RenderedEmail) -> EmailProviderResult: ...


@dataclass(frozen=True, slots=True)
class DispatchEmailOutboxCommand:
    limit: int | None = None
    now: Any | None = None


@dataclass(frozen=True, slots=True)
class DispatchEmailOutboxResult:
    processed_count: int
    sent_count: int
    failed_count: int
    dead_letter_count: int
    skipped_count: int
    message_ids: tuple[int, ...]


class MockEmailProvider:
    provider_name = "mock"
    supports_reply_to = True
    supports_custom_headers = True

    def send(self, email: RenderedEmail) -> EmailProviderResult:
        stable = f"{email.template_key}:{email.recipient_email}:{timezone.now().timestamp()}"
        return EmailProviderResult(provider_message_id=f"mock-{abs(hash(stable))}")


class SendGridEmailProvider:
    provider_name = "sendgrid"
    # SendGrid v3 mail/send documents both "reply_to" and "headers".
    supports_reply_to = True
    supports_custom_headers = True

    def send(self, email: RenderedEmail) -> EmailProviderResult:
        api_key = settings.SENDGRID_API_KEY
        from_email = settings.SENDGRID_FROM_EMAIL
        from_name = settings.SENDGRID_FROM_NAME
        if not api_key or not from_email:
            raise EmailProviderError("SendGrid provider is not configured.")

        payload = {
            "personalizations": [{"to": [{"email": email.recipient_email}]}],
            "from": {"email": from_email, "name": from_name},
            "subject": email.subject,
            "content": [
                {"type": "text/plain", "value": email.body_text},
                {"type": "text/html", "value": email.body_html or _html_from_text(email.body_text)},
            ],
            # These are transactional auth emails. Click tracking rewrites the
            # one-time magic-link/code URLs through a SendGrid redirect domain,
            # which mail-security scanners pre-fetch — consuming the single-use
            # token before the user clicks. Open tracking adds a pixel that has
            # no value here and can hurt deliverability. Disable both.
            "tracking_settings": {
                "click_tracking": {"enable": False, "enable_text": False},
                "open_tracking": {"enable": False},
            },
        }
        if email.reply_to:
            payload["reply_to"] = {"email": email.reply_to}
        if email.headers:
            payload["headers"] = dict(email.headers)
        if email.attachments:
            payload["attachments"] = [
                {
                    "content": attachment.content_base64,
                    "type": attachment.content_type,
                    "filename": attachment.filename,
                    "disposition": attachment.disposition,
                }
                for attachment in email.attachments
            ]
        request = urllib.request.Request(
            "https://api.sendgrid.com/v3/mail/send",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=settings.SENDGRID_TIMEOUT_SECONDS,
            ) as response:
                if response.status < 200 or response.status >= 300:
                    raise EmailProviderError(f"SendGrid returned HTTP {response.status}.")
                provider_message_id = response.headers.get("X-Message-Id", "")
        except urllib.error.HTTPError as exc:
            raise EmailProviderError(f"SendGrid returned HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise EmailProviderError("SendGrid request failed.") from exc
        return EmailProviderResult(provider_message_id=provider_message_id)


class TwilioEmailProvider:
    provider_name = "twilio_email"
    # The Twilio Email API (comms.twilio.com/v1/Emails) documents no reply-to and no
    # custom-header field, so neither is sent: the content never depends on them.
    supports_reply_to = False
    supports_custom_headers = False

    def send(self, email: RenderedEmail) -> EmailProviderResult:
        api_key_sid = settings.TWILIO_EMAIL_API_KEY_SID
        api_key_secret = settings.TWILIO_EMAIL_API_KEY_SECRET
        from_email = settings.TWILIO_EMAIL_FROM_EMAIL
        from_name = settings.TWILIO_EMAIL_FROM_NAME
        if not api_key_sid or not api_key_secret or not from_email:
            raise EmailProviderError("Twilio Email provider is not configured.")

        payload: dict[str, Any] = {
            "from": {"address": from_email, "name": from_name},
            "to": [{"address": email.recipient_email}],
            "content": {
                "subject": email.subject,
                "text": email.body_text,
                "html": email.body_html or _html_from_text(email.body_text),
            },
        }
        if email.attachments:
            payload["attachments"] = [
                {
                    "filename": attachment.filename,
                    "contentType": attachment.content_type,
                    "content": attachment.content_base64,
                }
                for attachment in email.attachments
            ]

        basic_token = base64.b64encode(f"{api_key_sid}:{api_key_secret}".encode()).decode("ascii")
        request = urllib.request.Request(
            "https://comms.twilio.com/v1/Emails",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Basic {basic_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=settings.TWILIO_EMAIL_TIMEOUT_SECONDS,
            ) as response:
                if response.status < 200 or response.status >= 300:
                    raise EmailProviderError(f"Twilio Email returned HTTP {response.status}.")
                response_body = response.read()
        except urllib.error.HTTPError as exc:
            raise EmailProviderError(f"Twilio Email returned HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise EmailProviderError("Twilio Email request failed.") from exc

        try:
            operation_id = str(json.loads(response_body).get("operationId", "")).strip()
        except (json.JSONDecodeError, AttributeError, TypeError) as exc:
            raise EmailProviderError("Twilio Email returned an invalid response.") from exc
        if not operation_id:
            raise EmailProviderError("Twilio Email response did not include an operation id.")
        return EmailProviderResult(provider_message_id=operation_id)


def _email_provider() -> EmailProvider:
    provider = settings.COMMUNICATIONS_EMAIL_PROVIDER.lower()
    if provider == "sendgrid":
        return SendGridEmailProvider()
    if provider == "twilio_email":
        return TwilioEmailProvider()
    if provider in {"mock", "local"}:
        return MockEmailProvider()
    raise EmailProviderError(f"Unsupported email provider '{provider}'.")


def _auth_services_module() -> Any:
    from importlib import import_module

    return import_module("backend.apps.accounts_auth.services")


def _email_login_token_model() -> Any:
    return apps.get_model("accounts_auth", "EmailLoginToken")


def _sensitive_action_code_model() -> Any:
    return apps.get_model("accounts_auth", "SensitiveActionCode")


def _user_model() -> Any:
    return apps.get_model("accounts_auth", "User")


def _document_acceptance_model() -> Any:
    return apps.get_model("documents", "DocumentAcceptanceEvidence")


def _documents_services_module() -> Any:
    from importlib import import_module

    return import_module("backend.apps.documents.services")


def _base_url() -> str:
    base_url = str(settings.PUBLIC_APP_BASE_URL).rstrip("/")
    if not base_url:
        raise CommunicationsError("PUBLIC_APP_BASE_URL is required to render email links.")
    return base_url


URL_RE = re.compile(r"https?://[^\s<>\"]+")

# Email design (October 2026 re-skin): the site's black-and-white system. Ink #0a0a0a on
# white, hairlines #e6e6e6, paper #f5f5f5, Archivo with Helvetica/Arial fallbacks, square
# cards, pill buttons and small tracked uppercase labels. Status tags follow the site's
# tags: green for confirmations, red for important notices, black for actions.
EMAIL_FONT_STACK = "'Archivo', 'Helvetica Neue', Helvetica, Arial, sans-serif"
EMAIL_INK = "#0a0a0a"
EMAIL_GRAPHITE = "#2a2a2a"
EMAIL_STEEL = "#6e6e6e"
EMAIL_STEEL_ON_INK = "#8a8a8a"
EMAIL_LINE = "#e6e6e6"
EMAIL_PAPER = "#f5f5f5"
# (background, border, text) per status tone.
STATUS_STYLES = {
    "confirmation": ("#1e7a46", "#1e7a46", "#ffffff"),
    "warning": (EMAIL_INK, EMAIL_INK, "#ffffff"),
    "danger": ("#b3261e", "#b3261e", "#ffffff"),
    "info": (EMAIL_PAPER, EMAIL_LINE, EMAIL_GRAPHITE),
}
# Hosted PNG copies of the brand wordmark (frontend/public/brand): email clients do not
# show SVG. Display sizes keep the SVG's aspect ratio; the files are 3x for sharp screens.
EMAIL_LOGO_PATH = "brand/banxum-email-logo.png"
EMAIL_LOGO_SIZE = (112, 20)
EMAIL_LOGO_INVERSE_PATH = "brand/banxum-email-logo-inverse.png"
EMAIL_LOGO_INVERSE_SIZE = (140, 25)


def _escape_attr(value: str) -> str:
    return html.escape(value, quote=True)


def _email_asset_url(path: str) -> str:
    """Absolute URL of a public email asset (logo), on the app domain by default."""

    base = str(getattr(settings, "EMAIL_ASSET_BASE_URL", "") or "").rstrip("/") or _base_url()
    return f"{base}/{path.lstrip('/')}"


def _wordmark_html(*, inverse: bool) -> str:
    """The brand logo for the email header (dark on white) or footer (white on black).

    The image's alt text is styled like the wordmark, so clients that block images
    still show the name. Another platform name gets a text wordmark, as in the portal.
    """

    platform = str(settings.PLATFORM_BRAND_NAME)
    color = "#ffffff" if inverse else EMAIL_INK
    if platform.strip().upper() != "BANXUM":
        return (
            f'<span class="font-sans" style="color:{color}; font-size:20px; font-weight:700; '
            f'letter-spacing:-0.3px; line-height:24px;">{html.escape(platform)}</span>'
        )
    path, (width, height) = (
        (EMAIL_LOGO_INVERSE_PATH, EMAIL_LOGO_INVERSE_SIZE)
        if inverse
        else (EMAIL_LOGO_PATH, EMAIL_LOGO_SIZE)
    )
    return (
        f'<img src="{_escape_attr(_email_asset_url(path))}" width="{width}" height="{height}" '
        f'alt="{html.escape(platform, quote=True)}" '
        f'style="display:block; width:{width}px; height:{height}px; border:0; outline:none; '
        f"text-decoration:none; color:{color}; font-family:{EMAIL_FONT_STACK}; font-size:18px; "
        f'font-weight:700; line-height:{height}px;" />'
    )


def _linkified_text(value: str, *, link_color: str = EMAIL_INK) -> str:
    result: list[str] = []
    position = 0
    for match in URL_RE.finditer(value):
        url = match.group(0)
        trailing = ""
        while url and url[-1] in ".,);]":
            trailing = url[-1] + trailing
            url = url[:-1]
        result.append(html.escape(value[position : match.start()]))
        safe_url = _escape_attr(url)
        result.append(
            f'<a href="{safe_url}" target="_blank" '
            f'style="color:{link_color}; text-decoration:underline; word-break:break-all;">'
            f"{html.escape(url)}</a>{html.escape(trailing)}"
        )
        position = match.end()
    result.append(html.escape(value[position:]))
    return "".join(result).replace("\n", "<br>")


def _paragraph_html(paragraphs: tuple[str, ...]) -> str:
    return "".join(
        (
            '<p class="font-sans" '
            f'style="margin:0 0 16px 0; color:{EMAIL_GRAPHITE}; font-size:15px; line-height:24px;">'
            f"{_linkified_text(paragraph)}</p>"
        )
        for paragraph in paragraphs
        if paragraph
    )


def _button_html(button: EmailButton, *, first: bool) -> str:
    safe_url = _escape_attr(button.url)
    safe_label = html.escape(button.label)
    if button.variant == "secondary":
        background = "#ffffff"
        color = EMAIL_INK
        border = "#c8c8c8"
    else:
        background = EMAIL_INK
        color = "#ffffff"
        border = EMAIL_INK
    width = max(160, min(280, 48 + len(button.label) * 9))
    padding = "0 10px 0 0" if first else "0"
    return f"""
                        <td class="btn-td" style="padding:{padding};">
                          <!--[if mso]>
                          <v:roundrect xmlns:v="urn:schemas-microsoft-com:vml" xmlns:w="urn:schemas-microsoft-com:office:word" href="{safe_url}" style="height:48px;v-text-anchor:middle;width:{width}px;" arcsize="50%" strokecolor="{border}" fillcolor="{background}">
                          <w:anchorlock/><center style="color:{color};font-family:Helvetica,Arial,sans-serif;font-size:15px;font-weight:600;">{safe_label}</center>
                          </v:roundrect>
                          <![endif]-->
                          <!--[if !mso]><!-- -->
                          <a class="btn-a font-sans" href="{safe_url}" target="_blank" style="display:inline-block; white-space:nowrap; background-color:{background}; color:{color}; font-size:15px; font-weight:600; line-height:46px; padding:0 28px; border:1px solid {border}; border-radius:999px; text-align:center;">{safe_label}</a>
                          <!--<![endif]-->
                        </td>"""


def _buttons_html(buttons: tuple[EmailButton, ...]) -> str:
    if not buttons:
        return ""
    button_cells = "\n".join(
        _button_html(button, first=index == 0) for index, button in enumerate(buttons)
    )
    return f"""
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:8px 40px 8px 40px;">
                    <table role="presentation" class="btn-table" cellpadding="0" cellspacing="0" border="0">
                      <tr>{button_cells}
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>"""


def _plain_text_html(value: str) -> str:
    """Escaped text with line breaks kept and no links made (text typed by outsiders)."""

    return html.escape(value).replace("\n", "<br>")


def _data_rows_html(rows: tuple[tuple[str, str], ...], *, plain: bool = False) -> str:
    if not rows:
        return ""
    row_html: list[str] = []
    for key, value in rows:
        border = f" border-top:1px solid {EMAIL_LINE};"
        if plain:
            value_cell = (
                f'<td class="font-sans data-v" align="left" style="padding:12px 0; color:{EMAIL_INK}; font-size:14px; line-height:20px; font-weight:500; word-break:break-word; overflow-wrap:anywhere; vertical-align:top;{border}">'
                f"{_plain_text_html(value)}</td>"
            )
            key_style = " vertical-align:top; width:34%;"
        else:
            value_cell = (
                f'<td class="font-mono data-v" align="right" style="padding:12px 0; color:{EMAIL_INK}; font-size:14px; line-height:20px; font-weight:600; word-break:break-word; overflow-wrap:anywhere;{border}">'
                f"{_linkified_text(value)}</td>"
            )
            key_style = ""
        row_html.append(
            "<tr>"
            f'<td class="font-sans data-k" style="padding:12px 16px 12px 0; color:{EMAIL_STEEL}; font-size:13px; line-height:19px;{key_style}{border}">'
            f"{html.escape(key)}</td>"
            f"{value_cell}"
            "</tr>"
        )
    rows_combined = "".join(row_html)
    return f"""
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:8px 40px 24px 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-bottom:1px solid {EMAIL_LINE};">
                      {rows_combined}
                    </table>
                  </td>
                </tr>
              </table>"""


def _items_html(items: tuple[EmailListItem, ...]) -> str:
    if not items:
        return ""
    item_html: list[str] = []
    for item in items:
        safe_url = _escape_attr(item.url)
        item_html.append(
            f"""
                      <tr>
                        <td style="padding:16px 0; border-top:1px solid {EMAIL_LINE};">
                          <a class="font-sans" href="{safe_url}" target="_blank" style="color:{EMAIL_INK}; font-size:16px; line-height:22px; font-weight:600; text-decoration:none;">{html.escape(item.title)}</a>
                          <div class="font-sans" style="color:{EMAIL_STEEL}; font-size:13px; line-height:19px; margin:4px 0 8px 0;">{html.escape(item.detail)}</div>
                          <a class="font-sans" href="{safe_url}" target="_blank" style="color:{EMAIL_INK}; font-size:13px; line-height:19px; font-weight:600; text-decoration:underline;">{html.escape(item.link_label)}</a>
                        </td>
                      </tr>"""
        )
    rows_combined = "".join(item_html)
    return f"""
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:8px 40px 24px 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-bottom:1px solid {EMAIL_LINE};">
                      {rows_combined}
                    </table>
                  </td>
                </tr>
              </table>"""


def _email_time(value: datetime) -> str:
    """A link or code expiry for people: "12 Oct 2026, 14:39 (Zurich time)"."""

    local = to_business_time(value)
    return f"{local.day:02d} {local.strftime('%b %Y, %H:%M')} (Zurich time)"


def _action_label(action: str) -> str:
    """Readable action name: bank_account_change -> Bank account change."""

    words = action.replace("_", " ").replace("-", " ").strip()
    # pin_setup -> PIN setup
    words = " ".join("PIN" if word == "pin" else word for word in words.split(" "))
    return words[:1].upper() + words[1:] if words else "Account action"


def _highlight_html(highlight: tuple[str, str] | None) -> str:
    if not highlight:
        return ""
    label, value = highlight
    return f"""
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:8px 40px 24px 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{EMAIL_PAPER}; border:1px solid {EMAIL_LINE};">
                      <tr>
                        <td align="center" style="padding:22px 16px 24px 16px;">
                          <div class="font-sans" style="color:{EMAIL_STEEL}; font-size:11px; font-weight:600; letter-spacing:2px; text-transform:uppercase; line-height:14px; margin:0 0 10px 0;">{html.escape(label)}</div>
                          <div class="font-mono code" style="color:{EMAIL_INK}; font-size:36px; font-weight:700; letter-spacing:8px; line-height:42px; padding-left:8px;">{html.escape(value)}</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>"""


def _render_banxum_email_html(content: EmailTemplateContent) -> str:
    platform = html.escape(str(settings.PLATFORM_BRAND_NAME))
    operator = html.escape(str(settings.LEGAL_OPERATOR_NAME))
    configured_support_email = str(getattr(settings, "SUPPORT_EMAIL", "") or "hq@banxum.com")
    support_email = html.escape(configured_support_email)
    base_url = _base_url()
    portal_url = _escape_attr(base_url)
    documents_url = _escape_attr(f"{base_url}/documents")
    settings_url = _escape_attr(f"{base_url}/settings")
    support_mailto = _escape_attr(f"mailto:{configured_support_email}")
    status_background, status_border, status_color = STATUS_STYLES.get(
        content.status_tone, STATUS_STYLES["info"]
    )
    preheader = html.escape(content.preheader[:180])
    notice_label = html.escape(content.notice_label)
    status_label = html.escape(content.status_label)
    headline = html.escape(content.headline)
    paragraphs = _paragraph_html(content.paragraphs)
    highlight = _highlight_html(content.highlight)
    data_panel = _data_rows_html(content.data_rows, plain=content.plain_data_values)
    items_panel = _items_html(content.items)
    buttons = _buttons_html(content.buttons)
    header_logo = _wordmark_html(inverse=False)
    footer_logo = _wordmark_html(inverse=True)
    label_style = (
        "font-size:11px; font-weight:600; letter-spacing:2px; text-transform:uppercase; "
        "line-height:14px;"
    )
    fine_print = (
        f"""
                    <p class="font-sans" style="margin:20px 0 0 0; color:{EMAIL_STEEL}; font-size:12px; line-height:19px;">
                      {_linkified_text(content.fine_print)}
                    </p>"""
        if content.fine_print
        else ""
    )
    if content.stop_link:
        stop_label, stop_url = content.stop_link
        fine_print += f"""
                    <p class="font-sans" style="margin:12px 0 0 0; color:{EMAIL_STEEL}; font-size:12px; line-height:19px;">
                      <a href="{_escape_attr(stop_url)}" target="_blank" style="color:{EMAIL_INK}; text-decoration:underline;">{html.escape(stop_label)}</a>
                    </p>"""
    footer_link = "color:#ffffff; text-decoration:underline; font-size:12px; line-height:18px;"
    if content.footer_note:
        footer_note = _linkified_text(content.footer_note, link_color="#ffffff")
    else:
        footer_note = f"""You receive transactional emails because you hold an active account or requested secure access. These cannot be unsubscribed while your account is open.
                Manage marketing preferences in <a href="{settings_url}" style="{footer_link}">Settings</a>."""
    if content.footer_links:
        footer_link_cells = "".join(
            f'<td class="font-sans" style="padding:{"0 16px 0 0" if index < len(content.footer_links) - 1 else "0"};">'
            f'<a href="{_escape_attr(url)}" style="{footer_link}">{html.escape(label)}</a></td>'
            for index, (label, url) in enumerate(content.footer_links)
        )
    else:
        footer_link_cells = f"""
                  <td class="font-sans" style="padding:0 16px 0 0;"><a href="{portal_url}" style="{footer_link}">Portal</a></td>
                  <td class="font-sans" style="padding:0 16px 0 0;"><a href="{documents_url}" style="{footer_link}">Documents</a></td>
                  <td class="font-sans" style="padding:0;"><a href="{support_mailto}" style="{footer_link}">{support_email}</a></td>"""
    return f"""<!DOCTYPE html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="X-UA-Compatible" content="IE=edge" />
  <meta name="x-apple-disable-message-reformatting" />
  <meta name="color-scheme" content="light only" />
  <meta name="supported-color-schemes" content="light only" />
  <title>{platform}</title>
  <!--[if mso]>
  <noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings></xml></noscript>
  <![endif]-->
  <link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    html, body {{ margin:0 !important; padding:0 !important; height:100% !important; width:100% !important; }}
    * {{ -ms-text-size-adjust:100%; -webkit-text-size-adjust:100%; }}
    table, td {{ mso-table-lspace:0pt !important; mso-table-rspace:0pt !important; border-collapse:collapse !important; }}
    img {{ -ms-interpolation-mode:bicubic; border:0; height:auto; line-height:100%; outline:none; text-decoration:none; }}
    a {{ text-decoration:none; }}
    a[x-apple-data-detectors] {{ color:inherit !important; text-decoration:none !important; font-size:inherit !important; font-family:inherit !important; font-weight:inherit !important; line-height:inherit !important; }}
    u + #body a {{ color:inherit; text-decoration:none; }}
    .font-sans {{ font-family:{EMAIL_FONT_STACK}; }}
    .font-mono {{ font-family:{EMAIL_FONT_STACK}; font-variant-numeric:tabular-nums; }}
    @media screen and (max-width:600px) {{
      .container {{ width:100% !important; max-width:100% !important; }}
      .px {{ padding-left:24px !important; padding-right:24px !important; }}
      .btn-table {{ width:100% !important; }}
      .btn-td {{ display:block !important; padding:0 0 12px 0 !important; }}
      .btn-a {{ display:block !important; text-align:center !important; }}
      .h1 {{ font-size:26px !important; line-height:31px !important; }}
      .code {{ font-size:30px !important; letter-spacing:6px !important; padding-left:6px !important; }}
      .data-k {{ display:block !important; width:100% !important; padding:12px 0 2px 0 !important; }}
      .data-v {{ display:block !important; width:100% !important; padding:0 0 12px 0 !important; text-align:left !important; border-top:0 !important; }}
    }}
  </style>
</head>
<body id="body" style="margin:0; padding:0; width:100%; background-color:{EMAIL_PAPER};">
  <div style="display:none; max-height:0; overflow:hidden; mso-hide:all; font-size:1px; line-height:1px; color:{EMAIL_PAPER}; opacity:0;">
    {preheader}
    &nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;
  </div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{EMAIL_PAPER};">
    <tr>
      <td align="center" style="padding:32px 12px 40px 12px;">
        <table role="presentation" class="container" width="600" cellpadding="0" cellspacing="0" border="0" style="width:600px; max-width:600px;">
          <tr>
            <td style="background-color:#ffffff; border:1px solid {EMAIL_LINE};">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:26px 40px 24px 40px; border-bottom:1px solid {EMAIL_LINE};">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td align="left" style="vertical-align:middle;">
                          <a href="{portal_url}" target="_blank" style="text-decoration:none;">{header_logo}</a>
                        </td>
                        <td align="right" class="font-sans" style="vertical-align:middle; color:{EMAIL_STEEL}; {label_style}">{notice_label}</td>
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:36px 40px 4px 40px;">
                    <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin-bottom:20px;">
                      <tr>
                        <td class="font-sans" style="background-color:{status_background}; border:1px solid {status_border}; padding:5px 9px; color:{status_color}; font-size:11px; font-weight:700; letter-spacing:1.3px; text-transform:uppercase; line-height:13px;">{status_label}</td>
                      </tr>
                    </table>
                    <h1 class="font-sans h1" style="margin:0 0 16px 0; color:{EMAIL_INK}; font-size:30px; line-height:35px; font-weight:600; letter-spacing:-0.6px;">{headline}</h1>
                    {paragraphs}
                  </td>
                </tr>
              </table>
              {highlight}
              {data_panel}
              {items_panel}
              {buttons}
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td class="px" style="padding:20px 40px 36px 40px;">
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                      <tr><td style="height:1px; background-color:{EMAIL_LINE}; font-size:0; line-height:0;">&nbsp;</td></tr>
                    </table>
                    {fine_print}
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td class="px" style="background-color:{EMAIL_INK}; padding:32px 40px 30px 40px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr><td style="padding:0 0 18px 0;">{footer_logo}</td></tr>
              </table>
              <p class="font-sans" style="margin:0 0 10px 0; color:{EMAIL_STEEL_ON_INK}; font-size:12px; line-height:19px;">
                <strong style="color:#ffffff; font-weight:600;">{platform}</strong> is a peer-to-peer lending platform operated by {operator}.
              </p>
              <p class="font-sans" style="margin:0 0 18px 0; color:{EMAIL_STEEL_ON_INK}; font-size:12px; line-height:19px;">
                {footer_note}
              </p>
              <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                <tr>{footer_link_cells}
                </tr>
              </table>
              <p class="font-sans" style="margin:20px 0 0 0; color:{EMAIL_STEEL}; font-size:11px; line-height:16px;">&copy; 2026 {operator}. All rights reserved.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _html_from_text(body_text: str) -> str:
    return _render_banxum_email_html(
        EmailTemplateContent(
            notice_label="Account notice",
            preheader=body_text.splitlines()[0]
            if body_text.splitlines()
            else "BANXUM account notice",
            status_label="Information",
            status_tone="info",
            headline="Account notice",
            paragraphs=tuple(
                paragraph for paragraph in body_text.split("\n\n") if paragraph.strip()
            ),
            fine_print=(
                "This is an automated transactional account notice. "
                f"If you need help, contact {getattr(settings, 'SUPPORT_EMAIL', '') or 'hq@banxum.com'}."
            ),
        )
    )


REDACTED_SECRET = "[redacted]"
MAGIC_LINK_PURPOSE_EXISTING_ACCOUNT = "existing_account"
# Investor and account emails use "email."; the public-site newsletter uses
# "marketing_email." so it stays out of the investor notification centre, which lists
# "email." deliveries by recipient address (COMMS-DEC-009).
TRANSACTIONAL_EMAIL_TOPIC_PREFIX = "email."
MARKETING_EMAIL_TOPIC_PREFIX = "marketing_email."
EMAIL_TOPIC_PREFIXES = (TRANSACTIONAL_EMAIL_TOPIC_PREFIX, MARKETING_EMAIL_TOPIC_PREFIX)
PUBLIC_ENQUIRY_EMAIL_TOPIC = "email.public_enquiry"
NEWSLETTER_CONFIRMATION_EMAIL_TOPIC = "marketing_email.newsletter_confirmation"
NEWSLETTER_NEW_PROJECTS_EMAIL_TOPIC = "marketing_email.newsletter_new_projects"


def _email_topic_filter() -> Q:
    query = Q()
    for prefix in EMAIL_TOPIC_PREFIXES:
        query |= Q(topic__startswith=prefix)
    return query


def magic_link_login_url(raw_token: str) -> str:
    """Sign-in URL with the token in the fragment (audit A-49).

    A fragment never reaches a server: it is not in access logs, proxies or the
    Referer header. The portal reads it and removes it from the address bar before it
    calls any API.
    """

    return f"{_base_url()}/login#token={urllib.parse.quote(raw_token, safe='')}"


def _render_magic_link_email(message: OutboxMessage, *, redact_secrets: bool) -> RenderedEmail:
    payload = message.payload
    token_id = str(payload.get("delivery_secret_ref", ""))
    recipient = str(payload.get("email", "")).strip().lower()
    if not token_id or not recipient:
        raise CommunicationsError("Magic-link email payload is incomplete.")

    token_model = _email_login_token_model()
    token = token_model.objects.select_related("user").get(id=token_id)
    if redact_secrets:
        login_url = f"{_base_url()}/login#token={REDACTED_SECRET}"
    else:
        raw_token = _auth_services_module().delivery_secret_for_magic_link(token)
        login_url = magic_link_login_url(raw_token)
    platform = settings.PLATFORM_BRAND_NAME
    operator = settings.LEGAL_OPERATOR_NAME
    existing_account = str(payload.get("purpose", "")) == MAGIC_LINK_PURPOSE_EXISTING_ACCOUNT
    if existing_account:
        subject = f"Your {platform} account already exists"
        intro = (
            f"We received a request to open a new {platform} account with this email "
            "address. You already have an account, so we did not open a new one."
        )
        headline = f"You already have a {platform} account"
        ignore_line = "If you did not make this request, you can ignore this email."
    else:
        subject = f"Your {platform} login link"
        intro = ""
        headline = f"Sign in to {platform}"
        ignore_line = "If you did not request this email, you can ignore it."
    body_text = (
        (f"{intro}\n\n" if intro else "")
        + f"Use this secure link to sign in to {platform}:\n\n"
        f"{login_url}\n\n"
        f"The link expires at {_email_time(token.expires_at)} and can be used only once.\n"
        f"{ignore_line}\n\n"
        f"{platform} is operated by {operator}."
    )
    paragraphs: tuple[str, ...] = (
        *((intro,) if intro else ()),
        f"Use this secure one-time link to sign in to {platform}.",
        f"The link can be used only once. {ignore_line}",
    )
    return RenderedEmail(
        recipient_email=recipient,
        subject=subject,
        body_text=body_text,
        body_html=_render_banxum_email_html(
            EmailTemplateContent(
                notice_label="Secure login",
                preheader=f"Use your secure one-time {platform} login link.",
                status_label="One-time link",
                status_tone="info",
                headline=headline,
                paragraphs=paragraphs,
                data_rows=(
                    ("Expires", _email_time(token.expires_at)),
                    ("Recipient", recipient),
                ),
                buttons=(EmailButton("Open secure login link", login_url),),
                fine_print=(
                    f"If the button does not work, copy this link into your browser: {login_url}. "
                    f"{platform} is operated by {operator}."
                ),
            )
        ),
        template_key=(
            "auth.magic_link.existing_account.v1" if existing_account else "auth.magic_link.v1"
        ),
        metadata={
            "user_id": str(payload.get("user_id", "")),
            "expires_at": token.expires_at.isoformat(),
            "secret_redacted_in_outbox": bool(payload.get("secret_redacted")),
            "secret_redacted_in_record": redact_secrets,
        },
    )


def _render_sensitive_action_code_email(
    message: OutboxMessage,
    *,
    redact_secrets: bool,
) -> RenderedEmail:
    payload = message.payload
    code_id = str(payload.get("delivery_secret_ref", ""))
    recipient = str(payload.get("email", "")).strip().lower()
    action = str(payload.get("action", "sensitive_action"))
    if not code_id or not recipient:
        raise CommunicationsError("Sensitive-action email payload is incomplete.")

    code_model = _sensitive_action_code_model()
    code_record = code_model.objects.select_related("user").get(id=code_id)
    raw_code = (
        REDACTED_SECRET
        if redact_secrets
        else _auth_services_module().delivery_secret_for_sensitive_action_code(code_record)
    )
    platform = settings.PLATFORM_BRAND_NAME
    operator = settings.LEGAL_OPERATOR_NAME
    subject = f"Your {platform} confirmation code"
    # 18.5: a code of an operation confirms only that operation (stored on the code record).
    summary = str(getattr(code_record, "operation_summary", "") or "").strip()
    summary_text = (
        f"It confirms only this operation: {summary}.\n"
        "If these details are not what you asked for, do not use the code.\n"
        if summary
        else ""
    )
    body_text = (
        f"Your {platform} confirmation code is:\n\n"
        f"{raw_code}\n\n"
        f"It expires at {_email_time(code_record.expires_at)} and is valid for: "
        f"{_action_label(action)}.\n"
        f"{summary_text}"
        "If you did not request this code, contact support and do not share it.\n\n"
        f"{platform} is operated by {operator}."
    )
    data_rows: tuple[tuple[str, str], ...] = (
        ("Action", _action_label(action)),
        *((("Operation", summary),) if summary else ()),
        ("Expires", _email_time(code_record.expires_at)),
    )
    return RenderedEmail(
        recipient_email=recipient,
        subject=subject,
        body_text=body_text,
        body_html=_render_banxum_email_html(
            EmailTemplateContent(
                notice_label="Confirmation code",
                preheader=f"Your {platform} confirmation code for: {_action_label(action)}.",
                status_label="Action needed",
                status_tone="warning",
                headline="Confirm this account action",
                paragraphs=(
                    f"Use this code to confirm your {platform} action.",
                    *(
                        (
                            f"It confirms only this operation: {summary}. If these details are "
                            "not what you asked for, do not use the code.",
                        )
                        if summary
                        else ()
                    ),
                    "Never share this code. If you did not request it, contact support and do not continue.",
                ),
                highlight=("Your confirmation code", raw_code),
                data_rows=data_rows,
                buttons=(EmailButton("Open BANXUM", _base_url()),),
                fine_print=f"{platform} is operated by {operator}.",
            )
        ),
        template_key=f"auth.{action}.code.v1",
        metadata={
            "user_id": str(payload.get("user_id", "")),
            "action": action,
            "expires_at": code_record.expires_at.isoformat(),
            "secret_redacted_in_outbox": bool(payload.get("secret_redacted")),
            "secret_redacted_in_record": redact_secrets,
        },
    )


def _render_document_acceptance_pdf_email(message: OutboxMessage) -> RenderedEmail:
    payload = message.payload
    acceptance_id = str(payload.get("acceptance_id", "")).strip()
    if not acceptance_id:
        raise CommunicationsError("Document-acceptance email payload is incomplete.")

    acceptance_model = _document_acceptance_model()
    acceptance = (
        acceptance_model.objects.select_related("template", "template_version")
        .filter(id=acceptance_id)
        .first()
    )
    if acceptance is None:
        raise CommunicationsError("Document acceptance evidence was not found.")

    user = _user_model().objects.filter(id=acceptance.user_id).first()
    if user is None:
        raise CommunicationsError("Document acceptance user was not found.")
    recipient = str(getattr(user, "email", "") or payload.get("email", "")).strip().lower()
    if not recipient:
        raise CommunicationsError("Document acceptance recipient email is missing.")

    platform = settings.PLATFORM_BRAND_NAME
    operator = settings.LEGAL_OPERATOR_NAME
    title = str(acceptance.template_version.title)
    subject = f"Your accepted {platform} document is available"
    documents_url = f"{_base_url()}/documents"
    body_text = (
        f"The {platform} document you accepted is available in your portal documents.\n\n"
        f"Document: {title}\n"
        f"Accepted at: {acceptance.accepted_at.isoformat()}\n"
        f"Acceptance ID: {acceptance.id}\n"
        f"Document hash: {acceptance.template_hash}\n"
        "\n"
        f"You can generate the accepted document PDF in the {platform} portal:\n"
        f"{documents_url}\n\n"
        f"{platform} is operated by {operator}."
    )
    metadata = {
        "acceptance_id": str(acceptance.id),
        "document_category": acceptance.category,
        "template_version_id": str(acceptance.template_version_id),
        "template_hash": acceptance.template_hash,
        "attachment_count": 0,
    }
    return RenderedEmail(
        recipient_email=recipient,
        subject=subject,
        body_text=body_text,
        body_html=_render_banxum_email_html(
            EmailTemplateContent(
                notice_label="Document evidence",
                preheader=f"Your accepted {platform} document is available in the portal.",
                status_label="Confirmation",
                status_tone="confirmation",
                headline="Your accepted document is available",
                paragraphs=(
                    (
                        f"The {platform} document you accepted is available in your portal "
                        "Documents section."
                    ),
                    (
                        "The PDF is generated on demand from immutable clickwrap evidence: the "
                        "accepted template version, content hash, checkbox text, context, "
                        "timestamp, and audit record."
                    ),
                ),
                data_rows=(
                    ("Document", title),
                    ("Accepted at", acceptance.accepted_at.isoformat()),
                    ("Acceptance ID", str(acceptance.id)),
                    ("Document hash", acceptance.template_hash),
                ),
                buttons=(EmailButton("Open documents", documents_url),),
                fine_print=(
                    f"If the button does not work, open {documents_url}. "
                    f"{platform} is operated by {operator}."
                ),
            )
        ),
        template_key="documents.acceptance_portal_notice.v1",
        metadata=metadata,
    )


def _payload_status_for_topic(topic: str, template_key: str) -> tuple[str, str]:
    combined = f"{topic} {template_key}".lower()
    if any(token in combined for token in ("reminder", "deadline", "warning", "ageing")):
        return ("Action needed", "warning")
    if any(token in combined for token in ("failed", "default", "penalty", "risk")):
        return ("Important", "danger")
    if any(token in combined for token in ("confirmation", "credited", "completed", "approved")):
        return ("Confirmation", "confirmation")
    return ("Information", "info")


def _payload_data_rows(payload: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    raw_rows = payload.get("data_rows")
    if not isinstance(raw_rows, list):
        return ()
    rows: list[tuple[str, str]] = []
    for item in raw_rows[:8]:
        if isinstance(item, dict):
            label = str(item.get("label", "")).strip()
            value = str(item.get("value", "")).strip()
        elif isinstance(item, list | tuple) and len(item) >= 2:
            label = str(item[0]).strip()
            value = str(item[1]).strip()
        else:
            continue
        if label and value:
            rows.append((label, value))
    return tuple(rows)


def _payload_buttons(payload: dict[str, Any]) -> tuple[EmailButton, ...]:
    raw_buttons = payload.get("buttons")
    buttons: list[EmailButton] = []
    if isinstance(raw_buttons, list):
        for item in raw_buttons[:2]:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label", "")).strip()
            url = str(item.get("url", "")).strip()
            variant = str(item.get("variant", "primary")).strip() or "primary"
            if label and url.startswith(("https://", "http://")):
                buttons.append(EmailButton(label=label, url=url, variant=variant))
    if buttons:
        return tuple(buttons)
    action_url = str(payload.get("action_url", "")).strip()
    action_label = str(payload.get("action_label", "")).strip() or "Open BANXUM"
    if action_url.startswith(("https://", "http://")):
        return (EmailButton(action_label, action_url),)
    return ()


_LOCALIZED_PAYLOAD_KEYS = (
    "subject",
    "body_text",
    "body_html",
    "preheader",
    "headline",
    "status_label",
    "fine_print",
)


def recipient_number_format(payload: dict[str, Any]) -> str:
    """U33-DEC-32: the recipient's number format (European when the account has none)."""
    user_id = str(payload.get("user_id") or "").strip()
    number_format: Any = None
    if user_id:
        user_model = get_user_model()
        try:
            number_format = (
                user_model.objects.filter(pk=user_id)
                .values_list("number_format", flat=True)
                .first()
            )
        except (ValueError, DjangoValidationError):
            number_format = None
    return clean_number_format(number_format)


def _localized_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """The amounts and percentages of a message in the recipient's format (U33-DEC-32)."""
    number_format = recipient_number_format(payload)
    localized = dict(payload)
    for key in _LOCALIZED_PAYLOAD_KEYS:
        value = localized.get(key)
        if isinstance(value, str):
            localized[key] = localize_number_text(value, number_format)
    rows = localized.get("data_rows")
    if isinstance(rows, list):
        localized["data_rows"] = [
            [
                localize_number_text(cell, number_format) if isinstance(cell, str) else cell
                for cell in row
            ]
            if isinstance(row, list | tuple)
            else row
            for row in rows
        ]
    return localized


def _resolve_secret_link(payload: dict[str, Any], *, redact: bool) -> str:
    """18.5: a single-use security link whose token is read from the auth record at send time
    and never stored: the payload has only ``action_url_template`` with ``{secret}``."""
    template = str(payload.get("action_url_template", "") or "")
    secret_type = str(payload.get("delivery_secret_type", "") or "")
    auth = _auth_services_module()
    if not template or secret_type not in auth.SECURITY_LINK_SECRET_TYPES:
        return ""
    if redact:
        return template.replace("{secret}", REDACTED_SECRET)
    secret = auth.delivery_secret_for_security_link(
        secret_type, str(payload.get("delivery_secret_ref", ""))
    )
    if not secret:
        raise EmailNotNeededError("The security link is no longer usable.")
    return template.replace("{secret}", urllib.parse.quote(secret, safe=""))


def _render_payload_email(message: OutboxMessage, *, redact: bool = False) -> RenderedEmail:
    payload = _localized_payload(dict(message.payload or {}))
    secret_link = _resolve_secret_link(payload, redact=redact)
    if secret_link:
        payload["action_url"] = secret_link
        payload["body_text"] = (
            f"{str(payload.get('body_text', '')).strip()}\n\n"
            f"{payload.get('action_label') or 'Open the link'}: {secret_link}"
        )
    from backend.apps.communications.alert_stop import stop_link_from_payload

    # Q14: alert emails carry a one-click "Stop these alerts" link (redacted in stored copies).
    stop_link = stop_link_from_payload(payload, base_url=_base_url(), redact=redact)
    recipient = (
        str(payload.get("email") or payload.get("recipient_email") or payload.get("to_email") or "")
        .strip()
        .lower()
    )
    subject = str(payload.get("subject", "")).strip()
    body_text = str(payload.get("body_text", "")).strip()
    body_html = str(payload.get("body_html", "")).strip()
    template_key = str(payload.get("template_key", message.topic)).strip()
    if not recipient or not subject or not (body_text or body_html):
        raise UnsupportedEmailTopicError(
            f"Email topic '{message.topic}' has no renderable template."
        )
    if not body_text:
        body_text = html.unescape(body_html)
    if stop_link is not None and not body_html:
        paragraphs_text = body_text
        body_text = f"{body_text}\n\n{stop_link[0]}: {stop_link[1]}"
    else:
        paragraphs_text = body_text
    if not body_html:
        status_label, status_tone = _payload_status_for_topic(message.topic, template_key)
        paragraphs = tuple(
            paragraph for paragraph in paragraphs_text.split("\n\n") if paragraph.strip()
        )
        body_html = _render_banxum_email_html(
            EmailTemplateContent(
                notice_label=str(payload.get("notice_label", "Investor notice")),
                preheader=str(payload.get("preheader", paragraphs[0] if paragraphs else subject)),
                status_label=str(payload.get("status_label", status_label)),
                status_tone=str(payload.get("status_tone", status_tone)),
                headline=str(payload.get("headline", subject)),
                paragraphs=paragraphs,
                data_rows=_payload_data_rows(payload),
                buttons=_payload_buttons(payload),
                fine_print=str(
                    payload.get(
                        "fine_print",
                        (
                            "This is an automated transactional account notice. "
                            f"If you need help, contact {getattr(settings, 'SUPPORT_EMAIL', '') or 'hq@banxum.com'}."
                        ),
                    )
                ),
                stop_link=stop_link,
            )
        )
    return RenderedEmail(
        recipient_email=recipient,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        template_key=template_key,
        metadata={"payload_template": True},
        reply_to=_payload_reply_to(payload.get("reply_to")),
    )


def _payload_reply_to(value: Any) -> str:
    """A payload's Reply-To only if it is one valid address (no CR/LF or list)."""
    address = str(value or "").strip()
    if not address or len(address) > 254 or any(ch in address for ch in '\r\n\x00,;<>"'):
        return ""
    try:
        validate_email(address)
    except DjangoValidationError:
        return ""
    return address


def render_email_for_outbox_message(
    message: OutboxMessage,
    *,
    redact_secrets: bool = False,
) -> RenderedEmail:
    """Render an outbox email.

    ``redact_secrets=True`` gives the copy that is stored: login links and codes are
    replaced by "[redacted]". Only the provider ever receives the live secret, and it
    is decrypted from the auth record at send time (audit A-49).
    """

    if message.topic == "email.magic_link_requested":
        return _render_magic_link_email(message, redact_secrets=redact_secrets)
    if message.topic == "email.sensitive_action_code_requested":
        return _render_sensitive_action_code_email(message, redact_secrets=redact_secrets)
    if message.topic == "email.document_acceptance_pdf":
        return _render_document_acceptance_pdf_email(message)
    if message.topic == PUBLIC_ENQUIRY_EMAIL_TOPIC:
        from backend.apps.communications import public_forms

        return public_forms.render_public_enquiry_email(message, redact=redact_secrets)
    if message.topic in {NEWSLETTER_CONFIRMATION_EMAIL_TOPIC, NEWSLETTER_NEW_PROJECTS_EMAIL_TOPIC}:
        from backend.apps.communications import newsletter

        return newsletter.render_newsletter_email(message, redact=redact_secrets)
    if message.topic.startswith("email."):
        return _render_payload_email(message, redact=redact_secrets)
    raise UnsupportedEmailTopicError(f"Outbox topic '{message.topic}' is not an email topic.")


def _record_delivery_attempt(
    *,
    message: OutboxMessage,
    rendered_email: RenderedEmail | None,
    provider_name: str,
    attempt_number: int,
    status: EmailDeliveryStatus,
    provider_message_id: str = "",
    error: str = "",
) -> EmailDeliveryRecord:
    return cast(
        EmailDeliveryRecord,
        EmailDeliveryRecord.objects.create(
            outbox_message=message,
            topic=message.topic,
            template_key=rendered_email.template_key if rendered_email else message.topic,
            recipient_email=rendered_email.recipient_email if rendered_email else "",
            subject=rendered_email.subject if rendered_email else "",
            body_text=rendered_email.body_text if rendered_email else "",
            body_html=rendered_email.body_html if rendered_email else "",
            provider=provider_name,
            provider_message_id=provider_message_id,
            status=status,
            attempt_number=attempt_number,
            sent_at=now_utc() if status == EmailDeliveryStatus.SENT else None,
            error=error[:4000],
            metadata={
                **(rendered_email.metadata if rendered_email else {}),
                "attachments": [
                    {
                        "filename": attachment.filename,
                        "content_type": attachment.content_type,
                        "disposition": attachment.disposition,
                    }
                    for attachment in (rendered_email.attachments if rendered_email else ())
                ],
            },
        ),
    )


def _record_delivery_events(record: EmailDeliveryRecord) -> None:
    if record.status == EmailDeliveryStatus.SENT:
        event_type = CommunicationEventType.EMAIL_SENT
        action = "communications.email_sent"
        domain_event = "EmailSent"
    else:
        event_type = CommunicationEventType.EMAIL_FAILED
        action = "communications.email_failed"
        domain_event = "EmailDeliveryFailed"
    CommunicationEvent.objects.create(
        event_type=event_type,
        outbox_message=record.outbox_message,
        email_delivery_record=record,
        metadata={
            "topic": record.topic,
            "recipient_email": record.recipient_email,
            "attempt_number": record.attempt_number,
            "status": record.status,
        },
    )
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action=action,
            target_type="OutboxMessage",
            target_id=str(record.outbox_message_id),
            metadata={
                "email_delivery_record_id": str(record.id),
                "topic": record.topic,
                "recipient_email": record.recipient_email,
                "attempt_number": record.attempt_number,
                "status": record.status,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type=domain_event,
            aggregate_type="OutboxMessage",
            aggregate_id=str(record.outbox_message_id),
            payload={
                "email_delivery_record_id": str(record.id),
                "topic": record.topic,
                "status": record.status,
            },
            idempotency_key=f"communications:{record.status}:{record.id}",
        )
    )


def _due_email_message_ids(*, limit: int, now: Any) -> list[int]:
    return list(
        OutboxMessage.objects.filter(status=OutboxStatus.PENDING)
        .filter(_email_topic_filter())
        .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
        .order_by("created_at", "id")
        .values_list("id", flat=True)[:limit]
    )


@transaction.atomic
def _dispatch_one_email_message(
    message_id: int, *, provider: EmailProvider, now: Any, expected_key: str | None = None
) -> bool:
    rows = (
        OutboxMessage.objects.select_for_update()
        .filter(id=message_id, status=OutboxStatus.PENDING)
        .filter(_email_topic_filter())
    )
    # A QA restore can reuse a numeric row ID while a background send is waiting.
    if expected_key is not None:
        rows = rows.filter(idempotency_key=expected_key)
    message = rows.first()
    if message is None:
        return False
    if message.next_attempt_at is not None and message.next_attempt_at > now:
        return False

    attempt_number = message.attempts + 1
    # The stored copy never holds a live login link or code: the provider gets the
    # rendered email, the delivery record gets the redacted one (audit A-49).
    stored_email: RenderedEmail | None = None
    try:
        rendered_email = render_email_for_outbox_message(message)
        stored_email = render_email_for_outbox_message(message, redact_secrets=True)
        provider_result = provider.send(rendered_email)
        record = _record_delivery_attempt(
            message=message,
            rendered_email=stored_email,
            provider_name=provider.provider_name,
            provider_message_id=provider_result.provider_message_id,
            attempt_number=attempt_number,
            status=EmailDeliveryStatus.SENT,
        )
        mark_outbox_processed(message)
        _record_delivery_events(record)
    except EmailNotNeededError:
        # Nothing was sent and nothing will be: close the message without a delivery record.
        mark_outbox_processed(message)
        return True
    except Exception as exc:
        error = str(exc) or exc.__class__.__name__
        record = _record_delivery_attempt(
            message=message,
            rendered_email=stored_email,
            provider_name=provider.provider_name,
            attempt_number=attempt_number,
            status=EmailDeliveryStatus.FAILED,
            error=error,
        )
        mark_outbox_failed(message, error)
        _record_delivery_events(record)
        _after_email_delivery(message, record)
        return True
    _after_email_delivery(message, record)
    return True


def _after_email_delivery(message: OutboxMessage, record: EmailDeliveryRecord) -> None:
    """Mirror the delivery outcome on the business record that asked for the email."""

    if message.topic == PUBLIC_ENQUIRY_EMAIL_TOPIC:
        from backend.apps.communications import public_forms

        public_forms.record_public_enquiry_delivery(message, record)


def dispatch_due_email_outbox_messages(
    command: DispatchEmailOutboxCommand | None = None,
) -> DispatchEmailOutboxResult:
    command = command or DispatchEmailOutboxCommand()
    now = command.now or timezone.now()
    limit = command.limit or settings.COMMUNICATIONS_DISPATCH_LIMIT
    provider = _email_provider()
    message_ids = _due_email_message_ids(limit=limit, now=now)

    processed_ids: list[int] = []
    skipped = 0
    for message_id in message_ids:
        dispatched = _dispatch_one_email_message(message_id, provider=provider, now=now)
        if dispatched:
            processed_ids.append(message_id)
        else:
            skipped += 1

    records = EmailDeliveryRecord.objects.filter(outbox_message_id__in=processed_ids)
    latest_records = {
        record.outbox_message_id: record
        for record in records.order_by("outbox_message_id", "attempt_number")
    }
    sent = sum(1 for record in latest_records.values() if record.status == EmailDeliveryStatus.SENT)
    failed = sum(
        1 for record in latest_records.values() if record.status == EmailDeliveryStatus.FAILED
    )
    dead_letter = OutboxMessage.objects.filter(
        id__in=processed_ids,
        status=OutboxStatus.DEAD_LETTER,
    ).count()
    return DispatchEmailOutboxResult(
        processed_count=len(processed_ids),
        sent_count=sent,
        failed_count=failed,
        dead_letter_count=dead_letter,
        skipped_count=skipped,
        message_ids=tuple(processed_ids),
    )


def dispatch_email_outbox_message_now(message_id: int, *, expected_key: str | None = None) -> bool:
    """Dispatch one queued email immediately.

    Auth and step-up emails are time-sensitive. They still go through the
    durable outbox, but callers can ask for immediate delivery after their
    transaction commits so the scheduled dispatcher is only the retry fallback.
    """
    provider = _email_provider()
    return _dispatch_one_email_message(
        message_id, provider=provider, now=timezone.now(), expected_key=expected_key
    )


def read_notification_message_ids(
    *, investor_user_id: str, outbox_message_ids: list[int]
) -> set[int]:
    """Outbox messages among ``outbox_message_ids`` the investor has marked as read."""
    if not outbox_message_ids:
        return set()
    return set(
        NotificationReadReceipt.objects.filter(
            investor_user_id=investor_user_id,
            outbox_message_id__in=outbox_message_ids,
        ).values_list("outbox_message_id", flat=True)
    )


def notifications_cleared_through(*, investor_user_id: str) -> int:
    """The highest outbox number that the investor's notification list leaves out (0: none)."""
    mark = (
        NotificationClearMark.objects.filter(investor_user_id=investor_user_id)
        .order_by("-cleared_through_outbox_id")
        .values_list("cleared_through_outbox_id", flat=True)
        .first()
    )
    return int(mark or 0)


@transaction.atomic
def clear_notifications(
    *,
    investor_user_id: str,
    through_outbox_id: int,
    reason: str = NotificationClearReason.INVESTOR,
) -> bool:
    """Leave every notification up to ``through_outbox_id`` out of the investor's list.

    The messages and their read receipts stay. Returns False when nothing new is cleared (the
    list was already cleared that far), so repeating a call is a no-op.
    """
    if through_outbox_id <= notifications_cleared_through(investor_user_id=investor_user_id):
        return False
    NotificationClearMark.objects.create(
        investor_user_id=investor_user_id,
        cleared_through_outbox_id=int(through_outbox_id),
        reason=NotificationClearReason(reason),
    )
    return True


@transaction.atomic
def mark_notifications_read(*, investor_user_id: str, outbox_message_ids: list[int]) -> int:
    """Record read receipts for the given messages; already-read messages are left as they are.

    The caller must only pass messages addressed to this investor. Returns the number of
    newly recorded receipts, so repeating a call is a no-op.
    """
    wanted = set(outbox_message_ids)
    already_read = read_notification_message_ids(
        investor_user_id=investor_user_id,
        outbox_message_ids=list(wanted),
    )
    new_ids = sorted(wanted - already_read)
    NotificationReadReceipt.objects.bulk_create(
        [
            NotificationReadReceipt(investor_user_id=investor_user_id, outbox_message_id=message_id)
            for message_id in new_ids
        ],
        ignore_conflicts=True,
    )
    return len(new_ids)
