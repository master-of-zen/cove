"""NAS-only importer. One physical file can back multiple catalogue offers."""

import os, sys, pathlib, json, hashlib, sqlite3, time, re, shutil, zipfile, collections, fcntl, unicodedata, io, subprocess
from pathlib import Path

B = Path(os.environ["B"]).resolve()
ROOT = B.parent
WF = ROOT / "TTRPG/Wayfinder"
AC = WF / "acquisition"
DATA = B / "data"


def connect():
    c = sqlite3.connect(DATA / "atlas.db", timeout=20)
    c.row_factory = sqlite3.Row
    c.executescript(
        "pragma temp_store=memory;pragma journal_mode=WAL;pragma synchronous=normal;pragma foreign_keys=on;"
    )
    return c


c = connect()


def init():
    c.executescript("""
 create table if not exists settings(k text primary key,v text);
 create table if not exists files(id integer primary key,path text unique,hash text,bytes integer,mtime integer,state text,issue text default '');
 create index if not exists hashes on files(hash);
 create table if not exists offers(id text primary key,creator text,info text);
 create table if not exists sources(id text primary key,offer text,fid integer,history text);
 create index if not exists refs on sources(fid);
 create index if not exists offerref on sources(offer);
 create table if not exists items(id integer primary key, fid integer,member integer default -1, name text,title text,kind text,ext text,size integer,who text,pack text,offer text,grp text,variant text,words text,attr text default '{}',edited text default '{}',stamp integer,unique(fid,member));
 create index if not exists kinds on items(kind,id);
 create index if not exists groups_ on items(grp);
 create index if not exists variants on items(variant);
 create index if not exists own on items(offer);
 create index if not exists filenames on items(name);
 create virtual table if not exists search using fts5(title,words,tokenize='unicode61 remove_diacritics 2');
 create trigger if not exists item_del after delete on items begin delete from search where rowid=old.id; end;
 create trigger if not exists item_in after insert on items begin insert into search(rowid,title,words) values(new.id,new.title,new.words); end;
 create trigger if not exists item_up after update of words,title on items begin delete from search where rowid=old.id; insert into search(rowid,title,words) values(new.id,new.title,new.words); end;
 create table if not exists journal(id integer primary key,ts int,op text,detail text);
 create table if not exists jobs(k text primary key,state text,note text,ts int);
 create index if not exists stamp on items(stamp desc,id);
 create index if not exists original on items(member,stamp desc,id);
 create index if not exists filterkind on items(kind,fid);
 create index if not exists touched on items(id) where edited!='{}';
 create index if not exists bykind on items(kind,stamp desc,id);
 create index if not exists formats on items(ext,id);
 create index if not exists packs on items(who,pack);
 create virtual table if not exists pages using fts5(iid unindexed,page unindexed,body);
 create table if not exists processed(iid integer primary key,status text);
 create table if not exists vectors(iid integer primary key,v blob,label text,score real);
 create table if not exists checks(iid integer primary key,other int,match int);
 create index if not exists feedback on items(id) where attr!='{}';
 create index if not exists pairrev on checks(other);
 create index if not exists priority on items((member>=0),(kind!='Maps'),(ext='webp'),id);
 pragma user_version=2;
 """)


def job(k, state, note):
    c.execute(
        "insert or replace into jobs values(?,?,?,?)",
        (k, state, note, int(time.time())),
    )
    c.commit()


def setting(k, d=None):
    r = c.execute("select v from settings where k=?", (k,)).fetchone()
    return json.loads(r[0]) if r else d


def norm(s):
    return unicodedata.normalize("NFC", s)


