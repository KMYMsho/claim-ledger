# Reads a claims file and lists each web address its claims cite, sorted into indexed papers, central papers and other pages.
from __future__ import annotations

import json
import re
from dataclasses import dataclass

WEB_ADDRESS = re.compile(r"https?://[^\s\"'<>\]\\]+")
INDEXED_PAPER = re.compile(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d+)/?$")
CENTRAL_PAPER = re.compile(r"^https?://(?:pmc\.ncbi\.nlm\.nih\.gov|www\.ncbi\.nlm\.nih\.gov/pmc)/articles/PMC(\d+)/?$", re.IGNORECASE)


@dataclass(frozen=True)
class CitedSource:
    claim_id: str
    address: str
    kind: str
    record_id: str


def cited_sources(claims_text: str) -> list[CitedSource]:
    sources = []
    for line in claims_text.splitlines():
        if not line.strip():
            continue
        claim = json.loads(line)
        addresses = dict.fromkeys(without_trailing_punctuation(found) for found in WEB_ADDRESS.findall(json.dumps(claim)))
        sources.extend(source_of(str(claim.get("id", "")), address) for address in addresses)
    return sources


def without_trailing_punctuation(address: str) -> str:
    while address and (address[-1] in ".,;" or (address[-1] == ")" and address.count(")") > address.count("("))):
        address = address[:-1]
    return address


def source_of(claim_id: str, address: str) -> CitedSource:
    indexed = INDEXED_PAPER.match(address)
    if indexed:
        return CitedSource(claim_id, address, "paper", indexed.group(1))
    central = CENTRAL_PAPER.match(address)
    if central:
        return CitedSource(claim_id, address, "central_paper", central.group(1))
    return CitedSource(claim_id, address, "page", "")
