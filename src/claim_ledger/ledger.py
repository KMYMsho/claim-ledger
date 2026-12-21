"""Bi-temporal SHA-256 snapshot hashing, verbatim quote verification, and deterministic drift detection."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ClaimRecord:
    claim_id: str
    statement: str
    source_uri: str
    exact_quote: str
    valid_from: str
    captured_at: str
    snapshot_sha256: str


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def verify_claim_against_snapshot(record: ClaimRecord, current_text: str) -> dict[str, Any]:
    current_hash = sha256_text(current_text)
    hash_match = current_hash == record.snapshot_sha256
    exact_match = record.exact_quote in current_text
    norm_match = normalize_whitespace(record.exact_quote) in normalize_whitespace(current_text)

    if hash_match and exact_match:
        status = "HELD_UNCHANGED"
    elif exact_match:
        status = "HELD_SOURCE_CHANGED"
    elif norm_match:
        status = "HELD_WHITESPACE_DRIFT"
    else:
        status = "QUOTE_DRIFT_DETECTED"

    return {
        "claim_id": record.claim_id,
        "status": status,
        "hash_match": hash_match,
        "exact_quote_found": exact_match,
        "normalized_quote_found": norm_match,
        "expected_sha256": record.snapshot_sha256,
        "observed_sha256": current_hash,
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def verify_ledger_file(ledger_path: Path, snapshot_path: Path) -> list[dict[str, Any]]:
    snap_text = snapshot_path.read_text(encoding="utf-8")
    results: list[dict[str, Any]] = []
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = ClaimRecord(**json.loads(line))
        results.append(verify_claim_against_snapshot(record, snap_text))
    return results


def run_self_test() -> dict[str, Any]:
    snap_v1 = (
        "Municipal Budget Notice 2026-12-01. Total general fund appropriation is $4,250,000. "
        "Public hearing scheduled for 2027-01-15."
    )
    snap_v2_same_quote = snap_v1 + " Addendum posted 2026-12-10."
    snap_v3_whitespace = (
        "Municipal Budget Notice 2026-12-01. Total  general   fund\nappropriation is $4,250,000."
    )
    snap_v4_drifted = (
        "Municipal Budget Notice 2026-12-15. Total general fund appropriation is $4,400,000. "
        "Public hearing scheduled for 2027-01-15."
    )

    rec = ClaimRecord(
        claim_id="PUB-001",
        statement="General fund appropriation is $4,250,000.",
        source_uri="synthetic://municipal-budget-2026-12-01",
        exact_quote="Total general fund appropriation is $4,250,000.",
        valid_from="2026-12-01",
        captured_at="2026-12-16T00:00:00Z",
        snapshot_sha256=sha256_text(snap_v1),
    )

    r1 = verify_claim_against_snapshot(rec, snap_v1)
    r2 = verify_claim_against_snapshot(rec, snap_v2_same_quote)
    r3 = verify_claim_against_snapshot(rec, snap_v3_whitespace)
    r4 = verify_claim_against_snapshot(rec, snap_v4_drifted)

    assert r1["status"] == "HELD_UNCHANGED", r1
    assert r2["status"] == "HELD_SOURCE_CHANGED", r2
    assert r3["status"] == "HELD_WHITESPACE_DRIFT", r3
    assert r4["status"] == "QUOTE_DRIFT_DETECTED", r4

    return {"self_test": "PASSED", "record": asdict(rec), "checks": [r1, r2, r3, r4]}
