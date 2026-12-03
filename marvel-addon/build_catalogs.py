"""Build a public, catalog-only Stremio-compatible addon from selected public lists.
No credentials, no playback resources, no user-specific account data."""
import json, re, time
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import requests
from bs4 import BeautifulSoup

OUT = Path("marvel-addon")
MDB = "https://mdblist.com"
LB = "https://letterboxd.com"
TIMELINE = LB + "/dbray/list/marvel-cinematic-universe-mcu-in-timeline/"
SHOWS = MDB + "/lists/lt3dave/marvel-cinematic-universe-mcu-shows-in-order?sort=usort&sortorder=asc&q_current_page=0"
CORE = [
    ("mcu-movies", "MCU Movies", "marvel-cinematic-universe", 20),
    ("x-men-universe", "X-Men Universe", "x-men-universe", 8),
    ("spider-man-all-films", "Spiderman Universe", "spider-man-all-films", 6),
]
# The directory is the authority on whether each franchise actually exists.
# Include Marvel properties and Marvel-published imprints (Icon, Malibu).
RELATED = {
    "ant-man", "the-avengers", "avengers", "blade", "black-panther",
    "captain-america", "captain-marvel", "daredevil", "deadpool", "doctor-strange",
    "elektra", "fantastic-four", "ghost-rider", "guardians-of-the-galaxy",
    "hulk", "the-incredible-hulk", "iron-man", "thor", "the-marvels",
    "the-punisher", "punisher", "venom", "the-wolverine", "wolverine", "x-men",
    "spider-man", "spider-man-mcu", "the-amazing-spider-man", "spider-man-spider-verse",
    "sony-spider-man-universe", "sonys-spider-man-universe", "sony-s-spider-man-universe",
    "big-hero-6",
    "howard-the-duck", "morbius", "madame-web", "kraven-the-hunter",
}
REQUIRED = {"the-avengers", "fantastic-four", "iron-man", "ghost-rider", "guardians-of-the-galaxy", "x-men", "deadpool", "spider-man"}
LABELS = {
    "the-avengers": "Avengers", "guardians-of-the-galaxy": "Guardians of The Galaxy",
    "spider-man": "Spider-Man (Raimi)", "the-wolverine": "Wolverine",
}
session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (compatible; personal catalog reader; GitHub Nuvio-Images)"
cache = {}

def get(url):
    if url in cache:
        return cache[url]
    r = session.get(url, timeout=35)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    cache[url] = soup
    time.sleep(.4)
    return soup

def directory():
    result = {}
    root = MDB + "/franchises/"
    first = get(root)
    match = re.search(r"Page\s+1\s+of\s+(\d+)", first.get_text(" ",strip=True), re.I)
    pages = int(match[1]) if match else 18
    if not 1 <= pages <= 35:
        raise ValueError("Unexpected franchise directory page count")
    for page in range(1,pages+1):
        soup = first if page == 1 else get(root+"?page="+str(page))
        added = 0
        for a in soup.select('a[href*="/franchises/"]'):
            path = urlsplit(a.get("href", "")).path
            match = re.fullmatch(r"/franchises/([^/]+)/?", path)
            title = a.get_text(" ", strip=True)
            if match and title and not re.fullmatch(r"[\d.]+", title):
                if match[1] not in result: added += 1
                result[match[1]] = title
        if not added: raise ValueError(f"No new franchise entries on page {page}")
    if len(result) < 500 or not REQUIRED.issubset(result):
        raise ValueError(f"Franchise directory incomplete: {len(result)} entries; missing {REQUIRED-set(result)}")
    print("Franchise directory:", pages, "pages,", len(result), "entries")
    chosen = {s: result[s] for s in result if s in RELATED}
    print("Selected franchises:", json.dumps(chosen, ensure_ascii=False))
    return chosen

def slug_from_link(url):
    m = re.search(r"/film/([^/]+)/?", url or "")
    return m[1] if m else None

