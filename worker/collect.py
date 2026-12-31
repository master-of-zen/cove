"""Resumable free-file pass. Parallel network readers, one catalogue writer."""

from queue import Queue

import libarchive
from review import *

RESULTS = OUT / "files"
RESULTS.mkdir(exist_ok=True)
events = Queue(maxsize=10)
music = re.compile(
    r"\b(?:music\w*|soundtrack\w*|album|songs?|ost|bgm|ambient tracks?|музик\w*|orchestral|symphony|chiptune|playlist|synthwave|lofi|beats|themes? song)\b",
    re.I,
)
module = re.compile(r"foundry|fvtt|vtt.module|module\.json", re.I)
passive = (
    img
    | books
    | misc
    | models
    | {
        "ini",
        "url",
        "license",
        "licence",
        "ase",
        "pat",
        "pal",
        "gpl",
        "abr",
        "procreate",
        "tmx",
        "tsx",
        "tiled-project",
        "tileset",
        "aseprite",
        "pdn",
        "psb",
        "jpeg",
        "jfif",
        "ora",
        "webp",
        "heic",
        "unitypackage",
        "yml",
        "xml",
        "css",
        "eps",
        "ai",
        "ps",
        "ldtk",
        "dungeondraft_tags",
        "brush",
        "piskel",
        "pixil",
        "xcf",
        "pspimage",
        "b64",
        "hex",
        "vsdx",
    }
)


def reason(o, fn, ev):
    t = o["title"] + " " + fn
    e = ext(fn)
    if (
        music.search(t)
        or e in audio | video
        or re.search("mp3|wav|audio|ogg|flac", o["method"], re.I)
        and e not in img | books
    ):
        return "Music or uncertain audio"
    if e not in img | books and (
        "Audio" in o["category"]
        and re.search(
            r"\b(?:music|mp3|soundtracks?|tracks?|songs?|sound effects|ambience|audio|sfx)\b",
            ev.get("text", "")[:1600],
            re.I,
        )
        or re.search(r"\bmusic\b", o["creator"], re.I)
    ):
        return "Audio review"
    if module.search(t) and e not in img | books:
        return "VTT module review"
    if e and e not in passive | archives:
        return "Review format"


def inspect_file(p, fn, additional=(), *, compendium=False):
    e = ext(fn)
    if e not in passive | archives | set(additional):
        with p.open("rb") as f:
            raw = f.read(32)
        for header, suffix in [
            (b"%PDF", "pdf"),
            (b"GIF89a", "gif"),
            (b"GIF87a", "gif"),
            (b"PK\x03\x04", "zip"),
            (b"\x89PNG", "png"),
            (b"\xff\xd8", "jpg"),
            (b"Rar!", "rar"),
            (b"7z\xbc", "7z"),
        ]:
            if raw.startswith(header):
                e = suffix
                fn += "." + e
                break
        else:
            raise Hold("Unrecognized file")
    if e not in archives:
        validate(p, e)
        return fn
    size = 0
    count = 0
    if e == "zip":
        with zipfile.ZipFile(p) as z:
            for m in z.infolist():
                n = m.filename
                if m.is_dir():
                    continue
                if (
                    not n
                    or n.startswith(("/", "\\"))
                    or ".." in re.split(r"[/\\]", n)
                    or (not compendium and n.lower().endswith("module.json"))
                    or m.flag_bits & 1
                    or (m.external_attr >> 16) & 0o170000 == 0o120000
                ):
                    raise Hold("Unsafe member or module")
                if n.startswith("__MACOSX/") or Path(n).name.lower() in (
                    ".ds_store",
                    "thumbs.db",
                ):
                    continue
                if (
                    ext(n) not in passive
                    and ext(n) not in additional
                    and Path(n).name.lower()
                    not in ("license", "licence", "readme", "credits", "copyright")
                ):
                    raise Hold("Archive review: " + ext(n)[:20])
                count += 1
                size += m.file_size
                if size > 8 * 1024**3 or count > 100000:
                    raise Hold("Archive limits")
            if not count or z.testzip():
                raise Hold("Invalid ZIP")
        return fn
    with libarchive.file_reader(str(p)) as ar:
        for m in ar:
            if m.isdir:
                continue
            n = m.pathname
            if (
                not n
                or not m.isfile
                or n.startswith(("/", "\\"))
                or ".." in re.split(r"[/\\]", n)
                or module.search(n)
                and n.lower().endswith("module.json")
            ):
                raise Hold("Unsafe member or module")
            if not allowed(n) and (
                n.startswith("__MACOSX/") or Path(n).name in (".DS_Store", "Thumbs.db")
            ):
                continue
            if (
                ext(n) not in passive
                and ext(n) not in additional
                and Path(n).name.lower()
                not in (
                    "license",
                    "licence",
                    "readme",
                    "credits",
                    "copyright",
                    "thumbs.db",
                    ".ds_store",
                )
            ):
                raise Hold("Archive review: " + ext(n)[:20])
            count += 1
            size += m.size
            if size > 8 * 1024**3 or count > 100000:
                raise Hold("Archive limits")
            for block in m.get_blocks():
                pass
    if not count:
        raise Hold("Empty archive")
    return fn


