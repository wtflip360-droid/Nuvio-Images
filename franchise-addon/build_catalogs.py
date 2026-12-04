"""Generate catalog-only Stremio snapshots from public lists and curated seeds.
Original IMDb identifiers; no playback, credentials, or user data."""
import concurrent.futures, datetime as dt, json, re, time, unicodedata, urllib.parse
from pathlib import Path
import requests
from bs4 import BeautifulSoup
ROOT=Path(__file__).parent
cfg=json.loads((ROOT/"rules.json").read_text())
TODAY=dt.date.today()
BASE="https://v3-cinemeta.strem.io"
HEAD={"User-Agent":"NuvioPersonalCatalog/1.0 (https://github.com/wtflip360-droid/Nuvio-Images)"}
def get(url,as_json=False):
    for n in range(3):
        try:
            r=requests.get(url,headers=HEAD,timeout=20)
            r.raise_for_status()
            return r.json() if as_json else r.text
        except (requests.RequestException,ValueError):
            if n==2: raise
            time.sleep(1.5*(n+1))
def norm(s): return re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower())
def year(m):
    if m.get("canonicalYear"):return int(m["canonicalYear"])
    v=str(m.get("releaseInfo") or m.get("year") or m.get("released") or "")
    x=re.search(r"(?:18|19|20)\d{2}",v)
    return int(x[0]) if x else 0
def released(m):
    y=year(m)
    if not y or y>TODAY.year: return False
    date=m.get("released")
    if isinstance(date,str) and re.match(r"\d{4}-\d\d-\d\d",date):
        try:return dt.date.fromisoformat(date[:10])<=TODAY
        except ValueError:pass
    if y<TODAY.year: return True
    # For current-year series require an already released first episode, or an explicit release date.
    if m.get("type")=="series":
        return any(isinstance(v.get("released"),str) and v["released"][:10]<=TODAY.isoformat() for v in m.get("videos",[]) if isinstance(v,dict))
    return False
def meta(kind,ident):
    try:
        m=get(f"{BASE}/meta/{kind}/{ident}.json",True).get("meta") or {}
        if m.get("id")==ident and m.get("type",kind)==kind and m.get("name"):
            m["type"]=kind
            return m
    except Exception as e: print("METADATA UNAVAILABLE",kind,ident,str(e)[:100],flush=True)
    return None
def search(kind,title):
    try:
        return get(f"{BASE}/catalog/{kind}/top/search="+urllib.parse.quote(title,safe="")+".json",True).get("metas",[])
    except Exception as e: print("SEARCH UNAVAILABLE",title,str(e)[:100],flush=True); return []
def seed_match(seed,kind):
    parts=seed.split("|")
    ident=parts.pop(0) if re.fullmatch(r"tt\d+",parts[0]) else None
    title=parts[0]; y=int(parts[1]); kind=parts[2] if len(parts)>2 else kind
    if ident:
        m=meta(kind,ident)
        if m:
            # Explicit curated IDs are authoritative; keep original release year rather than dubbed release dates.
            m["canonicalYear"]=y
            m["canonicalName"]=title
        return m
    candidates=search(kind,title)
    exact=[m for m in candidates if norm(m.get("name",""))==norm(title) and abs(year(m)-y)<=1]
    if not exact:
        # Search results may use a localized title; only accept a near-exact normalized title and same year.
        q=norm(title)
        exact=[m for m in candidates if year(m)==y and len(q)>10 and (q in norm(m.get("name","")) or norm(m.get("name","")) in q and len(norm(m.get("name","")))>10)]
    if len({m.get("id") for m in exact})!=1:return None
    m=meta(kind,exact[0]["id"])
    if m:
        m["canonicalYear"]=y
        m["canonicalName"]=title
    return m
def upstream(url):
    ids=set()
    for p in range(8):
        page=url+("&" if "?" in url else "?")+f"q_current_page={p}&sort=usort&sortorder=asc"
        soup=BeautifulSoup(get(page),"html.parser")
        cards=soup.select(".card[data-mediatype]")
        batch=set()
        for c in cards:
            kind={"movie":"movie","show":"series"}.get(c.get("data-mediatype"))
            a=c.select_one('a[href*="imdb.com/title/"]')
            match=re.search(r"tt\d+",a["href"]) if a else None
            if kind and match:batch.add((kind,match[0]))
        new=batch-ids
        if not new:break
        ids.update(new)
        if len(cards)<20:break
        time.sleep(.3)
    if not ids:raise ValueError("No IMDb cards")
    return ids
def preview(m):
    return {"id":m["id"],"type":m["type"],"name":m.get("canonicalName") or m["name"],"releaseInfo":str(year(m)),"poster":m.get("poster") or f"https://images.metahub.space/poster/medium/{m['id']}/img","posterShape":"poster"}
def allow(m,r,seed=False):
    if not m or not released(m):return False
    if not r.get("mixed") and m["type"]!=r["type"]:return False
    if m["id"] in r.get("excludeIds",[]):return False
    if r.get("earliest") and year(m)<r["earliest"]:return False
    name=m.get("name","")
    if not seed and r.get("pattern") and not re.search(r["pattern"],name,re.I):return False
    if not seed and r.get("exclude") and re.search(r["exclude"],name,re.I):return False
    genres={str(g).lower() for g in m.get("genres",[])}
    if seed and r.get("requireSeedGenre") and r["requireSeedGenre"].lower() not in genres:return False
    if not seed and r.get("genres") and not genres.intersection(g.lower() for g in r["genres"]):return False
    if not seed and genres.intersection(g.lower() for g in r.get("excludeGenres",[])):return False
    if not seed and r.get("minRuntime"):
        x=re.search(r"\d+",str(m.get("runtime","")))
        if not x or int(x[0])<r["minRuntime"]:return False
    return True
