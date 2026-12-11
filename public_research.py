import json
import re
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

WIKI="https://en.wikipedia.org/w/api.php"
DATA="https://www.wikidata.org/w/api.php"
DOMAIN=re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
ORG=re.compile(r"\b(company|companies|corporation|group|conglomerate|marketplace|retailer|manufacturer|bank|financial institution|cooperative|organization|enterprise)\b",re.I)
NONORG=re.compile(r"may refer to|can refer to|is a list of|is an? .*?\b(actor|politician|athlete|singer|film|album|village|town)\b",re.I)
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None

def get(url,params):
 req=Request(url+"?"+urlencode(params),headers={"User-Agent":"GrowthOS/0.7 (company research prototype; runs from user machine)","Accept":"application/json"})
 with build_opener(NoRedirect).open(req,timeout=5) as r:
  raw=r.read(3_000_001)
  if len(raw)>3_000_000: raise ValueError("Response exceeded prototype size limit")
  return json.loads(raw)

def hostname(x):
 if not isinstance(x,str): return ""
 try:
  h=(urlsplit(x if "://" in x else "https://"+x).hostname or "").lower().removeprefix("www.")
  return h if DOMAIN.fullmatch(h) else ""
 except ValueError: return ""

def match_key(s): return re.sub(r"[^a-z0-9]","",s.casefold())

def research_org(query, transport=get):
 q=query.strip()
 if not 2<=len(q)<=100 or any(ord(c)<32 for c in q): raise ValueError("Enter a company name or domain.")
 supplied=hostname(q) if "." in q and " " not in q else ""
 search=(supplied.split(".")[0] if supplied else q)
 # Never treat a user-supplied URL as a network destination.
 response=transport(WIKI,{"action":"query","format":"json","formatversion":2,"generator":"search","gsrsearch":'"'+search.replace('"',"")+'"',"gsrnamespace":0,"gsrlimit":7,"prop":"extracts|pageprops","exintro":1,"explaintext":1,"exchars":800,"ppprop":"wikibase_item"})
 if "error" in response: raise ValueError("Company search source returned an error.")
 pages=sorted(response.get("query",{}).get("pages",[]),key=lambda p:p.get("index",99))
 candidates=[]
 for p in pages:
  t=p.get("title","")
  ext=" ".join(p.get("extract","").split())
  if not t or "(disambiguation)" in t.lower() or not ORG.search(ext[:450]) or NONORG.search(ext[:180]): continue
  desc=ext[:280].rsplit(" ",1)[0]+"…" if len(ext)>280 else ext
  item=p.get("pageprops",{}).get("wikibase_item","")
  candidates.append({"company":t,"excerpt":desc,"source":"https://en.wikipedia.org/wiki/"+quote(t.replace(" ","_"),safe=""),"qid":item if re.fullmatch(r"Q[1-9][0-9]{0,11}",item) else "","topics":identify(ext)})
  if len(candidates)==5: break
 ids=[r["qid"] for r in candidates if r["qid"]]
 entities={}
 if ids:
  try: entities=transport(DATA,{"action":"wbgetentities","format":"json","ids":"|".join(ids),"props":"claims"}).get("entities",{})
  except (OSError,ValueError): pass
 for r in candidates:
  ent=entities.get(r["qid"],{})
  vals=[a.get("mainsnak",{}).get("datavalue",{}).get("value","") for a in ent.get("claims",{}).get("P856",[]) if a.get("rank")!="deprecated"]
  domains=list(dict.fromkeys(d for v in vals if (d:=hostname(v))))
  r["domains"]=domains[:4]
  r["domain_source"]="https://www.wikidata.org/wiki/"+r["qid"] if domains else ""
 if supplied:
  exact=[r for r in candidates if supplied in r["domains"]]
  return {"candidates":exact,"auto":len(exact)==1}
 exact=[r for r in candidates if match_key(r["company"])==match_key(q)]
 # Even an exact title is not enough if another company was also found.
 return {"candidates":candidates,"auto":len(candidates)==1 and len(exact)==1}

def identify(text):
 # Public context can suggest a discovery topic, never a pain assertion.
 matchers=[("patch",r"\b(patch management|endpoint management)\b"),("audit",r"\b(audit evidence|regulatory compliance|compliance management|information security governance)\b"),("triage",r"\b(vulnerability management|vulnerability remediation)\b")]
 out=[]
 for key,rx in matchers:
  m=re.search(rx,text,re.I)
  if m: out.append({"key":key,"phrase":m.group(0)})
 return out