def fetch(o, known):
    k = o["id"]
    u = o["url"]
    ev = json.loads((PAGES / (k + ".json")).read_text())
    results = []
    try:
        if ev.get("status") != 200 or not any(
            x.lower() in ("download now", "download or claim", "contribute now")
            for x in ev.get("buttons", [])
        ):
            raise Hold("No verified free button")
        if (
            music.search(o["title"])
            or re.search("mp3|wav|ogg|flac", o["method"], re.I)
            and not re.search("png|pdf|jpg", o["method"], re.I)
        ):
            raise Hold("Music or uncertain audio")
        with requests.Session() as s:
            for fid, fn, b, page_url in free(s, u):
                key = k + ":" + fid
                if key in known:
                    results.append([fn, "Tracked"])
                    continue
                p = STAGE / (hashlib.sha256(key.encode()).hexdigest() + ".part")
                try:
                    hold = reason(o, fn, ev)
                    if hold:
                        raise Hold(hold)
                    h = transfer(s, button(s, u, fid, b, page_url), p)
                    fn = inspect_file(p, fn)
                    events.put(("save", o, key, fn, p, h))
                    results.append([fn, "Transferred"])
                except Exception as e:
                    err = why(e)
                    results.append([fn, err])
                    events.put(("issue", o, key, fn, err))
                    if isinstance(e, Hold) and not err.startswith("HTTP"):
                        p.unlink(missing_ok=True)
                    if err.startswith(("HTTP 429", "HTTP 403", "HTTP 401")):
                        raise
                time.sleep(0.38)
    except Exception as e:
        status = why(e)
        if status == "No public files" and "Download or claim" in ev.get("buttons", []):
            status = "Claim required or no anonymous files"
        results.append(["", status])
    events.put(("done", o, results))


def collect():
    lock = (B / "run/fetch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    c.execute("pragma busy_timeout=180000")
    setup()
    resume()
    known = {
        r[0]
        for r in c.execute(
            "select s.id from sources s join files f on f.id=s.fid where f.state='live'"
        )
    }
    todo = [
        o
        for o in listings()
        if o["channel"] == "itch.io" and not (RESULTS / (o["id"] + ".json")).exists()
    ]
    hashes = {
        r[0]: r[1] for r in c.execute("select hash,path from files where state='live'")
    }
    pending = {}
    last = 0
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        while todo or pending:
            if len(pending) < 3 and time.monotonic() - last > 0.65:
                for o in todo:
                    if (PAGES / (o["id"] + ".json")).exists() and o[
                        "creator"
                    ] not in pending:
                        todo.remove(o)
                        pending[o["creator"]] = pool.submit(fetch, o, known)
                        last = time.monotonic()
                        break
            for f in pending.values():
                if f.done():
                    f.result()
            if events.empty():
                if (
                    not pending
                    and todo
                    and not any((PAGES / (x["id"] + ".json")).exists() for x in todo)
                ):
                    break
                time.sleep(0.08)
                continue
            kind, o, *data = events.get()
            if kind == "done":
                pending.pop(o["creator"]).result()
                record(RESULTS / (o["id"] + ".json"), data[0])
                print(
                    o["id"],
                    len(todo),
                    collections.Counter(x[1] for x in data[0]).most_common(3),
                    flush=True,
                )
                if any(x[1] == "HTTP 429" for x in data[0]):
                    time.sleep(90)
            elif kind == "issue":
                key, fn, err = data
                log(note(o, key, err, filename=fn))
            else:
                key, fn, p, h = data
                try:
                    if (
                        h in hashes
                        and not c.execute(
                            "select 1 from files where hash=? and state='live'", [h]
                        ).fetchone()
                    ):
                        src = safe(hashes[h])
                        if not src.exists() or digest(src) != h:
                            raise Hold("Duplicate needs review")
                        log(
                            note(
                                o,
                                key,
                                "Duplicate",
                                path=str(src.relative_to(ROOT / "TTRPG")),
                                size=p.stat().st_size,
                                sha=h,
                            )
                        )
                        p.unlink()
                    else:
                        dest = commit(o, key, fn, p, h)
                        hashes[h] = str(dest.relative_to(ROOT))
                except Hold as e:
                    log(note(o, key, why(e), filename=fn))


if __name__ == "__main__":
    collect()
