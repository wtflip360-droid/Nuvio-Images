import io,json,shutil,re
from pathlib import Path
from PIL import Image
import requests,cairosvg
from bs4 import BeautifulSoup
H={"User-Agent":"Mozilla/5.0"}
def get(url):
    r=requests.get(url,headers=H,timeout=15);r.raise_for_status();return r.content
# Preserve exact source artwork, not generated approximations.
for name in ["DreamWorks","Studio Ghibli","Warner Bros. Animation","Sony Pictures Animation"]:
    shutil.copyfile(Path("studio-light-previews")/(name+".png"),Path("Logos")/(name+".png"))
# Use the white official CoMix footer logo: it also keeps the small FILMS lettering visible.
raw=get("https://www.cwfilms.jp/common/img/common/img_logo_footer.svg")
Image.open(io.BytesIO(cairosvg.svg2png(bytestring=raw,output_width=2212))).convert("RGBA").save("Logos/CoMix Wave Films.png")
# Search the studio's publicly published white artwork, including its actual site SVG symbol.
def accept(raw,source):
    if b"<svg" in raw[:3000]:raw=cairosvg.svg2png(bytestring=raw,output_width=2212)
    with Image.open(io.BytesIO(raw)) as im:
        im=im.convert("RGBA")
        a=im.getchannel("A");box=a.getbbox()
        assert box and a.getextrema()[0]==0
        crop=im.crop(box);assert crop.width/crop.height>=2.5
        sample=crop.copy();sample.thumbnail((300,150))
        pixels=[(r,g,b) for r,g,b,a in sample.getdata() if a>180]
        assert pixels and sum(min(p)>=180 for p in pixels)/len(pixels)>.85
        im.save("Logos/Illumination.png")
    return source
illum=None
for u in [
    "https://www.illumination.com/wp-content/themes/illumination/assets/images/logo-white.svg",
    "https://www.illumination.com/wp-content/themes/illumination/assets/images/logo.svg",
    "https://www.illumination.com/wp-content/themes/illumination/assets/images/icons/logo.svg",
    "https://static.wikia.nocookie.net/logopedia/images/0/01/Illumination_ALT.svg/revision/latest",
]:
    try:illum=accept(get(u),u);break
    except Exception as e:print("ILLUMINATION SOURCE SKIP",u,str(e)[:100],flush=True)
if not illum:
    try:
        html=get("https://www.illumination.com/").decode(errors="ignore")
        # A site may use an inline logo symbol. Resolve the original symbol using its declared viewBox and colors.
        soup=BeautifulSoup(html,"html.parser")
        for tag in soup.select("symbol"):
            ident=tag.get("id","")
            if "logo" not in ident.lower() and "illumination" not in ident.lower():continue
            vb=tag.get("viewbox")
            if not vb:continue
            raw=('<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+vb+'">'+tag.decode_contents()+'</svg>').encode()
            try:illum=accept(raw,"https://www.illumination.com/#"+ident);break
            except Exception as e:print("SYMBOL SKIP",ident,str(e)[:100],flush=True)
    except Exception as e:print("ILLUMINATION SITE SKIP",str(e)[:100],flush=True)
print("ILLUMINATION",illum,flush=True)
report={"updated":["Walt Disney Animation","Pixar","DreamWorks","Sony Pictures Animation","Blue Sky","Warner Bros. Animation","Studio Ghibli","CoMix Wave Films"],"retained":["Nickelodeon Movies"],"illumination_source":illum,"illumination_status":"updated" if illum else "no suitable light transparent version retrieved","ghibli_credit":"Nihonjoe, Studio Ghibli portal logo, CC BY-SA 4.0, https://commons.wikimedia.org/wiki/File:Studio_Ghibli_portal_logo.png; resized only"}
if illum:report["updated"].append("Illumination")
Path("studio-light-final-report.json").write_text(json.dumps(report,indent=2)+"\n")
