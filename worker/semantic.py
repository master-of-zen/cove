"""Local multimodal retrieval and asynchronous document indexing."""

from media import *
import requests, numpy as np
from PIL import Image, ImageChops

M = B / "models"


# Private review notes can exclude works whose creators prohibit AI processing.
# All aliases of the same original inherit the exclusion.
def vision_exclusions():
    path = B / "review/no-vision.json"
    return json.dumps(json.loads(path.read_text()) if path.exists() else [])


NO_VISION = "select fid from sources where offer in (select value from json_each(?)) and fid is not null"
labels = "book bed candle bowl sofa throne gemstone shield tent stairs mushroom flowers gear boulder dragon bird skeleton orc goblin battlemap".split()


def embed(content):
    h = {"Authorization": "Bearer " + (B / "private/model.key").read_text().strip()}
    r = requests.post(
        "http://127.0.0.1:19378/v1/embeddings",
        json={"input": content},
        headers=h,
        timeout=50,
    )
    r.raise_for_status()
    v = np.array(r.json()["data"][0]["embedding"], dtype="f")
    assert v.shape == (768,) and np.isfinite(v).all()
    return v / np.linalg.norm(v)


def query(s):
    return embed("task: search result | query: " + s[:320])


def picture(im):
    im.thumbnail((512, 512), Image.Resampling.LANCZOS)
    im = im.convert("RGBA")
    box = im.getchannel("A").point(lambda x: 255 if x >= 24 else 0).getbbox()
    if box and box != (0, 0, *im.size):
        im = im.crop(box)
        pad = max(1, round(max(im.size) * 0.08))
    else:
        pad = 0
    out = Image.new("RGB", (im.width + pad * 2, im.height + pad * 2), "#dadada")
    out.paste(im, (pad, pad), im.getchannel("A"))
    buf = io.BytesIO()
    out.save(buf, "PNG")
    return embed(
        [
            {
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/png;base64,"
                            + base64.b64encode(buf.getvalue()).decode()
                        },
                    }
                ]
            }
        ]
    )


def learned(v):
    out = []
    for r in c.execute(
        "select i.attr,x.v from items i join vectors x on x.iid=i.id where i.attr!='{}' and x.v is not null and i.fid not in ("
        + NO_VISION
        + ") order by i.id desc limit 500",
        [vision_exclusions()],
    ):
        feedback = json.loads(r[0])
        score = float(np.frombuffer(r[1], dtype="f") @ v)
        if score > 0.78:
            out.append((score, feedback))
    return sorted(out, key=lambda x: -x[0])


def store(i, v, Q):
    scores = Q @ v
    best = int(scores.argmax())
    label = labels[best]
    score = float(scores[best])
    if c.execute("select 1 from settings where k='has_feedback'").fetchone():
        for s, a in learned(v):
            if a.get("accept"):
                label = a["accept"]
                score = s
                break
            if a.get("reject") == label:
                label = None
                break
    c.execute(
        "insert or replace into vectors values(?,?,?,?)", (i, v.tobytes(), label, score)
    )
    c.commit()


def seed():
    data = np.load(M / "q4crop.npz")
    for n, v in zip(json.loads((M / "names.json").read_text()), data["vectors"]):
        r = (
            c.execute("select id from items where name=?", (n,)).fetchone()
            or c.execute(
                "select id from items where member=-1 and name like ?", ("%/" + n,)
            ).fetchone()
        )
        if r:
            store(r[0], v, data["queries"][0])
    print(c.execute("select count(*) from vectors").fetchone()[0])


def rank(v):
    best = []
    cur = c.execute(
        "select v.iid,v.v from vectors v join items i on v.iid=i.id join files f on i.fid=f.id where f.state='live' and v.v is not null and i.fid not in ("
        + NO_VISION
        + ")",
        [vision_exclusions()],
    )
    while rows := cur.fetchmany(4096):
        scores = (
            np.frombuffer(b"".join(r[1] for r in rows), dtype="f").reshape(-1, 768) @ v
        )
        best = sorted(
            best + [(float(scores[j]), rows[j][0]) for j in scores.argsort()[-120:]],
            reverse=True,
        )[:120]
    return [i for s, i in best]


def ask(payload):
    if payload.get("image"):
        raw = base64.b64decode(payload["image"], validate=True)
        im = Image.open(io.BytesIO(raw))
        if im.width * im.height > 25000000:
            raise ValueError()
        v = picture(im)
    elif payload.get("id"):
        i = int(payload["id"])
        if c.execute(
            "select 1 from items where id=? and fid in (" + NO_VISION + ")",
            [i, vision_exclusions()],
        ).fetchone():
            raise ValueError("Image processing excluded by creator terms")
        r = c.execute("select v from vectors where iid=?", (i,)).fetchone()
        v = (
            np.frombuffer(r[0], dtype="f")
            if r and r[0]
            else picture(Image.open(make(item(i), "thumb")))
        )
    else:
        v = query(payload["text"])
    return dict(ids=rank(v))


