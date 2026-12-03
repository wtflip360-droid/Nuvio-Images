"""Read AniCat public catalog feeds without changing their IDs, order or metadata."""
import json,time,urllib.request,urllib.parse,urllib.error,concurrent.futures
from pathlib import Path
ROOT=Path(__file__).parent
BASE="https://anicat.org"
HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36","Accept":"application/json"}
def get(path):
    url=BASE+path
    for attempt in range(3):
        try:
            req=urllib.request.Request(url,headers=HEADERS)
            with urllib.request.urlopen(req,timeout=20) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or attempt==2:raise
            time.sleep(3*(attempt+1))
        except (TimeoutError,urllib.error.URLError):
            if attempt==2:raise
            time.sleep(2*(attempt+1))
def write(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
genres=json.loads((ROOT/"anime-genres.json").read_text())
manifest=get("/manifest.json")
assert manifest["id"]=="community.anicat.anime"
available={(c["type"],c["id"]):c for c in manifest["catalogs"]}
movie_feed="anicat-top-movies"
assert ("movie",movie_feed) in available
movie_genres=set(available["movie",movie_feed].get("genres",[]))
tasks=[("series","anime-popular-series","Popular Series","anicat-trending",None),("movie","anime-popular-movies","Popular Movies",movie_feed,None)]
for slug,label in genres:
    assert ("series","anicat-genre-"+slug) in available
    assert label in movie_genres,label
    tasks += [("series","anime-"+slug+"-series",label+" Series","anicat-genre-"+slug,None),("movie","anime-"+slug+"-movies",label+" Movies",movie_feed,label)]
def collect(task):
    kind,ident,title,upstream,genre=task
    base=f"/catalog/{kind}/{upstream}"
    params=[] if genre is None else ["genre="+urllib.parse.quote(genre,safe="")]
    metas=[];seen=set();pages=0
    # AniCat's initial shelf contains up to 100 items. Preserve that entire shelf.
    # The static addon uses the same first page so no repeated upstream paging or extra calls.
    path=base+("/"+"&".join(params) if params else "")+".json"
    raw=get(path)
    for item in raw.get("metas",[]):
        assert isinstance(item,dict) and item.get("id") and item.get("name"),(ident,item)
        assert item.get("type")==kind,(ident,item.get("type"))
        if item["id"] not in seen:
            metas.append(item);seen.add(item["id"])
    assert metas,f"Empty upstream catalog {title}"
    print("CATALOG",title,len(metas),"upstream",path,"first",metas[0]["id"],flush=True)
    return {"type":kind,"id":ident,"name":title,"extra":[]},metas,{"id":ident,"type":kind,"name":title,"count":len(metas),"upstream":BASE+path}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    result=list(pool.map(collect,tasks))
# Confirm movie filters are actually being applied rather than returning one repeated list.
movie_signatures={tuple(x["id"] for x in metas) for cat,metas,report in result if cat["type"]=="movie" and cat["id"]!="anime-popular-movies"}
assert len(movie_signatures)>=15,"Movie genre filters not differentiating results"
for cat,metas,report in result:
    write(ROOT/"catalog"/cat["type"]/(cat["id"]+".json"),{"metas":metas})
entries=[cat for cat,_,_ in result]
reports=[report for _,_,report in result]
write(ROOT/"anime-catalogs.json",{"catalogs":entries,"report":reports,"source":"https://anicat.org/","popular_series":"Trending Anime","popular_movies":"Top Rated Anime Movies"})
out=json.loads((ROOT/"manifest.json").read_text())
out["catalogs"]=[c for c in out["catalogs"] if not c["id"].startswith("anime-")]+entries
out["version"]="1.0.3"
write(ROOT/"manifest.json",out)
r=json.loads((ROOT/"source-report.json").read_text())
r["catalogs"]=[c for c in r["catalogs"] if not c["id"].startswith("anime-")]+reports
write(ROOT/"source-report.json",r)
print("VALIDATED",len(entries),"anime catalogs,",sum(r["count"] for r in reports),"entries")