def title_for(card, imdb):
    for selector in (".card-title", ".media-title", "h2", "h3", ".header", ".title"):
        for n in card.select(selector):
            title = n.get_text(" ", strip=True)
            if title and len(title) < 150 and not re.fullmatch(r"[\d.]+", title):
                return re.sub(r"\s+\(\d{4}\)$", "", title)
    a = card.select_one("a.poster-provider-link[aria-label]")
    if a:
        title = re.match(r"Watch (.+) on .+", a["aria-label"])
        if title:
            return title[1]
    # Use the stable public IMDb metadata identifier if the website changed its title markup.
    try:
        r = session.get(f"https://v3-cinemeta.strem.io/meta/{'movie' if card.get('data-mediatype')=='movie' else 'series'}/{imdb}.json", timeout=15)
        r.raise_for_status()
        return r.json()["meta"]["name"]
    except Exception:
        a = card.select_one('.poster-frame a[href]')
        if a:
            slug = urlsplit(a["href"]).path.split("/")[-1]
            if "-" in slug: return slug.split("-", 1)[1].replace("-", " ").title()
        raise ValueError(f"Cannot resolve title for {imdb}")

def mdb_catalog(url, kind, minimum):
    soup = get(url)
    cards = soup.select(".card[data-mediatype]")
    result, seen, slugs = [], set(), {}
    for c in cards:
        if c.get("data-mediatype") != ("movie" if kind == "movie" else "show"):
            continue
        a = c.select_one('a[href*="imdb.com/title/"]')
        if not a:
            continue
        imdb = re.search(r"tt\d+", a["href"])
        if not imdb or imdb[0] in seen:
            continue
        imdb = imdb[0]
        name = title_for(c, imdb)
        img = c.select_one("img.poster-card")
        poster = (img.get("src") or "") if img else ""
        if poster.startswith("https://image.tmdb.org/"):
            poster = poster.replace("/w200/", "/w500/")
        else:
            poster = f"https://images.metahub.space/poster/medium/{imdb}/img"
        meta = {"id": imdb, "type": kind, "name": name, "poster": poster, "posterShape": "poster"}
        result.append(meta)
        seen.add(imdb)
        lb = c.select_one('a[href*="letterboxd.com/film/"]')
        slug = slug_from_link(lb["href"]) if lb else None
        if slug:
            slugs[slug] = meta
    if len(result) < minimum:
        raise ValueError(f"Too few {kind} entries ({len(result)}) from {url}")
    print(url, len(result), "items")
    return result, slugs

def timeline_entries():
    url, seen_pages, seen_slugs, entries = TIMELINE, set(), set(), []
    while url:
        if url in seen_pages or len(seen_pages) >= 15:
            raise ValueError("Unexpected Letterboxd pagination")
        seen_pages.add(url)
        soup = get(url)
        nodes = soup.select('[data-list-index][data-item-slug]')
        if not nodes:
            raise ValueError("Letterboxd returned no list entries")
        for node in nodes:
            slug = node["data-item-slug"]
            if slug not in seen_slugs:
                entries.append((slug, node.get("data-item-full-display-name") or node.get("data-item-name") or slug))
                seen_slugs.add(slug)
        nxt = soup.select_one('a.next, a[rel="next"]')
        if not nxt:
            nxt = next((a for a in soup.select('a[href*="/page/"]') if a.get_text(" ", strip=True).lower() in {"next","next page","→"}), None)
        url = urljoin(url, nxt["href"]) if nxt else None
    return entries

def resolve_film(slug, title, known):
    if slug in known:
        return known[slug]
    soup = get(LB + "/film/" + slug + "/")
    tmdb = soup.select_one('a[href*="themoviedb.org/movie/"], a[href*="themoviedb.org/tv/"]')
    if not tmdb:
        return None
    if "/tv/" in tmdb["href"]:
        return {"type":"series"}
    a = soup.select_one('a[href*="imdb.com/title/"]')
    imdb = re.search(r"tt\d+", a["href"]) if a else None
    if not imdb:
        return None
    imdb = imdb[0]
    return {"id":imdb,"type":"movie","name":re.sub(r"\s+\(\d{4}\)$","",title),
            "poster":f"https://images.metahub.space/poster/medium/{imdb}/img","posterShape":"poster"}

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")

