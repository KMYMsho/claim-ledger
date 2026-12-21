# Saves a first copy of each cited page with its fingerprints, and lists the pages that could not be read and why.
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

REFUSED = {401, 403, 429, 451}
GONE = {404, 410}
HIDDEN_PARTS = re.compile(rb"<(script|style)\b.*?</\1\s*>", re.IGNORECASE | re.DOTALL)
TAG = re.compile(rb"<[^>]*>")
SPACE = re.compile(rb"\s+")
TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
BROWSER_CHECK_TITLES = (b"checking your browser", b"just a moment", b"access denied", b"attention required", b"recaptcha")
NOT_FOUND_TITLES = (b"not found",)


def save_first_copies(sources, read_page, folder: Path, read_at: str) -> list[dict]:
    claims_by_address: dict[str, list[str]] = {}
    for source in sources:
        if source.kind == "page":
            claims = claims_by_address.setdefault(source.address, [])
            if source.claim_id not in claims:
                claims.append(source.claim_id)
    copies = {
        address: copy_of(address, read_page(address), folder, read_at)
        for address in alternating_between_sites(list(claims_by_address))
    }
    return [dict(copies[address], claims=claims) for address, claims in claims_by_address.items()]


def alternating_between_sites(addresses: list[str]) -> list[str]:
    waiting_by_site: dict[str, list[str]] = {}
    for address in addresses:
        waiting_by_site.setdefault(urlsplit(address).netloc.lower(), []).append(address)
    ordered = []
    while any(waiting_by_site.values()):
        for waiting in waiting_by_site.values():
            if waiting:
                ordered.append(waiting.pop(0))
    return ordered


def copy_of(address: str, read: dict, folder: Path, read_at: str) -> dict:
    content_type = read.get("content_type", "")
    outcome, said_by_page = outcome_of(read)
    row = {
        "address": address,
        "outcome": outcome,
        "status": read.get("status"),
        "final_address": read.get("final_address", ""),
        "content_type": content_type,
        "reason": said_by_page or read.get("closed_at") or read.get("error", ""),
        "bytes": 0,
        "body_sha256": "",
        "text_sha256": "",
        "copy": "",
        "read_at": read_at,
    }
    if row["outcome"] == "saved":
        body = read["body"]
        name = hashlib.sha256(address.encode()).hexdigest()[:16] + extension_for(content_type)
        (folder / "pages").mkdir(parents=True, exist_ok=True)
        (folder / "pages" / name).write_bytes(body)
        row.update(
            bytes=len(body),
            body_sha256=hashlib.sha256(body).hexdigest(),
            text_sha256=hashlib.sha256(visible_text(body)).hexdigest() if "html" in content_type else "",
            copy=f"pages/{name}",
        )
    return row


def outcome_of(read: dict) -> tuple[str, str]:
    if read.get("closed_at"):
        return "closed to readers", ""
    status = read.get("status")
    if status is None:
        return "failed", ""
    if 200 <= status < 300:
        return outcome_of_answered_page(read)
    if status in REFUSED:
        return "refused", ""
    if status in GONE:
        return "gone", ""
    return "failed", ""


def outcome_of_answered_page(read: dict) -> tuple[str, str]:
    titled = TITLE.search(read.get("body", b"")[:100_000]) if "html" in read.get("content_type", "") else None
    title = titled.group(1).lower() if titled else b""
    if any(phrase in title for phrase in BROWSER_CHECK_TITLES):
        return "refused", "the page is a browser check"
    if any(phrase in title for phrase in NOT_FOUND_TITLES):
        return "gone", "the page says it was not found"
    return "saved", ""


def extension_for(content_type: str) -> str:
    if "html" in content_type:
        return ".html"
    if "pdf" in content_type:
        return ".pdf"
    return ".bin"


def visible_text(body: bytes) -> bytes:
    return SPACE.sub(b" ", TAG.sub(b" ", HIDDEN_PARTS.sub(b" ", body))).strip()
