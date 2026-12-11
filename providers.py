import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler

ENDPOINT = "https://api.apollo.io/api/v1/mixed_people/api_search"
TITLES = {
    "patch": ["IT Operations Manager", "Director of IT Operations", "Endpoint Engineering Manager", "Endpoint Engineering Lead"],
    "audit": ["IT Compliance Manager", "Security GRC Manager", "IT Audit Manager", "Director of IT Compliance"],
    "triage": ["Vulnerability Management Lead", "Vulnerability Management Manager", "Security Operations Manager"]
}
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class ProviderError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message

def fetch_apollo(req):
    try:
        with build_opener(NoRedirect).open(req, timeout=10) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ProviderError(502, "Apollo response exceeded the pilot limit.")
        return json.loads(raw)
    except HTTPError as err:
        if err.code in (401, 403):
            raise ProviderError(err.code, "Apollo rejected this key or the account does not have People Search access.") from None
        if err.code == 429:
            raise ProviderError(429, "Apollo rate limit reached. Try again later.") from None
        raise ProviderError(502, "Apollo returned an error. Keep the role-based shortlist.") from None
    except (OSError, ValueError):
        raise ProviderError(502, "Apollo did not return usable data.") from None

class ApolloAdapter:
    def lookup(self, domain, use_case, *, key=None, transport=fetch_apollo):
        if not isinstance(domain,str) or len(domain)>253 or not DOMAIN.fullmatch(domain) or use_case not in TITLES:
            raise ProviderError(400, "Enter a valid company domain and supported pain point.")
        key=key or os.environ.get("APOLLO_API_KEY","").strip()
        if not key:
            raise ProviderError(503, "No Apollo key is configured. Keep using public sources or sample providers.")
        params=[("q_organization_domains_list[]",domain),("page","1"),("per_page","6")]
        params += [("person_titles[]", title) for title in TITLES[use_case]]
        req=Request(ENDPOINT+"?"+urlencode(params), method="POST",headers={
            "Accept":"application/json","Content-Type":"application/json","X-Api-Key":key
        },data=b"{}")
        raw=transport(req)
        if not isinstance(raw,dict) or not isinstance(raw.get("people"),list):
            raise ProviderError(502,"Apollo response did not contain a candidate list.")
        rows=[]; now=datetime.now(timezone.utc).isoformat()
        for p in raw["people"][:6]:
            if not isinstance(p,dict) or not isinstance(p.get("title"),str) or not p["title"].strip():
                continue
            org=p.get("organization")
            org=org if isinstance(org,dict) else {}
            org_domain=org.get("primary_domain") or org.get("domain") or ""
            if isinstance(org_domain,str) and org_domain and org_domain.lower().removeprefix("www.")!=domain:
                continue
            names=[p.get("first_name"),p.get("last_name_obfuscated")]
            name=" ".join(x.strip()[:80] for x in names if isinstance(x,str) and x.strip())
            title=p["title"].strip()[:140]
            company=org.get("name")
            label=company.strip()[:140] if isinstance(company,str) and company.strip() else "not returned"
            rows.append({"source":"Apollo","type":"person","sample":False,"domain":domain,"title":f"{name} · {title}" if name else title,
                "detail":f"Employer shown by Apollo: {label}. Search may match previous employers, and names may be partial. Not evidence of deal ownership.",
                "fetched_at":now})
        return rows

PROVIDERS={"apollo":ApolloAdapter()}
