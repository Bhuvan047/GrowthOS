"""Public-web connector: sends only company/domain and fixed research queries."""
import json, os, re
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from public_research import hostname, research_org, identify, NoRedirect

URL="https://api.search.brave.com/res/v1/web/search"
DIRECTORIES=("linkedin.com","wikipedia.org","wikidata.org","opencorporates.com","crunchbase.com","bloomberg.com","facebook.com","youtube.com","glassdoor.com","indeed.com","zoominfo.com","apollo.io","maps.google.com","google.com","instagram.com","reddit.com","marketscreener.com","businesswire.com","reuters.com","forbes.com","simplywall.st","yahoo.com","pitchbook.com","dnb.com")
ROLES=r"chief information security officer|chief information officer|chief technology officer|chief compliance officer|head of information security|head of it operations|head of security|chief information and digital officer|head of technology|head of vulnerability management|director of it operations"
NAME=r"[A-Z][a-zA-ZÀ-ÖØ-öø-ÿ’'.-]+(?: +[A-Z][a-zA-ZÀ-ÖØ-öø-ÿ’'.-]+){1,3}"
PEOPLE=[
 re.compile(r"(?P<name>"+NAME+r")\s*[,|–—-]\s*(?P<role>(?i:"+ROLES+r"))\b"),
 re.compile(r"(?P<role>(?i:"+ROLES+r"))\s*[:|–—-]\s*(?P<name>"+NAME+r")")
]
def text(v,limit=340):
 if not isinstance(v,str):return ""
 return " ".join(unescape(re.sub(r"<[^>]+>"," ",v)).split())[:limit]
def norm(v):return re.sub(r"[^a-z0-9]","",v.casefold())
def strict_domain(v):
 if not isinstance(v,str):return ""
 s=v.strip().lower().removeprefix("https://").removeprefix("http://").rstrip("/")
 return hostname(s) if not re.search(r"[/?#@\s:]",s) and "." in s else ""
def owned(h,d):return bool(h and d and (h==d or h.endswith("."+d)))
def safe_url(v):
 if not isinstance(v,str) or len(v)>700:return ""
 try:
  p=urlsplit(v)
  return v if p.scheme=="https" and p.hostname and not(p.username or p.password) else ""
 except ValueError:return ""

def brave(q,key=None):
 key=key or os.getenv("BRAVE_SEARCH_API_KEY","").strip()
 if not key:raise ValueError("Brave Search key missing")
 req=Request(URL+"?"+urlencode({"q":q,"count":9,"search_lang":"en","text_decorations":"false"}),
             headers={"X-Subscription-Token":key,"Accept":"application/json","User-Agent":"GrowthOS/0.8"})
 try:
  with build_opener(NoRedirect).open(req,timeout=9) as r:
   raw=r.read(1_600_001)
  if len(raw)>1_600_000:raise ValueError("Search response too large")
  body=json.loads(raw); rows=body.get("web",{}).get("results",[])
  return [r for r in rows if isinstance(r,dict)] if isinstance(rows,list) else []
 except HTTPError as e:
  raise ValueError("Brave Search denied this request or reached its usage limit.") from None

def resolve(query, search=brave, enabled=None, wiki=research_org):
 q=query.strip()
 if not 2<=len(q)<=100 or any(ord(c)<32 for c in q):raise ValueError("Enter a company name or bare domain.")
 if enabled is None:enabled=bool(os.getenv("BRAVE_SEARCH_API_KEY","").strip())
 if not enabled:return {**wiki(q),"provider":"Wikimedia"}
 domain=strict_domain(q)
 base={"excerpt":"","source":"","domains":[],"domain_source":"","topics":[],"provider":"Brave"}
 if domain:
  return {"provider":"Brave","auto":True,"candidates":[{**base,"company":domain,"domains":[domain]}]}
 cleaned=" ".join(re.sub(r"[^\w\s&.'-]"," ",q,flags=re.UNICODE).split())
 if len(cleaned)<2:raise ValueError("Enter a company name or bare domain.")
 rows=search('"'+cleaned.strip('"')+'" official company website about')
 picks={}
 needle=norm(cleaned)
 short=re.sub(r"\b(incorporated|inc|limited|ltd|plc|company|corporation|insurance|group)\b","",cleaned,flags=re.I)
 short=norm(short)
 for row in rows:
  url=safe_url(row.get("url")); h=hostname(url);title=text(row.get("title"),140)
  if not url or not h or any(owned(h,d) for d in DIRECTORIES):continue
  desc=text(row.get("description")); joined=norm(title+" "+desc); hostbrand=norm(h.split(".")[0])
  if not ((len(short)>=4 and short in joined and (short in hostbrand or hostbrand in short)) or (len(needle)>=3 and needle in joined and hostbrand==needle)):continue
  # Source names may be ambiguous; every name-based result requires a pick.
  if h not in picks:
   picks[h]={**base,"company":cleaned,"domains":[h],"candidate_label":title or h,"excerpt":desc,"source":url}
  if len(picks)>=5:break
 return {"provider":"Brave","auto":False,"candidates":list(picks.values())}
def evidence(domain,use_case,search=brave):
 d=strict_domain(domain)
 if not d:raise ValueError("Enter an eligible company domain.")
 topic={"patch":"patch management endpoint remediation","audit":"security audit compliance governance","triage":"vulnerability management remediation","auto":"cybersecurity technology compliance"}.get(use_case)
 if not topic:raise ValueError("Unsupported research topic.")
 records=[]; people=[];seen=set(); names=set()
 queries=["site:"+d+" "+topic,"site:"+d+" leadership chief information security officer technology compliance"]
 for q in queries:
  for row in search(q):
   url=safe_url(row.get("url"))
   if not url or not owned(hostname(url),d) or url in seen:continue
   title=text(row.get("title"),140); snippet=text(row.get("description"),270)
   if not title or not snippet:continue
   seen.add(url)
   if len(records)<6:records.append({"title":title,"excerpt":snippet,"url":url})
   for pattern in PEOPLE:
    for m in pattern.finditer(title+" | "+snippet):
     name=m.group("name");role=m.group("role")
     if norm(name) in names or re.search(r"\b(about|meet|our|leadership|office|what|former|executive)\b",name,re.I) or re.search(r"\bformer\b",snippet,re.I):continue
     names.add(norm(name))
     if len(people)<4:people.append({"name":name,"title":role,"url":url,"label":"Named in an indexed official-site snippet; verify the source and current title."})
 topics=identify(" ".join(row["title"]+" "+row["excerpt"] for row in records))
 return {"domain":d,"records":records,"people":people,"topics":topics,"checked_at":datetime.now(timezone.utc).isoformat()}
