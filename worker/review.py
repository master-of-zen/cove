"""NAS-only evidence and download audit. No keyword grants rights."""

import concurrent.futures

from acquire import *

OUT = B / "review"
OUT.mkdir(mode=0o700, exist_ok=True)
PAGES = OUT / "pages"
PAGES.mkdir(exist_ok=True)
rights = re.compile(
    r"licen[cs]|creativ.e? commons|\bcc[- ]?(?:0|by|nc|sa)|public domain|attribution|re.?distribut|resell|re-?upload|commercial|copyright|all rights|permission|personal use|do not share|open.game|open.content|share alike|ліценз|комерці|пошир|авторськ|©",
    re.I,
)


def listings():
    return [
        json.loads(r[0])
        for r in c.execute(
            "select info from offers where json_extract(info,'$.price')=0 order by json_extract(info,'$.category') like '%Maps%' desc, id"
        )
    ]


def record(p, v):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False))
    tmp.replace(p)


def page(o):
    p = PAGES / (o["id"] + ".json")
    if p.exists():
        return
    u = o.get("downloadUrl", o["url"])
    v = dict(id=o["id"], url=u, ts=int(time.time()))
    try:
        with requests.get(u, timeout=(7, 14), stream=True) as r:
            v["status"] = r.status_code
            v["final"] = r.url.split("?")[0]
            if r.status_code == 200 and "text/html" in r.headers.get(
                "Content-Type", ""
            ):
                b = bs4.BeautifulSoup(r.content, "html.parser")
                itch = o["channel"] == "itch.io"
                desc = (
                    b.select_one(".formatted_description")
                    if itch
                    else b.select_one("main") or b.body
                )
                info = b.select_one(".game_info_panel_widget")
                lines = []
                for area in (info, desc):
                    if area:
                        lines += list(area.stripped_strings)
                v["text"] = " ".join(lines)[:45000]
                v["evidence"] = [x[:700] for x in lines if rights.search(x)][:24]
                v["licences"] = [
                    a.get("href", "").split("?")[0]
                    for a in b.select("a[href]")
                    if re.search("creativecommons.org|/licen[sc]", a["href"], re.I)
                ][:12]
                v["buttons"] = [
                    " ".join(a.stripped_strings)
                    for a in b.select(".buy_btn, .download_btn")
                ][:3]
                v["uploads"] = [
                    " ".join(a.stripped_strings) for a in b.select(".upload")
                ][:300]
                if not itch:
                    v["links"] = [
                        [
                            " ".join(a.stripped_strings)[:120],
                            url.urljoin(r.url, a["href"]).split("?")[0],
                        ]
                        for a in b.select("a[href]")
                        if re.search(
                            r"\.(?:pdf|zip)(?:$|\?|\s|#)|download|free resource",
                            a["href"] + " " + a.get_text(),
                            re.I,
                        )
                    ][:200]
    except Exception as e:
        v["error"] = type(e).__name__
    record(p, v)
    return v.get("status")


def audit():
    queue = collections.defaultdict(collections.deque)
    for o in listings():
        if not (PAGES / (o["id"] + ".json")).exists():
            queue[url.urlsplit(o["url"]).hostname].append(o)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        live = {}
        while queue or live:
            for host, f in list(live.items()):
                if f.done():
                    status = f.result()
                    del live[host]
                    if status == 429:
                        print("Rate limited, pause", host, flush=True)
                        time.sleep(90)
            for host in list(queue):
                if host in live:
                    continue
                if len(live) >= 4:
                    break
                live[host] = pool.submit(page, queue[host].popleft())
                if not queue[host]:
                    del queue[host]
                else:
                    queue[host] = queue.pop(host)
                time.sleep(0.39)
            time.sleep(0.05)
    print("Checked", len(list(PAGES.glob("*.json"))), flush=True)


if __name__ == "__main__":
    audit()