def put(path,v):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
# Resolve each source only once; cache metadata across all overlapping rows.
sources=sorted({u for r in cfg["rows"] for u in r["sources"]})
up={};errors=[]
for url in sources:
    try:up[url]=upstream(url);print("SOURCE",url,len(up[url]),flush=True)
    except Exception as e: errors.append({"source":url,"error":str(e)[:200]});up[url]=set()
seed_keys=list(dict.fromkeys((r["type"],s) for r in cfg["rows"] for s in r["seed"]))
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    seeds=dict(zip(seed_keys,pool.map(lambda v:seed_match(v[1],v[0]),seed_keys)))
ids=set().union(*up.values()) if up else set()
queries=sorted({(kind,q) for r in cfg["rows"] for q in r.get("search",[]) for kind in (["movie","series"] if r.get("mixed") else [r["type"]])})
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    sr=dict(zip(queries,pool.map(lambda v:search(*v),queries)))
# Search extras are limited to rows with an explicit approved title pattern, not fuzzy franchise matches.
for r in cfg["rows"]:
    for q in r.get("search",[]):
        for kind in (["movie","series"] if r.get("mixed") else [r["type"]]):
            for m in sr.get((kind,q),[]):
                if re.fullmatch(r"tt\d+",str(m.get("id",""))) and re.search(r.get("searchPattern") or r.get("pattern") or r"$^",m.get("name",""),re.I) and not (r.get("searchExclude") and re.search(r["searchExclude"],m.get("name",""),re.I)):
                    ids.add((kind,m["id"]))
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    ids=sorted(ids);metas=dict(zip(ids,pool.map(lambda v:meta(*v),ids)))
results={};report=[];manifest=[]
for r in cfg["rows"]:
    key=r["id"];kind=r["type"];out={};unresolved=[];oldpath=ROOT/"catalog"/kind/(key+".json")
    for seed in r["seed"]:
        m=seeds.get((kind,seed))
        if allow(m,r,True):out[(m["type"],m["id"])]=preview(m)
        else:unresolved.append(seed)
    for url in r["sources"]:
        for x in up[url]:
            m=metas.get(x)
            if allow(m,r):out.setdefault((m["type"],m["id"]),preview(m))
    if r.get("from"):
        for m in results.get(r["from"],[]):
            lo,hi=r.get("years",[0,9999])
            if lo<=year(m)<=hi and (not r.get("fromIds") or m["id"] in r["fromIds"]) and (not r.get("fromPattern") or re.search(r["fromPattern"],m["name"],re.I)):
                out[(m["type"],m["id"])]=m
    for q in r.get("search",[]):
        for t in (["movie","series"] if r.get("mixed") else [kind]):
            for hit in sr.get((t,q),[]):
                if not re.search(r.get("searchPattern") or r.get("pattern") or r"$^",hit.get("name",""),re.I):continue
                if r.get("searchExclude") and re.search(r["searchExclude"],hit.get("name",""),re.I):continue
                m=metas.get((t,hit.get("id")))
                if allow(m,r):out.setdefault((m["type"],m["id"]),preview(m))
    items=list(out.values())
    if not r.get("ordered"):items.sort(key=lambda m:(year(m),m["name"].casefold(),m["id"]))
    # Never replace a previous good list with a partial result after a source outage.
    prior=json.loads(oldpath.read_text()).get("metas",[]) if oldpath.exists() else []
    if prior and (not items or any(not up[u] for u in r["sources"])):
        items=prior;state="retained previous snapshot"
    elif items:state="published"
    else:state="empty (not registered)"
    results[key]=items
    if items:
        put(oldpath,{"metas":items})
        manifest.append({"id":key,"type":kind,"name":r["name"],"extra":[]})
    report.append({"folder":r["folder"],"id":key,"name":r["name"],"type":kind,"count":len(items),"state":state,"unresolved_seeds":unresolved,"sources":r["sources"]})
    print("ROW",r["folder"],r["name"],len(items),"unresolved",len(unresolved),state,flush=True)
assert len(manifest)>=30,"Too few populated rows; do not replace published addon"
for c in manifest:
    items=results[c["id"]]
    assert items and len({(m["type"],m["id"]) for m in items})==len(items)
    assert all(re.fullmatch(r"tt\d+",m["id"]) and m["name"] and m["type"] in ("movie","series") for m in items)
put(ROOT/"manifest.json",{"id":"org.nuvio.personal.franchise.catalogs","version":cfg["version"],"name":"Franchise Collections","description":"Public franchise catalogues with IMDb metadata and released titles only.","resources":["catalog"],"types":["movie","series"],"catalogs":manifest})
put(ROOT/"source-report.json",{"catalogs":report,"source_errors":errors})
print("VALIDATED",len(manifest),"catalogues",sum(len(v) for v in results.values()),"entries",flush=True)
