# The real network behind the source watch: the public paper index and plain page reads, each paced, under a plain reader name, and only where a site's rules for automated readers allow.
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

READER_TOKEN = "claim-ledger"
READER_NAME = f"{READER_TOKEN}/0.1 (citation verification; respects robots.txt)"
PAPER_INDEX = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
SECONDS_BETWEEN_INDEX_REQUESTS = 1.0
SECONDS_BETWEEN_READS_OF_ONE_SITE = 3.0
SECONDS_BEFORE_GIVING_UP = 25
MOST_BYTES_KEPT = 5_000_000
MOST_HOPS = 5
MOVED = {301, 302, 303, 307, 308}


class NoAutomaticRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *details, **more_details):
        return None


class PublicNetwork:
    def __init__(self):
        self.last_index_request = 0.0
        self.last_read_of_site: dict[str, float] = {}
        self.rules_of_site: dict[str, object] = {}
        self.one_hop_at_a_time = urllib.request.build_opener(NoAutomaticRedirect)

    def ask_paper_index(self, database: str, record_ids: list[str]) -> dict:
        wait = SECONDS_BETWEEN_INDEX_REQUESTS - (time.monotonic() - self.last_index_request)
        if wait > 0:
            time.sleep(wait)
        query = urllib.parse.urlencode({
            "db": database,
            "id": ",".join(record_ids),
            "retmode": "json",
            "version": "2.0",
            "tool": READER_TOKEN,
        })
        request = urllib.request.Request(PAPER_INDEX, data=query.encode(), headers={"User-Agent": READER_NAME})
        with urllib.request.urlopen(request, timeout=60) as answer:
            self.last_index_request = time.monotonic()
            return json.loads(answer.read().decode("utf-8"))

    def read_page(self, address: str) -> dict:
        current = address
        for _ in range(MOST_HOPS):
            rule = self.rule_for(current)
            if rule == "closed":
                return {"closed_at": current}
            if rule == "unreachable":
                return {"status": None, "final_address": current, "error": "the site's rules for automated readers could not be read"}
            self.wait_for_site(current)
            try:
                with self.one_hop_at_a_time.open(self.request_for(current), timeout=SECONDS_BEFORE_GIVING_UP) as answer:
                    return {
                        "status": answer.status,
                        "final_address": current,
                        "content_type": answer.headers.get("Content-Type", ""),
                        "body": answer.read(MOST_BYTES_KEPT),
                    }
            except urllib.error.HTTPError as answer:
                moved_to = answer.headers.get("Location") if answer.code in MOVED else None
                if not moved_to:
                    return {"status": answer.code, "final_address": current}
                current = urllib.parse.urljoin(current, moved_to)
            except Exception as failure:
                return {"status": None, "final_address": current, "error": f"{type(failure).__name__}: {failure}"[:200]}
        return {"status": None, "final_address": current, "error": "moved more than five times"}

    def rule_for(self, address: str) -> str:
        parts = urllib.parse.urlsplit(address)
        site = f"{parts.scheme}://{parts.netloc}"
        if site not in self.rules_of_site:
            self.rules_of_site[site] = self.read_rules_of(site)
        rules = self.rules_of_site[site]
        if isinstance(rules, str):
            return rules
        return "open" if rules.can_fetch(READER_TOKEN, address) else "closed"

    def read_rules_of(self, site: str):
        self.wait_for_site(site)
        try:
            with urllib.request.urlopen(self.request_for(f"{site}/robots.txt"), timeout=SECONDS_BEFORE_GIVING_UP) as answer:
                rules = urllib.robotparser.RobotFileParser()
                rules.parse(answer.read(MOST_BYTES_KEPT).decode("utf-8", "replace").splitlines())
                return rules
        except urllib.error.HTTPError as answer:
            if answer.code in (401, 403):
                return "closed"
            return "open" if 400 <= answer.code < 500 else "unreachable"
        except Exception:
            return "unreachable"

    def wait_for_site(self, address: str) -> None:
        site = urllib.parse.urlsplit(address).netloc.lower()
        wait = SECONDS_BETWEEN_READS_OF_ONE_SITE - (time.monotonic() - self.last_read_of_site.get(site, 0.0))
        if wait > 0:
            time.sleep(wait)
        self.last_read_of_site[site] = time.monotonic()

    def request_for(self, address: str) -> urllib.request.Request:
        return urllib.request.Request(address, headers={"User-Agent": READER_NAME, "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.5"})