def main():
    chosen = directory()
    catalogs, known = {}, {}
    for ident, label, slug, minimum in CORE:
        metas, slugs = mdb_catalog(MDB+"/franchises/"+slug+"/", "movie", minimum)
        catalogs[ident] = (label,"movie",metas)
        known.update(slugs)
    shows, slugs = mdb_catalog(SHOWS,"series",15)
    known.update(slugs)
    catalogs["mcu-shows"] = ("MCU Shows","series",shows)
    for slug, title in sorted(chosen.items(), key=lambda x: LABELS.get(x[0], x[1]).casefold()):
        if slug in {"marvel-cinematic-universe","x-men-universe","spider-man-all-films"}:
            continue
        metas, slugs = mdb_catalog(MDB+"/franchises/"+slug+"/","movie",1)
        catalogs["franchise-"+slug]=(LABELS.get(slug,title),"movie",metas)
        known.update(slugs)
    # The timeline rows are movie-only; TV series remain in MCU Shows.
    entries = timeline_entries()
    movies, skipped, tv, seen = [], [], [], set()
    for slug, title in entries:
        meta = resolve_film(slug,title,known)
        if meta is None:
            skipped.append(title)
        elif meta["type"] != "movie":
            tv.append(title)
        elif meta["id"] not in seen:
            movies.append(meta)
            seen.add(meta["id"])
    if len(movies) < 25 or len(skipped) > max(3, len(entries)//10):
        raise ValueError(f"Timeline incomplete: {len(movies)} films; unresolved {skipped}")
    print("Timeline:",len(entries),"entries,",len(movies),"movies,",len(tv),"series skipped; unresolved",skipped)
    ordered = {
        "mcu-timeline": ("Marvel Cinematic Universe","movie",movies),
        "mcu-timeline-reversed": ("Marvel Cinematic Universe - Reversed","movie",list(reversed(movies))),
        "mcu-movies": catalogs.pop("mcu-movies"),
        "mcu-shows": catalogs.pop("mcu-shows"),
        "x-men-universe": catalogs.pop("x-men-universe"),
        "spider-man-all-films": catalogs.pop("spider-man-all-films"),
        **dict(sorted(catalogs.items(),key=lambda x:x[1][0].casefold()))
    }
    manifest = {"id":"org.nuvio.personal.marvel.catalogs","version":"1.0.3",
                "name":"Marvel Collections","description":"Public Marvel franchise and timeline catalogs; metadata only.",
                "resources":["catalog"],"types":["movie","series"],"catalogs":[]}
    report = {"source":TIMELINE,"timelineMovieCount":len(movies),"excludedSeries":tv,"unresolved":skipped,"catalogs":[]}
    for ident,(title,kind,metas) in ordered.items():
        manifest["catalogs"].append({"type":kind,"id":ident,"name":title,"extra":[]})
        write(OUT/"catalog"/kind/(ident+".json"),{"metas":metas})
        report["catalogs"].append({"id":ident,"type":kind,"name":title,"count":len(metas)})
    # Keep independently curated studio catalogs across Marvel refreshes.
    extra = OUT/"catalog"/"movie"/"studio-ghibli.json"
    if extra.exists():
        metas = json.loads(extra.read_text(encoding="utf-8"))["metas"]
        manifest["catalogs"].append({"type":"movie","id":"studio-ghibli","name":"Studio Ghibli","extra":[]})
        report["catalogs"].append({"id":"studio-ghibli","type":"movie","name":"Studio Ghibli","count":len(metas)})
    anime_file = OUT/"anime-catalogs.json"
    if anime_file.exists():
        anime = json.loads(anime_file.read_text(encoding="utf-8"))
        manifest["catalogs"].extend(anime["catalogs"])
        report["catalogs"].extend(anime["report"])
    write(OUT/"manifest.json",manifest)
    write(OUT/"source-report.json",report)
    print(json.dumps(report,ensure_ascii=False))

if __name__ == "__main__":
    main()
