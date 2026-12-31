"""Build an isolated public snapshot. The only input authority is a reviewed hash list."""

from pathlib import Path
import os, sys, time, sqlite3, hashlib, json, shutil, subprocess, tempfile, re, zipfile
from urllib.parse import urlsplit

HOME = Path(os.environ["B"]).resolve()
OUT = HOME / "open"
OUT.mkdir(exist_ok=True, mode=0o700)
stage = Path(tempfile.mkdtemp(prefix="edition-", dir=OUT))
os.environ["B"] = str(stage / ".atlas")
for d in ("data", "run", "cache", "tess"):
    (stage / ".atlas" / d).mkdir(parents=True)
import catalog as lib
from media import item, make

src = sqlite3.connect((HOME / "data/atlas.db").as_uri() + "?mode=ro", uri=True)
src.row_factory = sqlite3.Row
db = lib.c
CODES = {"by/4.0", "by-nc/3.0", "by-sa/3.0", "by-nc/4.0", "by-nc-nd/4.0"}


def add(g):
    h = g["sha256"]
    name = g["name"]
    code = g["licence"]
    if not (
        re.fullmatch("[a-f0-9]{64}", h)
        and lib.allowed(name)
        and Path(name).name == name
        and lib.ext(name) in ("pdf", "zip")
        and code in CODES
        and g["credit"].strip()
        and g["evidence"].strip()
        and urlsplit(g["source"]).scheme == "https"
        and urlsplit(g["source"]).hostname
    ):
        raise ValueError("Incomplete public grant")
    f = src.execute("select * from files where hash=? and state='live'", [h]).fetchone()
    if not f:
        print("No live original for", name)
        return
    p = HOME.parent / f["path"]
    if not lib.allowed(f["path"]) or p.resolve() != p or not p.is_file():
        raise ValueError("Unsafe original")
    fid = f["id"]
    dest = lib.safe("/".join([g["creator"], g["collection"], name]))
    dest.parent.mkdir(exist_ok=True, parents=True)
    if dest.exists():
        raise ValueError("Duplicate name")
    subprocess.run(["cp", "--reflink=auto", "--", str(p), str(dest)], check=True)
    if lib.digest(dest) != h:
        raise ValueError("Original differs from reviewed SHA-256")
    dest.chmod(0o400)
    s = dest.stat()
    path = str(dest.relative_to(stage))
    db.execute(
        "insert into files(id,path,hash,bytes,mtime,state) values(?,?,?,?,?,'live')",
        (fid, path, h, s.st_size, s.st_mtime_ns),
    )
    db.execute(
        "insert into grants values(?,?)",
        (fid, json.dumps(g, sort_keys=True, ensure_ascii=False)),
    )
    display = dest.stem.replace("_", " ")
    if g["system"] == "D&D 5e":
        display = (
            "D&D SRD " + re.search(r"v[0-9.]+", dest.stem)[0] + " · " + g["language"]
        )
    if dest.stem == "Projdysvit-dg":
        display = "Пройдисвіт"
    licence = "CC " + code.replace("/", " ").upper()
    link = "https://creativecommons.org/licenses/" + code + "/"
    oid = "open-" + h[:24]
    entries = [(-1, name, s.st_size)]
    if dest.suffix.lower() == ".zip":
        with zipfile.ZipFile(dest) as z:
            if any(
                not m.is_dir()
                and (
                    not lib.allowed(m.filename)
                    or lib.ext(m.filename) not in {"jpg", "png", "pdf", "dd2vtt", "txt"}
                    or m.flag_bits & 1
                )
                for m in z.infolist()
            ):
                raise ValueError("Unexpected archive member")
        entries.extend(m for m in lib.contents(dest) if lib.ext(m[1]) != "txt")
    cover = None
    for idx, n, size in entries:
        # Never copy personal titles, file locations, tags, predictions or notes.
        row = src.execute(
            "select id,name from items where fid=? and member=?", (fid, idx)
        ).fetchone()
        if not row or idx >= 0 and row["name"] != n:
            raise ValueError("Index mismatch")
        i = row["id"]
        ext = lib.ext(n)
        kind = g["kind"] if idx < 0 else "Maps" if ext != "pdf" else "Books"
        title = display if idx < 0 else Path(n).stem.replace("_", " ")
        if idx >= 0 and idx and ext in ("png", "jpg", "dd2vtt", "pdf"):
            if g["licence"] == "by-nc-nd/4.0":
                label = (
                    " ".join(title.split("-")[2:]).replace("100ppc", "").strip().title()
                )
                title = display + " · " + (label or ext.upper())
            else:
                title += " · " + Path(n).parent.name
        if cover is None and (ext in ("jpg", "png") or idx < 0 and ext == "pdf"):
            cover = i
        if idx >= 0 and "night" not in title.lower() and "-day-100ppc" in n:
            cover = i
        group = hashlib.sha256((h + n).encode()).hexdigest()[:20]
        variant = hashlib.sha256(
            (
                h
                + re.sub(
                    r"(?i)\b(day|night|grid|labelled|unlabelled)\b", "", title
                ).strip()
            ).encode()
        ).hexdigest()[:20]
        attrs = dict(
            licence=licence,
            credit=g["credit"],
            terms=link,
            source=g["source"],
            evidence=g["evidence"],
        )
        words = lib.words(
            " ".join(
                [
                    title,
                    n,
                    kind,
                    g["creator"],
                    g["collection"],
                    g["language"],
                    g["system"],
                    g["genre"],
                    licence,
                ]
            )
        )
        db.execute(
            "insert into items(id,fid,member,name,title,kind,ext,size,who,pack,offer,grp,variant,words,attr,stamp) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                i,
                fid,
                idx,
                n,
                title,
                kind,
                ext,
                size,
                g["creator"],
                g["collection"],
                oid,
                group,
                variant,
                words,
                json.dumps(attrs, ensure_ascii=False),
                i,
            ),
        )
        if ext == "pdf":
            # Index only the text inside these approved originals. No private OCR or annotations.
            from media import isolated, extract

            pdf = extract(item(i))
            page_text = (
                isolated(pdf, ["pdftotext", "-enc", "UTF-8", "/input", "-"])
                .decode(errors="replace")
                .split("\f")
            )
            if not page_text[-1]:
                page_text.pop()
            db.executemany(
                "insert into pages values(?,?,?)",
                ((i, k + 1, t[:100000]) for k, t in enumerate(page_text)),
            )
            if g["system"] == "D&D 5e":
                legal = " ".join(page_text[0].split())
                end = legal.find("creativecommons.org")
                if end < 0:
                    raise ValueError("Missing SRD attribution")
                attrs["notice"] = legal[:end] + legal[end:].split(". ")[0].replace(
                    " ", ""
                )
                db.execute(
                    "update items set attr=? where id=?",
                    (json.dumps(attrs, ensure_ascii=False), i),
                )
    # Keep the attribution page separate from the publisher's file URL.
    # itch.io issues temporary links, so use the stable project page there.
    download = g["source"]
    srd = re.fullmatch(
        r"(?:[A-Z]{2}_)?SRD_CC_v(5\.[12])(?:\.1)?(?:_[A-Z]{2})?\.pdf", name
    )
    if download == "https://www.dndbeyond.com/srd" and srd:
        download = f"https://media.dndbeyond.com/compendium-images/srd/{srd[1]}/{name}"
    info = dict(
        id=oid,
        title=display,
        creator=g["creator"],
        channel="Publisher",
        price=0,
        method="Original download",
        url=g["source"],
        downloadUrl=download,
        downloadName=name,
        keep=licence,
        terms=link,
        credit=g["credit"],
        language=g["language"],
        genre=g["genre"],
        system=g["system"],
        category=g["kind"],
        info=g["collection"],
        cover=cover,
    )
    db.execute(
        "insert into offers values(?,?,?)",
        (oid, g["creator"], json.dumps(info, ensure_ascii=False)),
    )
    db.execute("insert into sources values(?,?,?,'{}')", (oid, oid, fid))
    db.commit()
    print(name, len(entries), flush=True)


