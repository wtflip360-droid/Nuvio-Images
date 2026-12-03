import csv,io,json,re,requests,time
from pathlib import Path
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
import cairosvg
HEAD={"User-Agent":"Mozilla/5.0 (compatible; Nuvio personal artwork)"}
def get(url):
    r=requests.get(url,headers=HEAD,timeout=35);r.raise_for_status();return r
def norm(s):return re.sub(r"[^a-z0-9]","",str(s).lower())
def write(p,v):Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False)+"\n")
r=get("https://raw.githubusercontent.com/davecollections/tmdb-id-lookup/main/data/companies.csv")
reader=csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")))
print("CSV headers",reader.fieldnames)
rows=list(reader)
def field(row,*keys):
    for k,v in row.items():
        if norm(k) in [norm(x) for x in keys]:return v
    return ""
def find(name):
    matches=[x for x in rows if norm(field(x,"name","company","company_name"))==norm(name)]
    return sorted(matches,key=lambda x:int(field(x,"movie_count","movieCount","movies") or 0),reverse=True)
def logo_candidates(row,name):
    path=field(row,"logo_path","logoPath","logo","logo_url")
    if path:
        yield path if path.startswith("http") else "https://image.tmdb.org/t/p/original/"+path.lstrip("/")
    # Actual logo from the Wikipedia article infobox if the company cache has no logo.
    from bs4 import BeautifulSoup
    wiki="https://en.wikipedia.org/wiki/"+name.replace(" ","_")
    page=BeautifulSoup(get(wiki).text,"html.parser")
    box=page.select_one("table.infobox")
    if box:
        for im in box.select("img")[:4]:
            src=im.get("src","")
            if src.startswith("//"):src="https:"+src
            if src.startswith("https://"):yield src
def process(entry):
    title,company,(imdb,film),names=entry
    matched=[]
    for n in names:
        found=find(n)
        if found:matched.append(found[0])
    if not matched: raise ValueError("No company match: "+company)
    ids=[field(x,"id","tmdb_id","company_id") for x in matched]
    assert all(x.isdigit() for x in ids),matched
    print("COMPANY",title,ids,[(field(x,"name","company_name"),field(x,"logo_path","logoPath","logo")) for x in matched],flush=True)
    errors=[]
    for row in matched:
        try:
            for url in logo_candidates(row,company):
                try:
                    response=get(url)
                    raw=response.content
                    if b"<svg" in raw[:2000]:raw=cairosvg.svg2png(bytestring=raw,output_width=2212)
                    with Image.open(io.BytesIO(raw)) as im:
                        out=im.convert("RGBA")
                        if out.getchannel("A").getextrema()[0]!=0:raise ValueError("not transparent")
                        assert out.width>=80 and out.height>=20
                        out.save("Logos/"+title+".png")
                    logo=url;break
                except Exception as e:errors.append(str(e)[:160])
            else:continue
            break
        except Exception as e:errors.append(str(e)[:160])
    else:raise ValueError(f"No transparent logo for {title}: {errors}")
    meta=get("https://v3-cinemeta.strem.io/meta/movie/"+imdb+".json").json()["meta"]
    assert meta["id"]==imdb
    background=meta.get("background")
    if not background:raise ValueError("No background for "+film)
    with Image.open(io.BytesIO(get(background).content)) as im:
        assert im.width>=720 and im.width/im.height>=1.4,im.size
        im.convert("RGB").save("Backgrounds/"+title+".jpg",quality=94,optimize=True)
        dims=list(im.size)
    print("ARTWORK OK",title,film,dims,flush=True)
    return {"title":title,"company_ids":ids,"company_names":[field(x,"name","company_name") for x in matched],"logo_source":logo,"background_source":background,"background_film":film,"background_dimensions":dims}
data=json.loads(Path("scripts/studios.json").read_text())
with ThreadPoolExecutor(max_workers=4) as pool:
    futures=[pool.submit(process,x) for x in data]
    result=[];errors=[]
    for x,f in zip(data,futures):
        try:result.append(f.result())
        except Exception as e:errors.append({"title":x[0],"error":str(e)});print("FAILED",x[0],str(e),flush=True)
write("studio-artwork-report.json",{"studios":result,"errors":errors})
print("REPORT",json.dumps({"studios":result,"errors":errors},ensure_ascii=False),flush=True)