def index_text(r):
    e = r["ext"]
    p = extract(r)
    i = r["id"]
    if e == "pdf":
        count = json.loads(make(r, "document").read_text())["pages"]
        for start in range(1, min(20000, count) + 1, 24):
            end = min(count, start + 23)
            txt = (
                isolated(
                    p,
                    [
                        "pdftotext",
                        "-f",
                        str(start),
                        "-l",
                        str(end),
                        "-enc",
                        "UTF-8",
                        "/input",
                        "-",
                    ],
                )
                .decode(errors="replace")
                .split("\f")
            )
            for n in range(start, end + 1):
                body = txt[n - start] if n - start < len(txt) else ""
                if len(body.strip()) < 28:
                    try:
                        body = isolated(
                            make(r, "page", n),
                            ["tesseract", "/input", "stdout", "-l", "eng+ukr"],
                        ).decode(errors="replace")
                    except Exception:
                        pass
                c.execute("insert into pages values(?,?,?)", (i, n, body[:100000]))
                c.commit()
    else:
        c.execute(
            "insert into pages values(?,?,?)",
            (i, 1, json.loads(make(r, "document").read_text())["description"]),
        )


def pair(r, other):
    # Compare visible pixels and transparency independently, keep a strict alpha requirement.
    a = photo(r, extract(r)).convert("RGBA")
    b = photo(other, extract(other)).convert("RGBA")
    if (
        a.size != b.size
        or ImageChops.difference(a.getchannel("A"), b.getchannel("A")).getbbox()
    ):
        return 0
    from PIL import ImageStat

    err = ImageStat.Stat(
        ImageChops.difference(a.convert("RGBa"), b.convert("RGBa"))
    ).rms
    return int(max(err) < 4)


def loop(k):
    Q = np.load(M / "q4crop.npz")["queries"][0]
    while True:
        if setting("config", {}).get(k) is False:
            job(k, "paused", "Paused by owner")
            time.sleep(20)
            continue
        sql, table = {
            "text": (
                "select i.id,0 from items i left join processed p on p.iid=i.id where p.iid is null and i.ext in ('pdf','txt','md','docx','epub','csv','odt','xlsx','rtf')",
                "processed",
            ),
            "pairs": (
                "select i.id,o.id from items i join items o on o.grp=i.grp and o.ext='webp' left join checks h on i.id=h.iid where h.iid is null and i.ext='png'",
                "checks",
            ),
            "vision": (
                "select i.id,0 from items i left join vectors v on i.id=v.iid where v.iid is null and i.ext in ('png','jpg','webp','jpeg') order by i.member>=0,i.kind!='Maps',i.ext='webp',i.id",
                "vectors",
            ),
        }[k]
        # Prioritize loose files, then maps. Work in bounded windows.
        sql = sql.replace(
            "where ", "where i.fid in (select id from files where state='live') and ", 1
        )
        args = []
        if k == "vision":
            sql = sql.replace(
                "where ", "where i.fid not in (" + NO_VISION + ") and ", 1
            )
            args = [vision_exclusions()]
        todo = c.execute(sql + " limit 300", args).fetchall()
        if not todo:
            job(k, "ready", "Up to date")
            time.sleep(180)
            continue
        for idx, (i, j) in enumerate(todo):
            if setting("config", {}).get(k) is False:
                break
            if shutil.disk_usage(B).free < 12 * 1024**3:
                job(k, "paused", "Low disk space")
                time.sleep(120)
                break
            try:
                r = item(i)
                if k == "vision":
                    same = c.execute(
                        "select v.v from checks h join vectors v on v.iid=h.iid where h.other=? and h.match=1 and v.v is not null",
                        (i,),
                    ).fetchone()
                    v = (
                        np.frombuffer(same[0], dtype="f")
                        if same
                        else picture(photo(r, extract(r)))
                    )
                    store(i, v, Q)
                elif k == "text":
                    c.execute("delete from pages where iid=?", (i,))
                    c.commit()
                    index_text(r)
                    c.execute("insert into processed values(?,'ok')", (i,))
                else:
                    yes = pair(r, item(j))
                    c.execute(
                        "insert or replace into checks values(?,?,?)", (i, j, yes)
                    )
            except requests.RequestException:
                job(k, "waiting", "Local model offline")
                time.sleep(30)
                break
            except Exception as e:
                print(k, i, type(e).__name__, flush=True)
                c.execute("insert or replace into " + table + "(iid) values(?)", (i,))
            c.commit()
            if idx % 8 == 0:
                n = c.execute("select count(*) from " + table).fetchone()[0]
                job(k, "running", f"{n:,} assessed")
            time.sleep(0.06 if k == "pairs" else 0.15)


if __name__ == "__main__":
    if sys.argv[1] == "seed":
        seed()
    elif sys.argv[1] == "ask":
        print(json.dumps(ask(json.load(sys.stdin))))
    else:
        loop(sys.argv[1])
