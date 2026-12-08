"""Free official news feeds; metadata-only, append-only first-observation history.

No arbitrary network URLs, paywall access, article downloads, AI calls or orders.
News is untrusted data, not instructions. An operator review is not a legal license.
"""
import datetime as dt,email.utils,hashlib,json,re,sqlite3,time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener,ProxyHandler,HTTPRedirectHandler,Request
from xml.etree import ElementTree as ET
from market_v8.events import NS,canonical
MAX_XML=1024*1024
MAX_ITEMS=200
MAX_RECORDS=50000
FEEDS={
 "fed":{"url":"https://www.federalreserve.gov/feeds/press_all.xml","host":"www.federalreserve.gov","kind":"official"},
 "sec":{"url":"https://www.sec.gov/news/pressreleases.rss","host":"www.sec.gov","kind":"official"},
 "ecb":{"url":"https://www.ecb.europa.eu/rss/press.html","host":"www.ecb.europa.eu","kind":"official"},
}
TOPICS={
 "monetary_policy":r"\b(interest rates?|monetary policy|federal funds|fomc|rate cut|rate hike)\b",
 "inflation":r"\b(inflation|consumer prices|cpi)\b",
 "crypto_regulation":r"\b(crypto|cryptocurrency|bitcoin|ethereum|digital assets?|stablecoins?|etfs?)\b",
 "security_incident":r"\b(cybersecurity|exploit|hack|breach|stolen)\b",
 "market_disruption":r"\b(suspension|outage|halt|insolvency|bankruptcy)\b",
}
def digest(obj):return hashlib.sha256(canonical(obj)).hexdigest()
def topics(title):return sorted(k for k,v in TOPICS.items() if re.search(v,title,re.I))
def stamp(value):
    if not value:return None
    try:
        try:t=email.utils.parsedate_to_datetime(value)
        except (ValueError,TypeError):t=dt.datetime.fromisoformat(value.replace("Z","+00:00"))
        if t.tzinfo is None:return None
        return int(t.timestamp())*NS+t.microsecond*1000
    except (ValueError,TypeError,OverflowError,OSError):return None
def plain(value,maxlen):
    v=" ".join(value.split())
    if not v or len(v)>maxlen or any(ord(c)<32 for c in v):raise ValueError("Text budget")
    return v
def safe_link(link,source):
    p=urlsplit(link)
    if p.scheme!="https" or p.hostname!=FEEDS[source]["host"] or p.username or p.password or p.port not in (None,443) or len(link)>1024:
        raise ValueError("Feed link must be official HTTPS")
    return p._replace(fragment="").geturl()
def parse(raw,source,observed_ns):
    if source not in FEEDS or type(observed_ns) is not int or not 0<observed_ns<2**63:raise ValueError("Feed identity/time")
    if len(raw)>MAX_XML or b"\x00" in raw or re.search(br"<!\s*(DOCTYPE|ENTITY)\b",raw,re.I):raise ValueError("Unsafe XML")
    # UTF-8 only; reject alternate XML encodings and entity declarations.
    xml=raw.decode("utf-8-sig")
    decl=re.match(r"\s*<\?xml[^?]*encoding\s*=\s*['\"]([^'\"]+)['\"]",xml,re.I)
    if decl and decl[1].lower() not in ("utf-8","utf8"):raise ValueError("Unsupported XML encoding")
    root=ET.fromstring(xml)
    atom="{http://www.w3.org/2005/Atom}"
    if root.tag=="rss":nodes=root.findall("./channel/item");prefix=""
    elif root.tag==atom+"feed":nodes=root.findall(atom+"entry");prefix=atom
    else:raise ValueError("Expected RSS 2.0 or Atom")
    if len(nodes)>MAX_ITEMS:raise ValueError("Feed item budget")
    out=[];seen=set()
    for item in nodes:
        title=plain(item.findtext(prefix+"title") or "",512)
        if prefix:
            link=next((x.get("href","") for x in item.findall(prefix+"link") if x.get("rel","alternate")=="alternate"),"")
            pub=item.findtext(prefix+"published") or item.findtext(prefix+"updated")
            date_kind="published" if item.findtext(prefix+"published") else "updated_only"
        else:
            link=item.findtext("link") or "";pub=item.findtext("pubDate");date_kind="published"
        link=safe_link(link.strip(),source);published=stamp(pub)
        if published is not None and not 0<published<=observed_ns:raise ValueError("Future or invalid publication time")
        body={"source":source,"url":link,"title":title,"reported_ns":str(published) if published else None,"date_kind":date_kind if published else "unknown"}
        article_id=digest({"source":source,"url":link});version_id=digest(body)
        if version_id in seen:continue
        seen.add(version_id)
        out.append({**body,"article_id":article_id,"version_id":version_id,"first_seen_ns":str(observed_ns),"topics":topics(title),"execution_allowed":False})
    return out

