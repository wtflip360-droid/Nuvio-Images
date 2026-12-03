import json,io,requests,cairosvg
from pathlib import Path
from PIL import Image
from urllib.parse import urlsplit
p=Path("studio-artwork-report.json");report=json.loads(p.read_text())
headers={"User-Agent":"NuvioPersonalArtwork/1.0 (personal media library)"}
def get(url):
    r=requests.get(url,headers=headers,timeout=20);r.raise_for_status();return r
def vector(url,name):
    r=get(url);raw=r.content
    png=cairosvg.svg2png(bytestring=raw,output_width=2212) if b"<svg" in raw[:2000] else raw
    with Image.open(io.BytesIO(png)) as im:
        out=im.convert("RGBA")
        assert out.getchannel("A").getextrema()[0]==0
        out.save("Logos/"+name+".png")
    print("VECTOR OK",name,url,flush=True)
for row in report["studios"]:
    url=row["logo_source"];u=urlsplit(url)
    if "/thumb/" in u.path and ".svg/" in u.path:
        original="https://upload.wikimedia.org"+u.path.replace("/thumb/","/").rsplit("/",1)[0]
        try:vector(original,row["title"]);row["logo_source"]=original
        except Exception as e:print("VECTOR FALLBACK",row["title"],str(e)[:150],flush=True)
name="Illumination"
url="https://upload.wikimedia.org/wikipedia/commons/e/e3/Illumination_Entertainment_logo.svg"
for candidate in [
    "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e3/Illumination_Entertainment_logo.svg/960px-Illumination_Entertainment_logo.svg.png",
    "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e3/Illumination_Entertainment_logo.svg/250px-Illumination_Entertainment_logo.svg.png",
    "https://upload.wikimedia.org/wikipedia/commons/thumb/e/e3/Illumination_Entertainment_logo.svg/250px-Illumination_Entertainment_logo.svg.png",
    url,
]:
    try:
        vector(candidate,name);url=candidate;break
    except Exception as e:print("ILLUMINATION FALLBACK",str(e)[:150],flush=True)
else:raise RuntimeError("No Illumination image could be retrieved")
background="https://images.metahub.space/background/medium/tt1323594/img"
with Image.open(io.BytesIO(get(background).content)) as im:
    assert im.width>=720 and im.width/im.height>=1.4
    dims=list(im.size)
    im.convert("RGB").save("Backgrounds/Illumination.jpg",quality=94,optimize=True)
report["studios"]=[r for r in report["studios"] if r["title"]!=name]
report["studios"].append({"title":name,"company_ids":["6704"],"company_names":["Illumination"],"logo_source":url,"background_source":background,"background_film":"Despicable Me","background_dimensions":dims})
report["errors"]=[]
p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
