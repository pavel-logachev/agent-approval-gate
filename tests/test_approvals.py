from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from agent_approval_gate import (
    DOUBLE_CLICK,
    SEAL,
    check_version,
    fingerprint,
    seal,
)


def make_draft(**overrides):
    base = {
        "channel": "telegram",
        "recipient": "@client",
        "body": "Добрый день, отправил смету.",
        "leadId": "lead-1",
        "filePath": "leads/lead-1/draft.md",
        "status": "PENDING",
        "approvedBy": None,
        "approvedSha256": None,
        "approvedAt": None,
        "updatedAt": datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return base


def strip_seal(payload):
    return {k: v for k, v in payload.items() if k not in SEAL}


def test_agent_cannot_seal_approval():
    old = make_draft()
    raw_payload = {
        "status": "APPROVED",
        "approvedBy": "crm-ui",
        "approvedSha256": fingerprint(old),
    }
    payload = strip_seal(raw_payload)
    data = {**old, **payload}

    seal("mcp-agent", old, payload, data)

    assert data["approvedBy"] is None
    assert data["approvedSha256"] is None
    assert data["approvedAt"] is None


def test_human_ui_seals_sha256_and_actor():
    old = make_draft()
    payload = {"status": "APPROVED"}
    data = {**old, **payload}

    seal("crm-ui", old, payload, data)

    assert data["status"] == "APPROVED"
    assert data["approvedBy"] == "crm-ui"
    assert data["approvedSha256"] == fingerprint(data)
    assert data["approvedAt"] is not None


def test_editing_signed_field_after_approval_resets_to_pending():
    old = make_draft()
    approve_payload = {"status": "APPROVED"}
    approved = {**old, **approve_payload}
    seal("crm-ui", old, approve_payload, approved)

    edit_payload = {"body": "Добрый день, отправил смету со скидкой 30%."}
    edited = {**approved, **edit_payload}
    seal("mcp-agent", approved, edit_payload, edited)

    assert edited["status"] == "PENDING"
    assert edited["approvedBy"] is None
    assert edited["approvedSha256"] is None
    assert edited["approvedAt"] is None


def test_editing_recipient_or_lead_also_wipes_seal():
    old = make_draft()
    approved = {**old, "status": "APPROVED"}
    seal("crm-ui", old, {"status": "APPROVED"}, approved)

    for field, value in [("recipient", "@other_client"), ("leadId", "lead-2"), ("filePath", "leads/other.md")]:
        payload = {field: value}
        edited = {**approved, **payload}
        seal("sync-worker", approved, payload, edited)
        assert edited["status"] == "PENDING"
        assert edited["approvedSha256"] is None


def test_double_click_within_window_keeps_original_timestamp():
    old = make_draft()
    first = {**old, "status": "APPROVED"}
    seal("crm-ui", old, {"status": "APPROVED"}, first)
    first_at = first["approvedAt"]

    second = dict(first)
    seal("crm-ui", first, {"status": "APPROVED"}, second)

    assert second["approvedAt"] == first_at
    assert second["approvedSha256"] == first["approvedSha256"]


def test_reapprove_after_double_click_window_refreshes_timestamp():
    old = make_draft(status="APPROVED")
    old["approvedBy"] = "crm-ui"
    old["approvedSha256"] = fingerprint(old)
    old["approvedAt"] = datetime.now(UTC) - DOUBLE_CLICK - timedelta(seconds=5)

    refreshed = dict(old)
    seal("crm-ui", old, {"status": "APPROVED"}, refreshed)

    assert refreshed["approvedAt"] > old["approvedAt"]


def test_stale_tab_cannot_approve_cancelled_or_sent_draft():
    for status in ("REJECTED", "SENT"):
        old = make_draft(status=status)
        data = {**old, "status": "APPROVED"}
        with pytest.raises(HTTPException) as exc:
            seal("crm-ui", old, {"status": "APPROVED"}, data)
        assert exc.value.status_code == 409


def test_sent_draft_cannot_be_reverted_by_ui():
    old = make_draft(status="SENT")
    data = {**old, "status": "PENDING"}
    with pytest.raises(HTTPException) as exc:
        seal("crm-ui", old, {"status": "PENDING"}, data)
    assert exc.value.status_code == 409


def test_stale_tab_with_old_body_cannot_overwrite_new_approval():
    old = make_draft(status="APPROVED", body="Новый согласованный текст")
    old["approvedBy"] = "crm-ui"
    old["approvedSha256"] = fingerprint(old)
    old["approvedAt"] = datetime.now(UTC)

    stale_payload = {"status": "APPROVED", "body": "Старый текст из утренней вкладки"}
    data = {**old, **stale_payload}

    with pytest.raises(HTTPException) as exc:
        seal("crm-ui", old, stale_payload, data)
    assert exc.value.status_code == 409


def test_check_version_rejects_outdated_timestamp():
    old = make_draft(updatedAt=datetime(2026, 12, 31, 15, 0, tzinfo=UTC))
    stale_expected = "2026-12-31T14:55:00+00:00"

    check_version(old, "2026-12-31T15:00:00+00:00")

    with pytest.raises(HTTPException) as exc:
        check_version(old, stale_expected)
    assert exc.value.status_code == 409


def test_approved_to_sent_keeps_existing_seal():
    old = make_draft()
    approved = {**old, "status": "APPROVED"}
    seal("crm-ui", old, {"status": "APPROVED"}, approved)

    sent_payload = {"status": "SENT"}
    sent = {**approved, **sent_payload}
    seal("sender-worker", approved, sent_payload, sent)

    assert sent["status"] == "SENT"
    assert sent["approvedBy"] == "crm-ui"
    assert sent["approvedSha256"] == approved["approvedSha256"]
    assert sent["approvedAt"] == approved["approvedAt"]
