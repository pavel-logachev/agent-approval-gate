"""What exactly a human reviewer has agreed to send. Only the browser UI can sign it, no agent and no sync."""

import hashlib
from datetime import timedelta

from fastapi import HTTPException
from pydantic import TypeAdapter

from .schema import OptionalTime, now

SEAL = ("approvedBy", "approvedSha256", "approvedAt")
# The words, the messenger and the person, plus the deal and the file the sender finds the person by.
SIGNED = ("channel", "recipient", "body", "leadId", "filePath")
KEPT = (("APPROVED", "APPROVED"), ("APPROVED", "SENT"), ("SENT", "SENT"))
# A second click or a repeated request must not look like a second consent.
DOUBLE_CLICK = timedelta(minutes=10)
HANDLED = "Черновик уже обработан, обновите страницу"
VERSION = TypeAdapter(OptionalTime)


def fingerprint(draft):
    text = f"{draft['channel']}\n{draft['recipient'] or ''}\n{draft['body']}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_version(old, expected, detail=HANDLED):
    """Approving and cancelling can leave the same text and status, but never the same version."""
    if VERSION.validate_python(expected) != VERSION.validate_python(old["updatedAt"]):
        raise HTTPException(409, detail)


def check_move(actor, old, asked, changed):
    """A page opened long ago must not bring a decided draft back to life: the client would get it twice."""
    was = old["status"]
    if asked == "APPROVED" and was not in ("PENDING", "APPROVED"):
        raise HTTPException(409, HANDLED)
    if actor != "crm-ui" or asked is None:
        return
    # What has gone to the client is a fact, no button takes it back.
    unsent = was == "SENT" and asked != "SENT"
    # The page shows a text that has been replaced, and the reviewer has already agreed to the new one.
    outdated = asked == was == "APPROVED" and changed and old["approvedSha256"] == fingerprint(old)
    if unsent or outdated:
        raise HTTPException(409, HANDLED)


def seal(actor, old, payload, data):
    """Set or lift the consent on a validated draft. The caller has already cut SEAL out of the payload."""
    changed = bool(old) and any(data[k] != old[k] for k in SIGNED)
    if old:
        check_move(actor, old, payload.get("status"), changed)
    if payload.get("status") == "APPROVED" and actor == "crm-ui":
        mark, stamp = fingerprint(data), now()
        repeated = (
            old
            and not changed
            and (old["status"], old["approvedSha256"]) == ("APPROVED", mark)
            and old["approvedAt"] > stamp - DOUBLE_CLICK
        )
        if not repeated:
            data.update(approvedBy=actor, approvedSha256=mark, approvedAt=stamp)
        return
    if changed and old["status"] == "APPROVED" and "status" not in payload:
        # The reviewer has agreed to another text or another person.
        data["status"] = "PENDING"
    if not old or changed or (old["status"], data["status"]) not in KEPT:
        data.update(dict.fromkeys(SEAL))