def build():
    lib.init()
    db.execute("create table grants(fid integer primary key, approval text not null)")
    grants = json.loads(Path("licenses/reviewed.json").read_text())
    db.execute(
        "insert into settings values('taxonomy',?)",
        [
            json.dumps(
                dict(
                    aliases=dict(
                        castle="замок",
                        dragon="дракон",
                        map="мапа,карта",
                        station="станція",
                        forest="ліс",
                    ),
                    fields=[],
                )
            )
        ],
    )
    for g in grants:
        add(g)
    db.commit()
    for r in db.execute(
        "select id from items where ext in ('png','jpg','pdf','zip') order by member"
    ).fetchall():
        try:
            make(item(r[0]), "thumb")
        except Exception as e:
            print("Unavailable preview", r[0], type(e).__name__, flush=True)
    if db.execute("pragma quick_check").fetchone()[0] != "ok":
        raise ValueError("Integrity check")
    print(
        "Public",
        db.execute("select count(*) from files").fetchone()[0],
        "originals",
        db.execute("select count(*) from items").fetchone()[0],
        "entries",
    )
    db.close()
    src.close()
    pending = OUT / (stage.name + ".link")
    pending.symlink_to(stage.name)
    pending.replace(OUT / "current")


if __name__ == "__main__":
    try:
        build()
    except BaseException:
        db.close()
        src.close()
        shutil.rmtree(stage)
        raise
