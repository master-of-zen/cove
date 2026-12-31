"""Single-writer, no checkout or credentials. Originals and partials stay on the NAS."""

from catalog import *
from itch import *
import csv

FORM = AC / "records.jsonl"
STAGE = B / "staging"
STAGE.mkdir(exist_ok=True)
EXPORT = B / "exports"
EXPORT.mkdir(exist_ok=True)
sources = [
    (
        "coc-investigators",
        "coc",
        "Investigator sheets",
        "https://www.chaosium.com/cthulhu-character-sheets/",
        "Call of Cthulhu",
    ),
    (
        "coc-adventures",
        "coc",
        "Free adventures",
        "https://www.chaosium.com/cthulhu-adventures/",
        "Call of Cthulhu",
    ),
    (
        "dnd-sheets",
        "srd",
        "D&D character sheets",
        "https://www.dndbeyond.com/resources/1779-d-d-character-sheets",
        "D&D 5e",
    ),
]


def setup():
    c.executescript("""create table if not exists attempts(id text primary key,tries int,why text,ts int);
 create table if not exists suppressed(hash text primary key);
 create table if not exists pending(id text primary key,event text);""")
    for oid, ref, name, u, system in sources:
        row = c.execute("select info from offers where id=?", [ref]).fetchone()
        if not row:
            continue
        o = json.loads(row[0])
        new = dict(
            id=oid,
            cid=o["cid"],
            creator=o["creator"],
            title=name,
            url=u,
            price=0,
            channel="Direct",
            system=system,
            genre="Fantasy" if ref == "srd" else "Horror",
            category="Adventures" if "adventures" in oid else "Books",
            language="English",
            method="Free PDFs",
            keep="Check publisher terms",
            picture=o["picture"],
        )
        c.execute(
            "insert or ignore into offers values(?,?,?)",
            (oid, o["creator"], json.dumps(new)),
        )
    c.commit()


def clean(s):
    return (
        norm(" ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", s).split()))
        .encode()[:154]
        .decode(errors="ignore")
        .strip(" .")
        or "Unknown"
    )


def entries():
    with FORM.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def log(row):
    with FORM.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def note(o, key, status, **more):
    return dict(
        id=key,
        time=time.strftime("%Y-%m-%d %H:%M:%S %z"),
        creator=o["creator"],
        source=o["url"],
        title=o["title"],
        status=status,
        **more,
    )


def transfer(s, u, p):
    offset = p.stat().st_size if p.exists() else 0
    headers = {"Accept-Encoding": "identity"}
    et = p.with_suffix(".etag")
    if offset and et.exists():
        headers.update(Range=f"bytes={offset}-", **{"If-Range": et.read_text()})
    with s.get(
        u, headers=headers, stream=True, timeout=(12, 55), allow_redirects=False
    ) as r:
        if r.status_code == 206:
            if not headers.get("Range") or not r.headers.get(
                "Content-Range", ""
            ).startswith(f"bytes {offset}-"):
                raise Hold("Partial response")
        elif r.status_code == 200:
            offset = 0
            et.unlink(missing_ok=True)
            if r.headers.get("ETag"):
                et.write_text(r.headers["ETag"])
        else:
            raise Hold("HTTP " + str(r.status_code))
        if "text/html" in r.headers.get("Content-Type", ""):
            raise Hold("Manual page")
        h = hashlib.sha256()
        if offset:
            with p.open("rb") as f:
                while b := f.read(262144):
                    h.update(b)
        with p.open("ab" if offset else "wb") as dst:
            for b in r.iter_content(262144):
                if (
                    dst.tell() + len(b) > 2**31
                    or shutil.disk_usage(B).free < 12 * 1024**3
                ):
                    raise Hold("Size or free space limit")
                h.update(b)
                dst.write(b)
            dst.flush()
            os.fsync(dst.fileno())
            if r.headers.get("Content-Length") and dst.tell() != offset + int(
                r.headers["Content-Length"]
            ):
                raise Hold("Partial response")
        if (
            r.status_code == 206
            and str(dst.tell() if not dst.closed else p.stat().st_size)
            != r.headers["Content-Range"].split("/")[-1]
        ):
            raise Hold("Partial response")
    if digest(p) != h.hexdigest():
        raise Hold("Checksum mismatch")
    et.unlink(missing_ok=True)
    return h.hexdigest()


