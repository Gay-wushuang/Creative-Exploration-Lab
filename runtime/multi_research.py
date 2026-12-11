"""CEL-502b: optional two-provider random stimulus session (Wikipedia + Crossref).
Fixed endpoints; no user topic enters either random request. Abstracts are not full text.
This is a bounded pilot catalog, not the complete open-knowledge discovery engine.
"""
import hashlib
import json
import re
import time
from html.parser import HTMLParser
from urllib.parse import urlencode, quote
from urllib.request import Request
from .public_research import (ResearchStore, Wikimedia, MAX_BYTES, SAMPLE_COUNT,
                             rows_from, sample)
from .core import require

CROSSREF = "https://api.crossref.org/works"
DOI = re.compile(r"10\.\d{4,9}/\S{1,200}\Z", re.I)

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)

def crossref_items(response):
    raw = response["raw"]
    require(hashlib.sha256(raw.encode()).hexdigest() == response["sha256"], "Crossref response hash mismatch")
    payload = json.loads(raw)
    require(payload.get("status") == "ok", "Crossref error")
    items = payload["message"]["items"]
    require(isinstance(items, list), "invalid Crossref catalog")
    out, seen = [], set()
    for item in items:
        doi, title, abstract = item.get("DOI"), item.get("title"), item.get("abstract")
        if not isinstance(doi, str) or not DOI.fullmatch(doi) or doi.lower() in seen:
            continue
        if not isinstance(title, list) or not title or not isinstance(title[0], str) or not isinstance(abstract, str):
            continue
        parser = Text()
        parser.feed(abstract)
        plain = " ".join(" ".join(parser.parts).split())
        if len(plain) < 100 or not title[0].strip():
            continue
        seen.add(doi.lower())
        out.append({"doi": doi, "title": title[0], "source": "Crossref",
                    "url": "https://doi.org/" + quote(doi, safe="/"),
                    "abstract": plain[:1200]})
    require(bool(out), "no usable Crossref abstracts")
    return out

class Crossref:
    def __init__(self, contact):
        self.transport = Wikimedia(contact)
    def catalog(self):
        url = CROSSREF + "?" + urlencode({"sample": 6, "filter": "has-abstract:true",
                                           "select": "DOI,title,abstract"})
        req = Request(url, headers={"User-Agent": self.transport.agent, "Accept": "application/json"})
        with self.transport.opener.open(req, timeout=15) as response:
            require(response.status == 200, "Crossref HTTP error")
            raw = response.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "Crossref response too large")
        return {"url": url, "raw": raw.decode("utf-8"), "sha256": hashlib.sha256(raw).hexdigest(),
                "fetched_at": time.time()}

class MultiResearchStore(ResearchStore):
    profile = "multi-v1"
    def __init__(self, db, contact=None, *, test_provider=None, test_crossref=None):
        require((test_provider is None) == (test_crossref is None), "both fixture providers required")
        super().__init__(db, contact, test_provider=test_provider)
        self.crossref = test_crossref if test_crossref is not None else Crossref(contact)

    def serendipity(self, sid):
        def catalog(c, s):
            sources, rows, failures = {}, [], []
            for provider in ("wikipedia", "crossref"):
                try:
                    if provider == "wikipedia":
                        resp = self.provider.get({"list": "random", "rnnamespace": 0,
                            "rnlimit": SAMPLE_COUNT, "rnfilterredir": "nonredirects", "rnminsize": 1000})
                        available = rows_from(resp, "random")
                    else:
                        resp = self.crossref.catalog()
                        available = crossref_items(resp)
                    sources[provider] = {"response": resp, "rows": available}
                    # Only normalized identifiers are given to the sampler, not article text.
                    rows.extend({k: v for k, v in r.items() if k != "abstract"} for r in available)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    failures.append({"provider": provider, "error_type": type(exc).__name__})
            require(len(rows) >= 2, "no sufficient public random catalog")
            return {"sources": sources, "rows": rows, "provider_failures": failures,
                    "freshness": "unknown", "scope": "two fixed public adapters; not uniform global sampling"}
        self._step(sid, "random_catalog", catalog)
        def draw(c, s):
            cat = self._verified_event(c, sid, s["random_catalog"], "random_catalog")
            return sample(cat["rows"], s["seed"])
        self._step(sid, "random_draw", draw)
        def article(c, s):
            cat = self._verified_event(c, sid, s["random_catalog"], "random_catalog")
            picked = self._verified_event(c, sid, s["random_draw"], "random_draw")["sample"][0]["item"]
            if picked["source"] == "English Wikipedia":
                return self._read(picked["page_id"])
            require(picked["source"] == "Crossref", "unknown source")
            source = cat["sources"]["crossref"]
            # Abstract is obtained from the stored actual public API response, not a model claim.
            row = next((x for x in crossref_items(source["response"]) if x["doi"] == picked["doi"]), None)
            require(row is not None, "selected DOI missing")
            return {"response": source["response"], "article": {
                "title": row["title"], "text": row["abstract"], "url": row["url"],
                "doi": row["doi"], "evidence_type": "publisher_metadata_abstract",
                "license": "check original publisher terms; abstract is not full text"}}
        return self._step(sid, "random_extract", article)

    def report(self, sid):
        r = super().report(sid)
        cat = r["events"].get("random_catalog", {})
        r["research_profile"] = self.profile
        r["available_random_providers"] = sorted(cat.get("sources", {}))
        r["provider_failures"] = cat.get("provider_failures", [])
        r["limitations"] = ["two fixed public source adapters, not dynamic multi-domain discovery",
                            "Wikipedia introduction or Crossref abstract, not full article",
                            "no isolated model research, experiment, or production authorization"]
        return r
