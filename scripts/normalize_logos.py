"""Normalize every supported image under Logos to the fixed Nuvio artwork standard."""
from pathlib import Path
from PIL import Image, ImageOps
import hashlib, json, math, os
ROOT=Path("Logos")
REPORT=Path("logo-standard.json")
WIDTH, HEIGHT, SIDE = 2212, 1382, 40
CANVAS=(WIDTH+2*SIDE,HEIGHT)
EXTENSIONS={".png",".jpg",".jpeg",".webp",".bmp",".tif",".tiff",".gif",".avif",".ico",".svg"}
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def load(path):
    if path.suffix.lower()==".svg":
        import cairosvg,io
        return Image.open(io.BytesIO(cairosvg.svg2png(url=str(path))))
    return Image.open(path)
def main():
    old=json.loads(REPORT.read_text()) if REPORT.exists() else {}
    prior=old.get("logos",{})
    paths=sorted(p for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in EXTENSIONS)
    if not paths: raise ValueError("No logos found")
    destinations=[p.with_suffix(".png") for p in paths]
    if len(set(destinations))!=len(destinations): raise ValueError("Two source files would produce the same PNG; rename one")
    report={"target_visible_width":WIDTH,"target_canvas_height":HEIGHT,"side_padding":SIDE,"final_canvas":list(CANVAS),"alpha_threshold":0,"overflow_policy":"fit inside 2212x1382 proportionally; center both axes if too tall","logos":{}}
    for path,dest in zip(paths,destinations):
        key=dest.as_posix()
        if path==dest and prior.get(key,{}).get("sha256")==digest(path) and prior[key].get("final")==list(CANVAS):
            report["logos"][key]=prior[key]
            print("UNCHANGED",key)
            continue
        with load(path) as im:
            if getattr(im,"n_frames",1)>1: raise ValueError(f"Animated logo not supported: {path}")
            src=ImageOps.exif_transpose(im).convert("RGBA")
        size=src.size
        box=src.getchannel("A").getbbox()
        if box is None: raise ValueError(f"Fully transparent logo: {path}")
        trimmed=src.crop(box)
        w=WIDTH
        h=max(1,round(w*trimmed.height/trimmed.width))
        fit_height=h>HEIGHT
        if fit_height:
            h=HEIGHT
            w=max(1,round(h*trimmed.width/trimmed.height))
        scaled=trimmed if trimmed.size==(w,h) else trimmed.resize((w,h),Image.Resampling.LANCZOS)
        x=(CANVAS[0]-w)//2; y=(HEIGHT-h)//2
        out=Image.new("RGBA",CANVAS,(0,0,0,0))
        out.paste(scaled,(x,y))
        # Remove any nonzero RGB in completely transparent pixels, preserving visible colors.
        out=Image.alpha_composite(Image.new("RGBA",CANVAS,(0,0,0,0)),out)
        a=out.getchannel("A")
        assert a.crop((0,0,SIDE,HEIGHT)).getbbox() is None
        assert a.crop((CANVAS[0]-SIDE,0,CANVAS[0],HEIGHT)).getbbox() is None
        tmp=dest.with_name(dest.name+".tmp")
        out.save(tmp,format="PNG",optimize=True)
        os.replace(tmp,dest)
        if path!=dest: path.unlink()
        report["logos"][key]={"pretrim":list(size),"trim_box":list(box),"trimmed":list(trimmed.size),"resized":[w,h],"left":x,"right":CANVAS[0]-w-x,"top":y,"bottom":HEIGHT-h-y,"height_limited":fit_height,"final":list(CANVAS),"sha256":digest(dest)}
        print("NORMALIZED",key,report["logos"][key])
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__": main()