def reject(name, o):
    if re.search(
        "music|soundtrack|album|song|audio|ambient|mp3|wav|ogg|музик|orchestral|symphony",
        name + " " + o["title"] + " " + o.get("category", ""),
        re.I,
    ):
        return "Music or uncertain audio"
    if ext(name) not in (
        "jpg",
        "jpeg",
        "png",
        "webp",
        "gif",
        "pdf",
        "zip",
        "txt",
        "md",
        "csv",
        "dd2vtt",
        "uvtt",
    ):
        return "Review format"
    if ext(name) == "zip" and re.search(
        "foundry|fvtt|vtt.module|module", name + " " + o["title"], re.I
    ):
        return "Module held for floor, variant and resolution comparison"


def validate(p, e):
    with p.open("rb") as f:
        magic = f.read(512).lower()
        if (
            len(magic) < 16
            or magic.startswith(b"mz")
            or b"<html" in magic
            or b"<!doctype html" in magic
        ):
            raise Hold("Invalid file")
        if e == "pdf":
            f.seek(max(0, p.stat().st_size - 4096))
            if b"%pdf" not in magic or b"%%EOF" not in f.read():
                raise Hold("Invalid PDF")
    if e in img:
        from PIL import Image

        with Image.open(p) as im:
            im.verify()
    if e == "zip":
        with zipfile.ZipFile(p) as z:
            if sum(m.file_size for m in z.infolist()) > 8 * 1024**3:
                raise Hold("Archive size")
            for m in z.infolist():
                if not m.is_dir() and (
                    not allowed(m.filename)
                    or ext(m.filename) not in img | books | {"dd2vtt", "uvtt"}
                    or "module.json" in m.filename.lower()
                ):
                    raise Hold("Mixed content or VTT module")
            if z.testzip():
                raise Hold("Invalid ZIP")


