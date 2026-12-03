import io, json, re, hashlib, concurrent.futures
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import requests,cairosvg
from PIL import Image
from bs4 import BeautifulSoup
H={"User-Agent":"Mozilla/5.0"}
def get(url):
    r=requests.get(url,headers=H,timeout=13);r.raise_for_status();return r
def decode(raw):
    if b"<svg" in raw[:2500]:
        raw=cairosvg.svg2png(bytestring=raw,output_width=2212)
    with Image.open(io.BytesIO(raw)) as im:return im.convert("RGBA")
def metrics(im):
    alpha=im.getchannel("A");box=alpha.getbbox()
    if not box or alpha.getextrema()[0]!=0:return None
    if im.width<90 or im.height<20:return None
    crop=im.crop(box)
    sample=crop.copy();sample.thumbnail((350,350))
    pixels=[(r,g,b,a) for r,g,b,a in sample.getdata() if a>180]
    if not pixels:return None
    # Contrast on dark gray; high lightness and saturated orange/cyan/blue can be usable.
    bright=sum(max(r,g,b)>=175 and (0.2126*r+0.7152*g+0.0722*b>=100 or max(r,g,b)-min(r,g,b)>125) for r,g,b,a in pixels)/len(pixels)
    white=sum(min(r,g,b)>=190 for r,g,b,a in pixels)/len(pixels)
    return {"bright":round(bright,3),"white":round(white,3),"trimmed":list(crop.size)}
def website_assets(site):
    r=get(site);soup=BeautifulSoup(r.text,"html.parser")
    out=[]
    for tag in soup.select("img, svg, use, object, link"):
        attrs=" ".join(str(tag.get(k,"")) for k in ["class","id","alt","aria-label","src","href","data","xlink:href"])
        parent=tag.parent
        if parent:attrs+=" "+str(parent.get("class",""))+" "+str(parent.get("id",""))
        if not re.search("logo|wordmark|brand",attrs,re.I):continue
        if tag.name=="svg" and len(str(tag))>500:
            raw=str(tag).encode()
            if b"xmlns=" not in raw[:300]:raw=raw.replace(b"<svg",b'<svg xmlns="http://www.w3.org/2000/svg"',1)
            out.append((site+"#inline-logo",raw))
        for k in ["src","data-src","href","data","xlink:href"]:
            u=tag.get(k,"")
            if isinstance(u,str) and re.search(r"\.(svg|png|webp)(\?|$)",u,re.I):out.append((urljoin(r.url,u),None))
    # Logo asset paths embedded in markup / styles.
    for match in re.findall(r'["\x27(]([^"\x27()\s<>]*(?:logo|wordmark)[^"\x27()\s<>]*\.(?:svg|png|webp)(?:\?[^"\x27()\s<>]*)?)["\x27)]',r.text,re.I):
        out.append((urljoin(r.url,match),None))
    return out
sources={
"Walt Disney Animation":[("site","https://www.disneyanimation.com/")],
"Pixar":[("direct","https://www.pngkey.com/png/full/167-1679379_pixar-logo-pixar-lamp-disney-pixar-logo-white.png"),("site","https://www.pixar.com/")],
"DreamWorks":[("site","https://www.dreamworks.com/"),("site","https://vectorseek.com/vector_logo/dreamworks-white-logo-vector/")],
"Illumination":[("site","https://www.illumination.com/")],
"Sony Pictures Animation":[("site","https://www.sonypicturesanimation.com/")],
"Blue Sky":[("direct","https://commons.wikimedia.org/wiki/Special:FilePath/Blue_Sky_Studios_2023.png"),("direct","https://commons.wikimedia.org/wiki/Special:FilePath/Blue_Sky_Studios_logo.svg")],
"Warner Bros. Animation":[("direct","https://w7.pngwing.com/pngs/106/887/png-transparent-burbank-warner-bros-world-abu-dhabi-warner-bros-movie-world-entertainment-ebay-miscellaneous-emblem-studio.png"),("direct","https://pass.wbd.com/assets/logos/WBD_VerticalLogo_OnDark_White.png")],
"Nickelodeon Movies":[("direct","https://www.citypng.com/public/uploads/preview/hd-nickelodeon-movies-logo-png-70175169470933632akhnrsqd.png")],
"Studio Ghibli":[("direct","https://commons.wikimedia.org/wiki/Special:FilePath/Studio_Ghibli_portal_logo.png")],
"CoMix Wave Films":[("site","https://www.cwfilms.jp/"),("direct","https://www.cwfilms.jp/common/img/common/img_logo.svg")]
}
def process(name):
    current=Path("Logos")/(name+".png")
    original=decode(current.read_bytes()); old=metrics(original)
    candidates=[];seen=set();errs=[]
    for mode,url in sources[name]:
        try:
            links=[(url,None)] if mode=="direct" else website_assets(url)
            for link,raw in links[:22]:
                if link in seen:continue
                seen.add(link)
                # Reject unrelated common partner/social/logos.
                if re.search("facebook|instagram|twitter|youtube|tiktok|linkedin|netapp|lenovo|universal|nbc|footer-social|icon-",link,re.I):continue
                try:
                    im=decode(raw or get(link).content);m=metrics(im)
                    if m:
                        candidates.append((m["bright"]+.2*m["white"],link,im,m))
                        print("CANDIDATE",name,link,m,flush=True)
                except Exception as e:errs.append(str(e)[:120])
        except Exception as e:errs.append(str(e)[:150])
    # Pick a sufficiently bright genuine transparent asset, and retain previous file when not found.
    candidates.sort(key=lambda x:x[0],reverse=True)
    result={"title":name,"previous":old,"candidates":[{"url":x[1],**x[3]} for x in candidates[:10]],"errors":errs[:8]}
    if candidates and candidates[0][3]["bright"]>=.64:
        _,url,im,m=candidates[0]
        # Stage for human inspection instead of committing unverified selections.
        path=Path("studio-light-previews")/(name+".png");path.parent.mkdir(exist_ok=True)
        im.save(path)
        result.update({"candidate":url,"metrics":m,"status":"candidate"})
    else:result["status"]="no suitable asset"
    return result
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    result=list(pool.map(process,sources))
Path("studio-light-report.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
print("REPORT",json.dumps(result,ensure_ascii=False),flush=True)