class Journal:
    def __init__(self,path):
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        if p.is_symlink():raise ValueError("Unsafe journal path")
        self.db=sqlite3.connect(p,timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA max_page_count=32768")
        self.db.executescript("""CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,article TEXT NOT NULL,seen INTEGER NOT NULL,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS polls(source TEXT PRIMARY KEY,observed INTEGER NOT NULL);""")
        self.db.commit()
    def ingest(self,raw,source,observed):
        rows=parse(raw,source,observed)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prev=self.db.execute("SELECT observed FROM polls WHERE source=?",(source,)).fetchone()
            if prev and observed<prev[0]:raise ValueError("Observation clock regressed")
            before=self.db.total_changes
            n=self.db.execute("SELECT count(*) FROM versions").fetchone()[0]
            for r in rows:
                if self.db.execute("SELECT 1 FROM versions WHERE id=?",(r["version_id"],)).fetchone():continue
                if n>=MAX_RECORDS:raise ValueError("News journal budget")
                self.db.execute("INSERT INTO versions VALUES (?,?,?,?)",(r["version_id"],r["article_id"],observed,canonical(r).decode()));n+=1
            added=self.db.total_changes-before
            self.db.execute("INSERT INTO polls VALUES (?,?) ON CONFLICT(source) DO UPDATE SET observed=excluded.observed",(source,observed))
        return added
    def asof(self,cutoff,limit=30):
        if type(cutoff) is not int or not 0<cutoff<2**63 or type(limit) is not int or not 1<=limit<=100:raise ValueError("Query bounds")
        # For each link, latest version known at that exact observation time.
        rows=self.db.execute("""SELECT body FROM (
            SELECT body,seen,id,row_number() OVER(PARTITION BY article ORDER BY seen DESC,rowid DESC) AS rank
            FROM versions WHERE seen<=?) WHERE rank=1 ORDER BY seen DESC,id LIMIT ?""",(cutoff,limit)).fetchall()
        return [json.loads(r[0]) for r in rows]
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect")
def fetch_official(source,review,user_agent):
    if source not in FEEDS or not isinstance(review,dict) or set(review)!={"source","scope","reviewed","cost_eur","reference"} or review["source"]!=source or review["scope"]!="private_news_metadata_research" or review["reviewed"] is not True or type(review["cost_eur"]) is not int or review["cost_eur"]!=0 or not isinstance(review["reference"],str) or not 1<=len(review["reference"].strip())<=200:
        raise ValueError("Reviewed free official metadata rights required")
    # User's identified contact for fair access; never stored in journal/report.
    if not isinstance(user_agent,str) or not 5<=len(user_agent)<=160 or "@" not in user_agent or "\r" in user_agent or "\n" in user_agent:raise ValueError("Identifiable user agent required")
    opener=build_opener(ProxyHandler({}),NoRedirect())
    req=Request(FEEDS[source]["url"],headers={"User-Agent":user_agent,"Accept":"application/rss+xml, application/atom+xml, application/xml, text/xml, text/html","Accept-Encoding":"identity"})
    with opener.open(req,timeout=10) as r:
        if r.geturl()!=FEEDS[source]["url"] or r.headers.get("Content-Encoding","identity").lower()!="identity":raise ValueError("Unexpected response")
        raw=r.read(MAX_XML+1)
    if len(raw)>MAX_XML:raise ValueError("Feed size")
    return raw,time.time_ns()
def collect_once(journal,source,review,user_agent):
    last=journal.db.execute("SELECT observed FROM polls WHERE source=?",(source,)).fetchone()
    if last and time.time_ns()-last[0]<300*NS:raise ValueError("Minimum 5 minutes between successful polls")
    raw,observed=fetch_official(source,review,user_agent)
    n=journal.ingest(raw,source,observed)
    return {"source":source,"new_versions":n,"observed_ns":str(observed),"paid_data_api":False,"live_orders":False}

def synthetic_feed(title="Fictional monetary policy announcement",date="Tue, 14 Nov 2023 22:13:20 GMT"):
    import xml.sax.saxutils as x
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Fictional test only</title><item><title>'+x.escape(title)+'</title><link>https://www.federalreserve.gov/example-fixture-not-a-real-release</link><pubDate>'+x.escape(date)+'</pubDate></item></channel></rss>').encode()
