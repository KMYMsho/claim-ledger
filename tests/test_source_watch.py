# Tests the source watch through its command line, with the network replaced by invented answers in the index's real shape.
import json
import tempfile
import unittest
from pathlib import Path

from claim_ledger.__main__ import main


def paper(uid, kinds=("Journal Article",), references=()):
    return {
        "uid": uid,
        "title": f"Invented paper {uid}",
        "source": "Invented Journal",
        "pubdate": "2001 Jan",
        "pubtype": list(kinds),
        "references": [
            {"refsource": where, "reftype": kind, "pmid": int(notice_paper), "note": ""}
            for kind, where, notice_paper in references
        ],
    }


class InventedNetwork:
    def __init__(self, papers=(), central=None, pages=None, closed_to_readers=()):
        self.papers = {entry["uid"]: entry for entry in papers}
        self.central = central or {}
        self.pages = pages or {}
        self.closed_to_readers = set(closed_to_readers)
        self.index_requests = []
        self.page_requests = []

    def read_page(self, address):
        self.page_requests.append(address)
        if address in self.closed_to_readers:
            return {"closed_at": address}
        if address in self.pages:
            status, content_type, body = self.pages[address]
            return {"status": status, "final_address": address, "content_type": content_type, "body": body}
        return {"status": None, "error": "invented failure"}

    def ask_paper_index(self, database, record_ids):
        self.index_requests.append((database, list(record_ids)))
        result = {"uids": []}
        for record_id in record_ids:
            if database == "pmc" and record_id in self.central:
                result["uids"].append(record_id)
                result[record_id] = {"uid": record_id, "articleids": [{"idtype": "pmid", "value": self.central[record_id]}]}
            elif database == "pubmed" and record_id in self.papers:
                result["uids"].append(record_id)
                result[record_id] = self.papers[record_id]
            else:
                result["uids"].append(record_id)
                result[record_id] = {"uid": record_id, "error": "cannot get document summary"}
        return {"result": result}


