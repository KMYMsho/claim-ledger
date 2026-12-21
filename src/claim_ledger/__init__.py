"""Zero-dependency deterministic claim verification and scholarly source-rot watcher."""
from __future__ import annotations

from claim_ledger.cited_sources import CitedSource, cited_sources
from claim_ledger.ledger import (
    ClaimRecord,
    normalize_whitespace,
    sha256_text,
    verify_claim_against_snapshot,
    verify_ledger_file,
)
from claim_ledger.network import PublicNetwork
from claim_ledger.page_copies import save_first_copies
from claim_ledger.paper_notices import PaperCheck, check_papers

__all__ = [
    "ClaimRecord",
    "CitedSource",
    "PaperCheck",
    "PublicNetwork",
    "sha256_text",
    "normalize_whitespace",
    "verify_claim_against_snapshot",
    "verify_ledger_file",
    "cited_sources",
    "check_papers",
    "save_first_copies",
    "__version__",
]
__version__ = "0.1.0"
