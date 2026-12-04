"""Apply approved catalogue labels, exact exclusions and popularity ordering.
Popularity proxy: IMDb title vote count; no raw ratings data is published.
No title is removed solely for low vote count. All existing catalogue IDs stay stable."""
import csv,gzip,io,json,re,sys,unicodedata,urllib.request,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
rules=json.loads((ROOT/"scripts/catalog-presentation.json").read_text())
def read(p):return json.loads(p.read_text(encoding="utf8"))
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def key(s):return unicodedata.normalize("NFKC",s).strip().casefold()
def labels(c,items):
    ident=c["id"]
    name=rules["labelBases"].get(ident,c["name"])
    # Only terminal suffixes are stripped; keep internal names such as Animated Movie Universe.
    name=re.sub(r"\s+(?:Movies?\s*&\s*Series|Movies?|Series|Shows)$","",name,flags=re.I)
    types={m.get("type",c["type"]) for m in items}
    suffix="Movies & Series" if {"movie","series"}<=types else "Series" if types=={"series"} else "Movie" if len(items)==1 else "Movies"
    return name+" "+suffix
def get_votes(wanted):
    for attempt in range(3):
        try:
            req=urllib.request.Request("https://datasets.imdbws.com/title.ratings.tsv.gz",headers={"User-Agent":"NuvioPersonalCatalog/1.0"})
            with urllib.request.urlopen(req,timeout=60) as r:
                with gzip.GzipFile(fileobj=io.BytesIO(r.read())) as gz:
                    votes={row["tconst"]:int(row["numVotes"]) for row in csv.DictReader(io.TextIOWrapper(gz,encoding="utf8"),delimiter="\t") if row["tconst"] in wanted}
            if len(votes)<max(1,len(wanted)*.5):raise ValueError("Too few popularity matches")
            return votes
        except Exception:
            if attempt==2:raise
            time.sleep(3*(attempt+1))
def apply(targets):
    groups=[];wanted=set()
    for addon in targets:
        root=ROOT/addon
        m=read(root/"manifest.json")
        rows=[]
        for c in m["catalogs"]:
            p=root/"catalog"/c["type"]/(c["id"]+".json")
            data=read(p);old=data["metas"]
            ids=set(rules["excludeIds"].get(c["id"],[]));titles={key(s) for s in rules["excludeTitles"].get(c["id"],[])}
            items=[x for x in old if x["id"] not in ids and key(x["name"]) not in titles]
            assert items,("Empty row",c["id"])
            if c["id"] in rules["popularityRows"]:wanted.update(x["id"] for x in items)
            rows.append((c,p,data,old,items))
        groups.append((root,m,rows))
    votes=get_votes(wanted) if wanted else {}
    for root,m,rows in groups:
        reports={}
        for c,p,data,old,items in rows:
            if c["id"] in rules["popularityRows"]:
                items.sort(key=lambda x:-votes.get(x["id"],0))
            removed={x["id"] for x in old}-{x["id"] for x in items}
            assert removed<={x["id"] for x in old if x["id"] in rules["excludeIds"].get(c["id"],[]) or key(x["name"]) in {key(s) for s in rules["excludeTitles"].get(c["id"],[])}}
            data["metas"]=items
            if items!=old:write(p,data)
            c["name"]=labels(c,items)
            reports[c["id"]]=(c["name"],len(items))
            print("PRESENTATION",c["id"],c["name"],"count",len(items),"removed",len(removed),"popularity matches",sum(x["id"] in votes for x in items) if c["id"] in rules["popularityRows"] else "n/a",flush=True)
        # Keep report labels/counts synchronized; anime report has two catalogue arrays.
        for path in (root/"source-report.json",root/"anime-catalogs.json"):
            if not path.exists():continue
            report=read(path)
            for field in ("catalogs","report"):
                for item in report.get(field,[]):
                    if item["id"] in reports:
                        item["name"],count=reports[item["id"]]
                        if "count" in item:item["count"]=count
            write(path,report)
        m["version"]={"marvel-addon":"1.0.5","anime-addon":"1.0.1","franchise-addon":"1.0.1"}[root.name]
        write(root/"manifest.json",m)
if __name__=="__main__":apply(sys.argv[1:] or ["marvel-addon","anime-addon","franchise-addon"])
