import json, requests, io, re, unicodedata
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import cairosvg
ROOT=Path("marvel-addon")
data=json.loads(Path("scripts/ghibli-films.json").read_text())
def norm(s): return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower())
def getfilm(row):
    ident,title,year=row
    r=requests.get(f"https://v3-cinemeta.strem.io/meta/movie/{ident}.json",timeout=30)
    r.raise_for_status()
    meta=r.json()["meta"]
    assert meta["id"]==ident, (row,meta.get("id"))
    aliases={"Arrietty":["The Secret World of Arrietty"],"Ocean Waves":["I Can Hear the Sea"],"Ponyo":["Ponyo on the Cliff by the Sea"],"Castle in the Sky":["Laputa: Castle in the Sky"]}
    names=[title,*aliases.get(title,[])]
    assert norm(meta["name"]) in [norm(n) for n in names],(row,meta.get("name"))
    print("VERIFIED",ident,meta["name"],year)
    return {"id":ident,"type":"movie","name":title,"releaseInfo":str(year),"poster":meta.get("poster") or f"https://images.metahub.space/poster/medium/{ident}/img","posterShape":"poster"}
with ThreadPoolExecutor(max_workers=5) as p: metas=list(p.map(getfilm,data))
assert len(metas)==25 and len({m["id"] for m in metas})==25
def write(p,v): p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n")
write(ROOT/"catalog/movie/studio-ghibli.json",{"metas":metas})
for name in ("manifest.json","source-report.json"):
    path=ROOT/name
    v=json.loads(path.read_text())
    v["catalogs"]=[x for x in v["catalogs"] if x["id"]!="studio-ghibli"]
    entry={"id":"studio-ghibli","type":"movie","name":"Studio Ghibli Movies"}
    if name=="manifest.json": entry["extra"]=[];v["version"]="1.0.5"
    else: entry["count"]=25
    v["catalogs"].append(entry)
    write(path,v)
# Retrieve the official wordmark and still. No credentials or private data.
headers={"User-Agent":"NuvioPersonalArtwork/1.0 (personal media library)"}
try:
    r=requests.get("https://commons.wikimedia.org/wiki/Special:FilePath/Studio_Ghibli.svg",headers=headers,timeout=30);r.raise_for_status()
    png=cairosvg.svg2png(bytestring=r.content,output_width=2212)
    with Image.open(io.BytesIO(png)) as im:
        rgba=im.convert("RGBA")
        assert rgba.getchannel("A").getextrema()[0]==0
        rgba.save("Logos/Studio Ghibli.png")
    r=requests.get("https://www.ghibli.jp/gallery/totoro031.jpg",headers=headers,timeout=30);r.raise_for_status()
    with Image.open(io.BytesIO(r.content)) as im:
        assert im.width>im.height and im.width>=800
        im.convert("RGB").save("Backgrounds/Studio Ghibli.jpg",quality=94)
    print("ARTWORK OK")
except Exception as e:
    print("ARTWORK NOT COMPLETE",type(e).__name__,str(e)[:200])
