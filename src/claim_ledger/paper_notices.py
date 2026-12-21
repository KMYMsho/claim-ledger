# Asks the public paper index which cited papers carry a retraction, concern, correction or update notice, and says which claims cite them.
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

BATCH = 150
RETRACTED_KIND = "Retracted Publication"
STANDING_BY_NOTICE = {
    "Retraction in": "retracted",
    "Expression of concern in": "concern",
    "Erratum in": "corrected",
    "Corrected and republished in": "corrected",
    "Update in": "updated",
    "Republished in": "updated",
}
GRAVEST_FIRST = ["retracted", "concern", "corrected", "updated"]


@dataclass
class PaperCheck:
    rows: list[dict] = field(default_factory=list)
    reference_kinds: Counter = field(default_factory=Counter)


@dataclass
class Citation:
    claims: list[str] = field(default_factory=list)
    addresses: list[str] = field(default_factory=list)

    def add(self, source) -> None:
        if source.claim_id not in self.claims:
            self.claims.append(source.claim_id)
        if source.address not in self.addresses:
            self.addresses.append(source.address)


def check_papers(sources, ask_paper_index) -> PaperCheck:
    index_number_of = index_numbers_of_central_papers(sources, ask_paper_index)
    cited: dict[str, Citation] = {}
    unknown_to_index: set[str] = set()
    for source in sources:
        if source.kind == "paper":
            paper = source.record_id
        elif source.kind == "central_paper":
            paper = index_number_of.get(source.record_id, "")
            if not paper:
                paper = f"PMC{source.record_id}"
                unknown_to_index.add(paper)
        else:
            continue
        cited.setdefault(paper, Citation()).add(source)
    records = records_from_index("pubmed", [paper for paper in cited if paper not in unknown_to_index], ask_paper_index)
    check = PaperCheck()
    for paper, citation in cited.items():
        record = records.get(paper, {})
        check.reference_kinds.update(reference.get("reftype", "") for reference in record.get("references", []))
        check.rows.append(standing_of(paper, record, citation))
    return check


def index_numbers_of_central_papers(sources, ask_paper_index) -> dict[str, str]:
    central = list(dict.fromkeys(source.record_id for source in sources if source.kind == "central_paper"))
    index_number_of = {}
    for central_number, record in records_from_index("pmc", central, ask_paper_index).items():
        for article_id in record.get("articleids", []):
            if article_id.get("idtype") == "pmid" and str(article_id.get("value", "")).isdigit():
                index_number_of[central_number] = str(article_id["value"])
    return index_number_of


def records_from_index(database: str, record_ids: list[str], ask_paper_index) -> dict[str, dict]:
    records = {}
    for start in range(0, len(record_ids), BATCH):
        answer = ask_paper_index(database, record_ids[start:start + BATCH]).get("result", {})
        for record_id in answer.get("uids", []):
            if "error" not in answer.get(record_id, {"error": "missing"}):
                records[record_id] = answer[record_id]
    return records


def standing_of(paper: str, record: dict, citation: Citation) -> dict:
    notices = [
        {"kind": reference["reftype"], "where": reference.get("refsource", ""), "notice_paper": str(reference.get("pmid", ""))}
        for reference in record.get("references", [])
        if reference.get("reftype") in STANDING_BY_NOTICE
    ]
    found = {STANDING_BY_NOTICE[notice["kind"]] for notice in notices}
    if RETRACTED_KIND in record.get("pubtype", []):
        found.add("retracted")
    if not record:
        standing = "not found"
    else:
        standing = next((grade for grade in GRAVEST_FIRST if grade in found), "clear")
    return {
        "paper": paper,
        "standing": standing,
        "title": record.get("title", ""),
        "journal": record.get("source", ""),
        "published": record.get("pubdate", ""),
        "claims": citation.claims,
        "addresses": citation.addresses,
        "notices": notices,
    }