class SourceWatchCommand(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def run_command(self, command, claims, network):
        claims_file = self.folder / "claims.jsonl"
        claims_file.write_text("".join(json.dumps(claim) + "\n" for claim in claims))
        out_folder = self.folder / "out"
        main([command, str(claims_file), str(out_folder)], network=network, report=lambda line: None)
        return out_folder

    def paper_standing(self, claims, network):
        out_folder = self.run_command("notices", claims, network)
        rows = [json.loads(line) for line in (out_folder / "paper-standing.jsonl").read_text().splitlines()]
        return {row["paper"]: row for row in rows}

    def page_copies(self, claims, network):
        out_folder = self.run_command("copies", claims, network)
        rows = [json.loads(line) for line in (out_folder / "page-copies.jsonl").read_text().splitlines()]
        return {row["address"]: row for row in rows}, out_folder

    def test_a_claim_citing_a_retracted_paper_is_listed_as_retracted(self):
        network = InventedNetwork(papers=[paper(
            "1001",
            kinds=("Journal Article", "Retracted Publication"),
            references=[("Retraction in", "Invented Journal. 2010;1:1.", "2002"), ("Comment in", "Other Journal. 2002;3:4.", "2003")],
        )])
        claims = [{"id": "HC001", "claim": "an invented claim", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1001/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1001"]["standing"], "retracted")
        self.assertEqual(standing["1001"]["claims"], ["HC001"])
        self.assertEqual(standing["1001"]["notices"], [{"kind": "Retraction in", "where": "Invented Journal. 2010;1:1.", "notice_paper": "2002"}])

    def test_a_paper_with_only_comments_is_clear(self):
        network = InventedNetwork(papers=[paper("1002", references=[("Comment in", "Other Journal. 2002;3:4.", "2003")])])
        claims = [{"id": "HC002", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1002/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1002"]["standing"], "clear")
        self.assertEqual(standing["1002"]["notices"], [])

    def test_a_paper_with_an_erratum_is_listed_as_corrected(self):
        network = InventedNetwork(papers=[paper("1003", references=[("Erratum in", "Invented Journal. 2005;2:9.", "2004")])])
        claims = [{"id": "HC003", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1003/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1003"]["standing"], "corrected")
        self.assertEqual(standing["1003"]["notices"], [{"kind": "Erratum in", "where": "Invented Journal. 2005;2:9.", "notice_paper": "2004"}])

    def test_an_expression_of_concern_outranks_a_correction(self):
        network = InventedNetwork(papers=[paper("1004", references=[
            ("Erratum in", "Invented Journal. 2005;2:9.", "2004"),
            ("Expression of concern in", "Invented Journal. 2011;8:1.", "2005"),
        ])])
        claims = [{"id": "HC004", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1004/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1004"]["standing"], "concern")
        self.assertEqual([notice["kind"] for notice in standing["1004"]["notices"]], ["Erratum in", "Expression of concern in"])

    def test_a_central_paper_address_is_checked_under_its_index_number(self):
        network = InventedNetwork(
            papers=[paper("1005", kinds=("Journal Article", "Retracted Publication"))],
            central={"777": "1005"},
        )
        claims = [{"id": "HC005", "sources": ["https://pmc.ncbi.nlm.nih.gov/articles/PMC777/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1005"]["standing"], "retracted")
        self.assertEqual(standing["1005"]["claims"], ["HC005"])
        self.assertEqual(standing["1005"]["addresses"], ["https://pmc.ncbi.nlm.nih.gov/articles/PMC777/"])

    def test_a_paper_the_index_does_not_know_is_listed_as_not_found(self):
        network = InventedNetwork()
        claims = [{"id": "HC006", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1006/", "https://pmc.ncbi.nlm.nih.gov/articles/PMC888/"]}]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1006"]["standing"], "not found")
        self.assertEqual(standing["PMC888"]["standing"], "not found")

    def test_two_claims_citing_one_paper_are_listed_together_and_asked_once(self):
        network = InventedNetwork(papers=[paper("1007")])
        claims = [
            {"id": "HC007", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1007/"]},
            {"id": "HC008", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1007"]},
        ]

        standing = self.paper_standing(claims, network)

        self.assertEqual(standing["1007"]["claims"], ["HC007", "HC008"])
        self.assertEqual(network.index_requests, [("pubmed", ["1007"])])

    def test_many_papers_are_asked_in_batches_of_150(self):
        numbers = [str(5000 + offset) for offset in range(301)]
        network = InventedNetwork(papers=[paper(number) for number in numbers])
        claims = [{"id": f"HC{number}", "sources": [f"https://pubmed.ncbi.nlm.nih.gov/{number}/"]} for number in numbers]

        standing = self.paper_standing(claims, network)

        self.assertEqual(len(standing), 301)
        self.assertEqual([len(record_ids) for _, record_ids in network.index_requests], [150, 150, 1])

    def test_the_summary_counts_each_standing_and_every_reference_kind_seen(self):
        network = InventedNetwork(papers=[
            paper("1008", kinds=("Journal Article", "Retracted Publication"), references=[("Retraction in", "Invented Journal. 2010;1:1.", "2002")]),
            paper("1009", references=[("Comment in", "Other Journal. 2002;3:4.", "2003"), ("Unheard-of kind", "Other Journal. 2003;1:2.", "2006")]),
        ])
        claims = [{"id": "HC009", "sources": ["https://pubmed.ncbi.nlm.nih.gov/1008/", "https://pubmed.ncbi.nlm.nih.gov/1009/", "https://example.org/a-page"]}]

        out_folder = self.run_command("notices", claims, network)
        summary = json.loads((out_folder / "paper-summary.json").read_text())

        self.assertEqual(summary["papers"], 2)
        self.assertEqual(summary["standing"], {"retracted": 1, "clear": 1})
        self.assertEqual(summary["reference_kinds"], {"Retraction in": 1, "Comment in": 1, "Unheard-of kind": 1})

    def test_a_readable_page_is_saved_with_its_fingerprint(self):
        body = b"<html><body><p>Invented page</p></body></html>"
        network = InventedNetwork(pages={"https://example.org/a": (200, "text/html; charset=utf-8", body)})
        claims = [{"id": "HC010", "sources": ["https://example.org/a", "https://pubmed.ncbi.nlm.nih.gov/1001/"]}]

        copies, out_folder = self.page_copies(claims, network)

        self.assertEqual(list(copies), ["https://example.org/a"])
        saved = copies["https://example.org/a"]
        self.assertEqual(saved["outcome"], "saved")
        self.assertEqual(saved["claims"], ["HC010"])
        self.assertEqual(saved["body_sha256"], "278c7faf3847c9e3e41a5dcd2b944bd155be28e3ad1ae1b54525eb57f0b6320e")
        self.assertEqual((out_folder / saved["copy"]).read_bytes(), body)

    def test_pages_differing_only_in_markup_share_a_text_fingerprint(self):
        network = InventedNetwork(pages={
            "https://example.org/a": (200, "text/html", b"<html><body><p>Same  words</p><script>var a = 1;</script></body></html>"),
            "https://example.org/b": (200, "text/html", b"<html><body><div class='new'>Same words</div></body></html>"),
            "https://example.org/c": (200, "text/html", b"<html><body><p>Other words</p></body></html>"),
        })
        claims = [{"id": "HC011", "sources": ["https://example.org/a", "https://example.org/b", "https://example.org/c"]}]

        copies, _ = self.page_copies(claims, network)

        self.assertEqual(copies["https://example.org/a"]["text_sha256"], copies["https://example.org/b"]["text_sha256"])
        self.assertNotEqual(copies["https://example.org/a"]["body_sha256"], copies["https://example.org/b"]["body_sha256"])
        self.assertNotEqual(copies["https://example.org/a"]["text_sha256"], copies["https://example.org/c"]["text_sha256"])

    def test_pages_that_cannot_be_read_are_listed_by_reason_and_leave_no_copy(self):
        network = InventedNetwork(
            pages={
                "https://example.org/refused": (403, "text/html", b"no"),
                "https://example.org/gone": (404, "text/html", b"no"),
                "https://example.org/broken": (503, "text/html", b"no"),
            },
            closed_to_readers=["https://example.org/closed"],
        )
        claims = [{"id": "HC012", "sources": [
            "https://example.org/refused", "https://example.org/gone", "https://example.org/broken",
            "https://example.org/closed", "https://example.org/unreachable",
        ]}]

        copies, out_folder = self.page_copies(claims, network)

        self.assertEqual({address.rsplit("/", 1)[1]: row["outcome"] for address, row in copies.items()}, {
            "refused": "refused", "gone": "gone", "broken": "failed", "closed": "closed to readers", "unreachable": "failed",
        })
        self.assertEqual([row["copy"] for row in copies.values()], ["", "", "", "", ""])
        summary = json.loads((out_folder / "page-summary.json").read_text())
        self.assertEqual(summary["outcome"], {"refused": 1, "gone": 1, "failed": 2, "closed to readers": 1})

    def test_reads_alternate_between_sites(self):
        addresses = ["https://one.example/1", "https://one.example/2", "https://one.example/3", "https://two.example/1", "https://two.example/2"]
        network = InventedNetwork(pages={address: (200, "text/html", b"<p>x</p>") for address in addresses})
        claims = [{"id": "HC013", "sources": addresses}]

        self.page_copies(claims, network)

        self.assertEqual(network.page_requests, [
            "https://one.example/1", "https://two.example/1", "https://one.example/2", "https://two.example/2", "https://one.example/3",
        ])

    def test_an_address_with_brackets_inside_it_is_kept_whole(self):
        whole = "https://doi.org/10.1016/0000-0000(95)00001-2"
        network = InventedNetwork(pages={whole: (200, "text/html", b"<p>x</p>"), "https://example.org/in-prose": (200, "text/html", b"<p>y</p>")})
        claims = [{"id": "HC014", "sources": [whole], "detail": "As the page says (https://example.org/in-prose)."}]

        copies, _ = self.page_copies(claims, network)

        self.assertEqual(sorted(copies), ["https://doi.org/10.1016/0000-0000(95)00001-2", "https://example.org/in-prose"])

    def test_a_page_that_answers_with_a_browser_check_is_listed_as_refused(self):
        check = b"<html><head><title>Checking your browser - reCAPTCHA</title></head><body></body></html>"
        network = InventedNetwork(pages={"https://example.org/checked": (200, "text/html", check)})
        claims = [{"id": "HC015", "sources": ["https://example.org/checked"]}]

        copies, _ = self.page_copies(claims, network)

        self.assertEqual(copies["https://example.org/checked"]["outcome"], "refused")
        self.assertEqual(copies["https://example.org/checked"]["reason"], "the page is a browser check")
        self.assertEqual(copies["https://example.org/checked"]["copy"], "")

    def test_a_page_that_says_it_was_not_found_is_listed_as_gone(self):
        apology = b"<html><head><title>Document Not Found</title></head><body><p>Sorry.</p></body></html>"
        network = InventedNetwork(pages={"https://example.org/missing": (200, "text/html", apology)})
        claims = [{"id": "HC016", "sources": ["https://example.org/missing"]}]

        copies, _ = self.page_copies(claims, network)

        self.assertEqual(copies["https://example.org/missing"]["outcome"], "gone")
        self.assertEqual(copies["https://example.org/missing"]["reason"], "the page says it was not found")
        self.assertEqual(copies["https://example.org/missing"]["copy"], "")


if __name__ == "__main__":
    unittest.main()
