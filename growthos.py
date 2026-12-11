import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
SNAPSHOT = json.loads((ROOT / "snapshot.json").read_text(encoding="utf-8"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip += 1
    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.skip:
            self.skip -= 1
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

def get_text(url):
    req = Request(url, headers={"User-Agent": "GrowthOS/0.3 (public source verification)", "Accept": "text/html"})
    with build_opener(NoRedirect).open(req, timeout=6) as resp:
        raw = resp.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("Source exceeded size bound")
        parser = TextParser()
        parser.feed(raw.decode(resp.headers.get_content_charset() or "utf-8", errors="replace"))
        return " ".join(" ".join(parser.parts).split()).casefold()

def research(reader=get_text):
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(reader, SNAPSHOT["leadership"])
        b = pool.submit(reader, SNAPSHOT["report"])
        lead, report = a.result(), b.result()
    people = [p for p in SNAPSHOT["people"] if re.search(re.escape(p[0].casefold()) + r"\s+" + re.escape(p[1].casefold()), lead)]
    segments = ("productivity and business processes", "intelligent cloud", "more personal computing")
    if not all(s in report for s in segments) or not people:
        raise ValueError("Sources did not verify the expected fields")
    return {**SNAPSHOT, "people":people, "mode":"Live check of official pages: " + datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC") + ". Unverified titles are omitted."}

from web_research import resolve as resolve_company, evidence as web_evidence
from providers import PROVIDERS, ProviderError

class App(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/api/company-evidence":
            if self.headers.get("Host") != "127.0.0.1:8765" or self.headers.get("Origin") != "http://127.0.0.1:8765":
                return self.send_json(403, {"message":"Local app only."})
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=1024 or self.headers.get_content_type()!="application/json":
                    raise ValueError()
                obj=json.loads(self.rfile.read(size))
                if not isinstance(obj,dict) or not isinstance(obj.get("domain"),str) or not isinstance(obj.get("use_case"),str):
                    raise ValueError()
                answer=web_evidence(obj["domain"],obj["use_case"])
            except (ValueError,TypeError):
                return self.send_json(502, {"message":"Check public search setup and provider access."})
            except OSError:
                return self.send_json(502, {"message":"Search provider could not be reached."})
            return self.send_json(200,answer)

        if self.path == "/api/public-company":
            if self.headers.get("Host") != "127.0.0.1:8765" or self.headers.get("Origin") != "http://127.0.0.1:8765":
                return self.send_json(403, {"message":"Local app only."})
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=1024 or self.headers.get_content_type()!="application/json":
                    raise ValueError()
                obj=json.loads(self.rfile.read(size))
                if not isinstance(obj,dict) or not isinstance(obj.get("query"),str):
                    raise ValueError()
                answer=resolve_company(obj["query"])
            except (OSError,ValueError,TypeError):
                return self.send_json(502, {"message":"Public research could not be completed."})
            return self.send_json(200,answer)

        if self.path != "/api/providers/apollo/people":
            return self.send_json(404, {"message":"Unsupported provider route."})
        if self.headers.get("Host") != "127.0.0.1:8765" or self.headers.get("Origin") != "http://127.0.0.1:8765":
            return self.send_json(403, {"message":"Open GrowthOS at http://127.0.0.1:8765."})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 4096 or self.headers.get_content_type()!="application/json":
                raise ValueError()
            payload=json.loads(self.rfile.read(size))
            if not isinstance(payload,dict) or not isinstance(payload.get("use_case"),str):
                raise ValueError()
            rows=PROVIDERS["apollo"].lookup(payload.get("domain"),payload["use_case"])
            return self.send_json(200, {"records":rows})
        except ProviderError as ex:
            return self.send_json(ex.status, {"message":ex.message})
        except (ValueError,TypeError):
            return self.send_json(400, {"message":"Invalid provider request."})

    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/":
            self.send(200, "text/html; charset=utf-8", (ROOT / "index.html").read_bytes())
        elif u.path == "/api/providers/status":
            if self.headers.get("Host") != "127.0.0.1:8765" or self.headers.get("X-GrowthOS-Local") != "1":
                return self.send_json(403, {"message":"Local app only."})
            return self.send_json(200, {"apollo":"configured" if os.environ.get("APOLLO_API_KEY","").strip() else "not_configured","brave":"configured" if os.environ.get("BRAVE_SEARCH_API_KEY","").strip() else "not_configured"})
        elif u.path == "/api/research" and parse_qs(u.query) == {"domain":["microsoft.com"]}:
            try:
                self.send_json(200, research())
            except (OSError, ValueError) as ex:
                print("Source refresh unavailable:", type(ex).__name__)
                self.send_json(502, {"error":"Official sources could not be verified. Use the labeled snapshot."})
        else:
            self.send_json(404, {"error":"Unsupported pilot route or domain."})
    def send_json(self, status, value):
        self.send(status, "application/json; charset=utf-8", json.dumps(value).encode())
    def send(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    print("Open http://127.0.0.1:8765 in your browser. Ctrl+C stops GrowthOS.", flush=True)
    ThreadingHTTPServer(("127.0.0.1",8765),App).serve_forever()
