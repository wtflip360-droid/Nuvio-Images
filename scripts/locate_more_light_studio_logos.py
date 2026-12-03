import io,json,shutil,re,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import requests,cairosvg
from bs4 import BeautifulSoup
H={"User-Agent":"Mozilla/5.0"}
def get(url):
    r=requests.get(url,headers=H,timeout=18);r.raise_for_status();return r.content
def load(raw):
    if b"<svg" in raw[:3000]:
        raw=cairosvg.svg2png(bytestring=raw,output_width=2212)
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGBA")
def measure(im):
    a=im.getchannel("A")
    assert a.getextrema()[0]==0 and a.getbbox()
    c=im.crop(a.getbbox());s=c.copy();s.thumbnail((300,300))
    px=[(r,g,b) for r,g,b,a in s.getdata() if a>180]
    assert px
    bright=sum(max(r,g,b)>=175 and (.2126*r+.7152*g+.0722*b>=100 or max(r,g,b)-min(r,g,b)>125) for r,g,b in px)/len(px)
    return {"bright":round(bright,3),"trimmed":list(c.size)}
sources={
"DreamWorks":[ "https://static.wikia.nocookie.net/logopedia/images/3/3a/DreamWorks_Animation_2016_%28White%29.svg/revision/latest","https://static.wikia.nocookie.net/logopedia/images/d/dc/DreamWorks_Animation_SKG_2007_%28White%29.svg/revision/latest","https://vectorseek.com/wp-content/uploads/2023/08/Dreamworks-White-Logo-Vector.svg-.png"],
"Illumination":["https://static.wikia.nocookie.net/logopedia/images/0/01/Illumination_ALT.svg/revision/latest"],
"Studio Ghibli":["https://upload.wikimedia.org/wikipedia/commons/8/86/Studio_Ghibli_portal_logo.png"],
"Warner Bros. Animation":["https://commons.wikimedia.org/wiki/Special:FilePath/Warner_Bros._Pictures_Animation_(symbol).svg","https://static.wikia.nocookie.net/logopedia/images/d/d1/Warner_Bros._Animation_%28White_Variant%29.png/revision/latest"],
"Sony Pictures Animation":["https://www.sonypicturesanimation.com/themes/custom/spa2/images/spa_logo.svg"],
"CoMix Wave Films":["https://www.cwfilms.jp/common/img/common/img_logo_2.svg"],
"Nickelodeon Movies":["https://upload.wikimedia.org/wikipedia/commons/4/4a/Nickelodeon_Movies_2020.svg"]
}
def locate(name):
    for u in sources[name]:
        try:
            im=load(get(u));m=measure(im)
            if m["bright"]<.64:raise ValueError(str(m))
            im.save(Path("studio-light-previews")/(name+".png"))
            return {"title":name,"source":u,"metrics":m,"status":"candidate"}
        except Exception as e:print("SKIP",name,u,str(e)[:120],flush=True)
    if name=="Illumination":
        try:
            html=get("https://www.illumination.com/").decode(errors="ignore")
            for svg in re.findall(r"<svg\b.*?</svg>",html,re.I|re.S):
                if not re.search(r"logo|illumination",svg[:700],re.I):continue
                try:
                    if "xmlns=" not in svg[:300]:svg=svg.replace("<svg",'<svg xmlns="http://www.w3.org/2000/svg"',1)
                    im=load(svg.encode());m=measure(im)
                    if m["bright"]<.64:continue
                    im.save(Path("studio-light-previews")/(name+".png"))
                    return {"title":name,"source":"https://www.illumination.com/#inline-logo","metrics":m,"status":"candidate"}
                except Exception as e:print("INLINE SKIP",str(e)[:120],flush=True)
        except Exception as e:print("ILLUMINATION SKIP",str(e)[:120],flush=True)
    return {"title":name,"status":"not found"}
with ThreadPoolExecutor(max_workers=7) as pool:report=list(pool.map(locate,sources))
Path("studio-light-additional-report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
print("REPORT",json.dumps(report,ensure_ascii=False),flush=True)
# Publish visually inspected first-pass replacements. Keep staged additional candidates separate.
for name in ["Walt Disney Animation","Pixar","Blue Sky","CoMix Wave Films"]:
    # CoMix second pass may use the official blue/white alternative; falls back to inspected all-white footer.
    shutil.copyfile(Path("studio-light-previews")/(name+".png"),Path("Logos")/(name+".png"))