def digest(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def allowed(s):
    parts = Path(s).parts
    return (
        bool(parts)
        and not Path(s).is_absolute()
        and not any(
            x.startswith(".")
            or x.casefold()
            in ("wayfinder", "cove", "node_modules", "__pycache__", "lost+found")
            for x in parts
        )
        and not (
            str(s).casefold()
            in {
                "ttrpg/" + x
                for x in (
                    "library.html",
                    "history.jsonl",
                    "downloads.csv",
                    "queue.csv",
                    "sha256sums",
                    "audit.txt",
                )
            }
        )
        and "\\" not in s
        and not re.search(r"[\x00-\x1f]", s)
    )


def safe(s):
    if not allowed(s):
        raise ValueError("Outside library")
    p = ROOT / s
    if p.resolve() != p:
        raise ValueError("Indirect path")
    return p


def readfile(r):
    if r["state"] != "live":
        raise FileNotFoundError()
    p = safe(r["path"])
    st = p.stat()
    if st.st_mtime_ns != r["mtime"] or st.st_size != r["bytes"]:
        raise ValueError("File changed, rescan required")
    return p


archives = {"zip", "rar", "7z"}
img = {"jpeg", "jpg", "png", "webp", "gif", "avif", "bmp", "tif", "tiff", "psd"}
video = {"mp4", "mkv", "webm", "mov"}
audio = {"mp3", "flac", "wav", "m4a", "ogg", "opus"}
models = {"stl", "obj", "glb", "gltf", "3mf", "ply"}
books = {"epub", "pdf", "txt", "md", "odt", "docx", "rtf", "xlsx", "csv"}
misc = {
    "woff",
    "woff2",
    "sut",
    "aep",
    "afdesign",
    "afphoto",
    "aftemplate",
    "indd",
    "idml",
    "indt",
    "mtl",
    "lcp",
    "unitypackage",
    "ora",
    "psb",
    "abr",
    "pal",
    "pat",
    "gpl",
    "procreate",
    "tmx",
    "tsx",
    "ase",
    "pixil",
    "piskel",
    "brush",
    "eps",
    "ai",
    "ldtk",
    "hex",
    "pdn",
    "pspimage",
    "jfif",
    "heic",
    "vsdx",
    "dungeondraft_tags",
    "json",
    "svg",
    "dd2vtt",
    "uvtt",
    "dungeondraft_map",
    "dungeondraft_pack",
    "kra",
    "clip",
    "aseprite",
    "ttf",
    "otf",
    "module",
    "afpub",
    "xcf",
    "map",
    "db",
    "ldb",
}


def ext(n):
    return n.rsplit(".", 1)[-1].lower() if "." in n else ""


def category(n, e, cat):
    name = n.lower()
    if e in archives:
        return "Packs"
    if e in audio:
        return "Audio"
    if e in models:
        return "3D models"
    if (
        "foundry" in name
        or name.endswith("module.json")
        or e in ("db", "ldb", "module")
    ):
        return "Foundry"
    if e in books:
        return (
            "Adventures"
            if "Adventures" in cat
            or re.search("adventure|one.shot|scenario|пригода", name)
            else "Books"
        )
    if "token" in name or "Tokens" in cat:
        return "Tokens"
    if (
        e in ("dd2vtt", "uvtt", "dungeondraft_map")
        or "Maps" in cat
        or re.search(r"battle.?map|gridless|gridded|map[s /_]", name)
    ):
        return "Maps"
    return "Assets"


def words(s):
    return re.sub("[^\\w]+|_", " ", s.lower()).strip()


def rows(fid, members, info, stamp):
    who, pack, offer, meta = info
    cat = meta.get("category", "")
    suffix = " ".join(
        str(meta.get(k, ""))
        for k in ("genre", "language", "system", "category", "version")
    )
    for idx, n, size in members:
        e = ext(n)
        if idx >= 0 and (
            not allowed(n)
            or e not in img | video | audio | models | books | misc | archives
            or "__MACOSX/" in n
        ):
            continue
        stem = Path(n).stem
        title = stem.replace("_", " ").strip()
        kind = category(n, e, cat)
        if idx < 0:
            if who in {"2-Minute Tabletop", "Tom Cartos"} and stem.startswith(
                pack + " · Battle Map · "
            ):
                kind = "Maps"
            kind = meta.get("fileKinds", {}).get(Path(n).name, kind)
        elif meta.get("printMaps") and e == "pdf":
            kind = "Maps"
        if idx >= 0:
            kind = meta.get("memberKinds", {}).get(n, kind)
        if who == "Game-icons.net" and idx >= 0 and e == "png":
            kind = "Assets"
        key = re.sub(
            r"^fa_(?:assets|tokens)(?:_webp)?/", "", n.rsplit(".", 1)[0].lower()
        )
        # A grouping hint only. Originals and per-file labels always remain distinct.
        grp = hashlib.blake2s((who + "|" + key).encode(), digest_size=12).hexdigest()
        variant = hashlib.blake2s(
            (
                who
                + "|"
                + re.sub(
                    r"\b(day|night|gridless|gridded|no grid|dusk|snow|winter|summer|spring|autumn|red|blue|green|\d+ppi)\b",
                    "",
                    words(key),
                ).strip()
            ).encode(),
            digest_size=12,
        ).hexdigest()
        yield (
            fid,
            idx,
            n,
            title,
            kind,
            e,
            size,
            who,
            pack,
            offer,
            grp,
            variant,
            words(f"{n} {who} {pack} {suffix} {kind}"),
            stamp,
        )


def insert(batch):
    c.executemany(
        "insert into items(fid,member,name,title,kind,ext,size,who,pack,offer,grp,variant,words,stamp) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        batch,
    )


def contents(p):
    if ext(p.name) == "zip":
        with zipfile.ZipFile(p) as z:
            for j, m in enumerate(z.infolist()):
                if (
                    not m.is_dir()
                    and not m.flag_bits & 1
                    and m.file_size <= 2**31
                    and m.file_size <= max(4096, m.compress_size * 500)
                ):
                    yield j, m.filename, m.file_size
    else:
        import libarchive

        with libarchive.file_reader(str(p)) as a:
            for j, m in enumerate(a):
                if m.isfile and m.size and m.size <= 2**31:
                    yield j, m.pathname, m.size


# Some source records describe a creator or membership rather than the files.
# Preserve those URLs for attribution and expose a separate stable download page.
DOWNLOAD_PAGES = {
    "iron": "https://shawn-tomkin.itch.io/ironsworn",
    "tta": "https://www.tabletopaudio.com/",
    "tril": "https://blog.trilemma.com/search/label/adventure",
    "pry": "https://www.patreon.com/cw/prihodnik/posts",
}


def update_download_pages():
    for key, url in DOWNLOAD_PAGES.items():
        c.execute(
            """update offers set info=json_set(info,'$.downloadUrl',?)
               where id=? and json_extract(info,'$.price')=0
               and json_extract(info,'$.downloadUrl') is not ?""",
            (url, key, url),
        )


def inventory():
    meta = {}
    for who in json.loads((WF / "source/catalogue.json").read_text())["creators"]:
        for o in who["offers"]:
            meta[o["id"]] = {
                **o,
                "creator": who["name"],
                "cid": who["id"],
                "picture": next(iter(who["pictures"]), ""),
            }
    if (
        not c.execute("select 1 from offers limit 1").fetchone()
        or setting("catalog_stamp") != (WF / "source/catalogue.json").stat().st_mtime_ns
    ):
        c.executemany(
            "insert or replace into offers values(?,?,?)",
            [
                (i, v["creator"], json.dumps(v, ensure_ascii=False))
                for i, v in meta.items()
            ],
        )
        c.execute(
            "insert or replace into settings values('catalog_stamp',?)",
            (str((WF / "source/catalogue.json").stat().st_mtime_ns),),
        )
    # Direct publisher collections outside the original Wayfinder catalogue.
    for offer in json.loads(Path("licenses/collections.json").read_text()):
        meta[offer["id"]] = offer
        c.execute("insert or ignore into offers values(?,?,?)",
                  (offer["id"], offer["creator"], json.dumps(offer,ensure_ascii=False)))
    update_download_pages()
    for r in c.execute(
        "select id,info from offers where id in ('coc-investigators','coc-adventures','dnd-sheets')"
    ):
        meta[r[0]] = json.loads(r[1])
    logs = collections.defaultdict(list)
    for line in (AC / "records.jsonl").read_text().splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("sha") and r.get("path"):
            logs[r["sha"]].append(r)
    c.commit()
    return meta, logs


def paths():
    def error(e):
        raise e

    for base, dirs, files in os.walk(ROOT, onerror=error):
        rel = Path(base).relative_to(ROOT)
        dirs[:] = [
            d
            for d in sorted(dirs)
            if allowed(str(rel / d)) and not (Path(base) / d).is_symlink()
        ]
        for name in sorted(files):
            s = str(rel / name)
            if (
                not allowed(s)
                or ext(s) not in img | video | audio | models | books | misc | archives
            ):
                continue
            p = ROOT / s
            if p.is_file() and not p.is_symlink():
                yield s


def scan(limit=None):
    init()
    lock = (B / "run/index.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    if not (ROOT / "TTRPG").is_dir() or not (WF / "source/catalogue.json").is_file():
        raise RuntimeError("Library unavailable")
    meta, logs = inventory()
    existing = {
        r["path"]: r for r in c.execute("select * from files where state!='trash'")
    }
    present = set(paths())
    pending = collections.defaultdict(list)
    for s, f in existing.items():
        if s not in present:
            pending[f["hash"]].append(f)
    job("index", "running", f"{len(present)} files")
    n = 0
    errors = 0
    for s in sorted(present, key=lambda x: (ext(x) in archives, ext(x) not in img, x)):
        p = safe(s)
        st = p.stat()
        old = existing.get(s)
        if (
            old
            and (old["bytes"], old["mtime"]) == (st.st_size, st.st_mtime_ns)
            and old["state"] == "live"
        ):
            continue
        if limit and n >= limit:
            return
        if st.st_mtime > time.time() - 4:
            continue
        h = digest(p)
        if st.st_mtime_ns != p.stat().st_mtime_ns:
            continue
        if not old and len(pending[h]) == 1:
            old = pending[h].pop()
            c.execute("update files set path=? where id=?", (s, old["id"]))
        if old and old["hash"] == h and old["state"] != "indexing":
            c.execute(
                "update files set state='live',mtime=? where id=?",
                (st.st_mtime_ns, old["id"]),
            )
            c.execute(
                "update items set name=?,title=? where fid=? and member=-1",
                (s, p.stem, old["id"]),
            )
            c.commit()
            continue
        if old:
            c.execute(
                "update files set path=?,state='missing' where id=?",
                (".replaced/" + str(old["id"]), old["id"]),
            )
        fid = c.execute(
            "insert into files(path,hash,bytes,mtime,state) values(?,?,?,?,'indexing')",
            (s, h, st.st_size, st.st_mtime_ns),
        ).lastrowid
        refs = logs.get(h, [])
        if refs:
            r = refs[0]
            oid = r["id"].split(":")[0]
            info = (r["creator"], r["title"], oid, meta.get(oid, {}))
            for ref in refs:
                c.execute(
                    "insert or replace into sources values(?,?,?,?)",
                    (
                        ref["id"],
                        ref["id"].split(":")[0],
                        fid,
                        json.dumps(ref, ensure_ascii=False),
                    ),
                )
        else:
            info = ("Local", p.parent.name, "", {})
        insert(rows(fid, [(-1, s, st.st_size)], info, int(st.st_mtime)))
        issue = ""
        if ext(s) in archives:
            try:
                batch = []
                for item in rows(fid, contents(p), info, int(st.st_mtime)):
                    batch.append(item)
                    if len(batch) >= 2000:
                        insert(batch)
                        batch = []
                        c.commit()
                insert(batch)
            except Exception as e:
                issue = type(e).__name__
                errors += 1
                print(s, issue, flush=True)
        c.execute("update files set state='live',issue=? where id=?", (issue, fid))
        n += 1
        c.commit()
        if n % 25 == 0 or ext(s) in archives:
            job("index", "running", f"{n} updated • {p.name}")
    for missing in pending.values():
        for f in missing:
            c.execute("update files set state='missing' where id=?", (f["id"],))
    # New source aliases for a known digest may arrive without a changed file.
    for h, refs in logs.items():
        fid = c.execute(
            "select id from files where hash=? and state='live' limit 1", [h]
        ).fetchone()
        if fid:
            for ref in refs:
                c.execute(
                    "insert or ignore into sources values(?,?,?,?)",
                    (
                        ref["id"],
                        ref["id"].split(":")[0],
                        fid[0],
                        json.dumps(ref, ensure_ascii=False),
                    ),
                )
    c.commit()
    from map_tags import refresh

    refresh(c)
    import map_sets
    map_sets.refresh(c)
    job(
        "index",
        "ready",
        f"{len(present)} files • {n} updated • {errors} archive issues",
    )


if __name__ == "__main__":
    scan(int(sys.argv[1]) if len(sys.argv) > 1 else None)