def commit(o, key, fn, p, h):
    lock = (B / "run/index.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    if c.execute("select 1 from suppressed where hash=?", [h]).fetchone():
        raise Hold("Suppressed by owner")
    old = c.execute(
        "select * from files where hash=? and state='live' limit 1", [h]
    ).fetchone()
    if old:
        dest = readfile(old)
    else:
        folder = "itch.io" if o["channel"] == "itch.io" else "Games"
        dest = safe(
            "/".join(
                [
                    "TTRPG",
                    folder,
                    clean(o["creator"]),
                    clean(o["title"]),
                    clean(Path(fn).stem) + "." + ext(fn),
                ]
            )
        )
        if dest.exists() and digest(dest) != h:
            dest = dest.with_name(dest.stem + "-" + h[:10] + dest.suffix)
        dest.parent.mkdir(exist_ok=True, parents=True)
        if dest.exists() and digest(dest) != h:
            raise Hold("Name conflict")
    event = note(
        o,
        key,
        "Duplicate" if old else "Saved",
        path=str(dest.relative_to(ROOT / "TTRPG"))
        if dest.is_relative_to(ROOT / "TTRPG")
        else str(dest.relative_to(ROOT)),
        sha=h,
        size=p.stat().st_size,
    )
    c.execute(
        "insert or replace into pending values(?,?)",
        [
            key,
            json.dumps(
                dict(event=event, path=str(dest.relative_to(ROOT)), temp=p.name)
            ),
        ],
    )
    c.commit()
    if not dest.exists():
        os.link(p, dest)
    log(event)
    p.unlink(missing_ok=True)
    c.execute("delete from pending where id=?", [key])
    c.commit()
    return dest


def resume():
    known = {r["id"] for r in entries() if r.get("sha")}
    for key, raw in c.execute("select * from pending").fetchall():
        v = json.loads(raw)
        p = safe(v["path"])
        tmp = STAGE / v["temp"]
        ev = v["event"]
        if not p.exists() and tmp.exists() and digest(tmp) == ev["sha"]:
            os.link(tmp, p)
        if not p.exists() or digest(p) != ev["sha"]:
            raise Hold("Review interrupted import")
        if key not in known:
            log(ev)
        tmp.unlink(missing_ok=True)
        c.execute("delete from pending where id=?", [key])
        c.commit()


def candidates(o, s):
    u = o["url"]
    if o["channel"] == "itch.io":
        for fid, fn, b, page in free(s, u):
            yield o["id"] + ":" + fid, fn, lambda: button(s, u, fid, b, page)
    else:
        b = bs4.BeautifulSoup(
            check(s.get(u, timeout=20, allow_redirects=False)).content, "html.parser"
        )
        for a in b.select("a[href]"):
            v = url.urljoin(u, a["href"])
            parts = url.urlsplit(v)
            if (
                parts.scheme != "https"
                or parts.hostname
                not in (
                    "www.chaosium.com",
                    "downloads.chaosium.com",
                    "media.dndbeyond.com",
                )
                or not parts.path.lower().endswith(".pdf")
            ):
                continue
            yield (
                o["id"] + ":" + hashlib.sha256(v.encode()).hexdigest()[:16],
                url.unquote(parts.path.split("/")[-1]),
                lambda: v,
            )


def why(e):
    return str(e) if isinstance(e, Hold) else type(e).__name__


def run(o):
    known = {r["id"] for r in entries() if r.get("sha")}
    with requests.Session() as s:
        count = 0
        for key, fn, get in candidates(o, s):
            count += 1
            if key in known:
                continue
            p = STAGE / (hashlib.sha256(key.encode()).hexdigest() + ".part")
            try:
                reason = reject(fn, o)
                if reason:
                    raise Hold(reason)
                h = transfer(s, get(), p)
                validate(p, ext(fn))
                commit(o, key, fn, p, h)
                known.add(key)
            except Exception as e:
                log(note(o, key, why(e), filename=fn))
                if why(e).startswith("HTTP") or isinstance(
                    e, requests.RequestException
                ):
                    raise
                p.unlink(missing_ok=True)
            time.sleep(2)
        if not count:
            raise Hold("No free documents")


def process(o):
    try:
        run(o)
        result = "Checked"
    except Exception as e:
        result = why(e)
        log(note(o, o["id"], result))
    c.execute(
        "insert into attempts values(?,1,?,unixepoch()) on conflict(id) do update set tries=tries+1,why=excluded.why,ts=excluded.ts",
        [o["id"], result],
    )
    c.commit()
    job("fetch", "idle", o["title"][:100] + " · " + result)
    return result


def main(mode):
    lock = (B / "run/fetch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    setup()
    resume()
    if mode == "direct":
        for oid, *_ in sources:
            process(
                json.loads(
                    c.execute("select info from offers where id=?", [oid]).fetchone()[0]
                )
            )
            scan()
    elif mode == "loop":
        while True:
            cfg = setting("config", {})
            if not cfg.get("fetch", False):
                job("fetch", "paused", "Free source queue paused")
                time.sleep(60)
                continue
            todo = {
                x["id"]
                for x in entries()
                if x["status"] in ("ReadTimeout", "HTTPError")
            }
            rows = c.execute(
                "select o.id,info from offers o left join attempts a on o.id=a.id where coalesce(tries,0)<2 and coalesce(ts,0)<unixepoch()-3600 and coalesce(why,'') not in ('Checked','HTTP 403','HTTP 401') and json_extract(info,'$.price')=0 and json_extract(info,'$.channel')='itch.io' order by json_extract(info,'$.language') like '%Ukrainian%' desc, json_extract(info,'$.category') like '%Maps%' desc"
            )
            o = next(
                (
                    json.loads(raw)
                    for k, raw in rows
                    if k in todo
                    and not re.search(
                        "music|audio|soundtrack|album|ambient|song|музик", raw, re.I
                    )
                ),
                None,
            )
            if not o:
                job("fetch", "idle", "No eligible retries")
                time.sleep(300)
                continue
            result = process(o)
            if (
                result.startswith("HTTP")
                or "Timeout" in result
                or result in ("Manual checkout", "Manual download")
            ):
                c.execute(
                    """insert into settings values('config','{"fetch":false}') on conflict(k) do update set v=json_set(v,'$.fetch',json('false'))"""
                )
                c.commit()
                job("fetch", "blocked", result + " · review before resuming")
            time.sleep(8)


if __name__ == "__main__":
    main(sys.argv[1])
