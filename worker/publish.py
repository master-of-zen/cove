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
CODES = {
    "by/4.0",
    "by/3.0",
    "by-nc/3.0",
    "by-sa/3.0",
    "by-nc/4.0",
    "by-nc-nd/4.0",
    "by-nd/4.0",
    "by-sa/4.0",
    "by-nc-sa/4.0",
    "zero/1.0",
    "public-domain",
    "tom",
}
PICTURES = {"jpg", "jpeg", "png", "webp"}
PACKS = {"zip", "rar", "7z"}


def add(g):
    h = g["sha256"]
    name = g["name"]
    code = g["licence"]
    if not (
        re.fullmatch("[a-f0-9]{64}", h)
        and lib.allowed(name)
        and Path(name).name == name
        and lib.ext(name) in PICTURES | PACKS | {"pdf", "dd2vtt", "txt", "md"}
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
    if g["source"] == "https://www.dndbeyond.com/srd":
        display = (
            "D&D SRD " + re.search(r"v[0-9.]+", dest.stem)[0] + " · " + g["language"]
        )
    if dest.stem == "Projdysvit-dg":
        display = "Пройдисвіт"
    licence = "CC " + code.replace("/", " ").upper()
    link = "https://creativecommons.org/licenses/" + code + "/"
    if code == "zero/1.0":
        licence = "CC0 1.0"
        link = "https://creativecommons.org/publicdomain/zero/1.0/"
    if code == "public-domain":
        licence = "Public domain"
        link = g["source"]
    if code == "tom":
        licence = "Tom’s Open Map License"
        link = "https://www.tomcartos.com/toms-open-map-license"
        if not (
            g["creator"] == "Tom Cartos"
            and g["kind"] == "Maps"
            and lib.ext(name) in {"jpg", "jpeg", "png"}
            and g["credit"] == "Cartography by Tom Cartos · https://www.tomcartos.com/"
            and g["source"] in {
                "https://mab.to/Br3eU06a9J9Gi/eu1",
                "https://mab.to/xqvGbT2oCJusP/eu1",
                g.get("release"),
            }
            and re.fullmatch(
                r"https://www\.patreon\.com/(?:(?:tomcartos|TCModern)/)?posts/[A-Za-z0-9_-]*\d{7,}",
                g.get("release", ""),
            )
            and g.get("downloadUrl", g["source"]) == g["source"]
            and re.fullmatch("[a-f0-9]{64}", g.get("archiveSha256", ""))
            and g.get("watermark") in {"TOM CARTOS", "TC MODERN"}
            and "free" in g.get("archiveMember", "").lower()
            and g.get("scale") == "1 inch = 5 feet"
            and g.get("soleAuthor") is True
            and g.get("commission") is False
        ):
            raise ValueError("Incomplete TOM battlemap review")
    oid = "open-" + h[:24]
    entries = [(-1, name, s.st_size)]
    if lib.ext(name) in PACKS - {"zip"}:
        import libarchive

        with libarchive.file_reader(str(dest)) as a:
            for j, member in enumerate(a):
                if member.isdir:
                    continue
                n = member.pathname
                if (
                    not member.isfile
                    or not lib.allowed(n)
                    or lib.ext(n) not in PICTURES | {"txt", "pdf"}
                    or not (0 if lib.ext(n) == "txt" else 1) <= member.size <= 2**31
                ):
                    raise ValueError("Unexpected member")
                if lib.ext(n) != "txt":
                    # Solid archives can require decoding every preceding file.
                    # Cache approved members in one pass, keyed only by hash and index.
                    target = stage / ".atlas/cache" / f"{h}_{j}.{lib.ext(n)}"
                    with target.open("xb") as out:
                        for chunk in member.get_blocks():
                            if out.tell() + len(chunk) > member.size:
                                raise ValueError("Excess archive data")
                            out.write(chunk)
                        if out.tell() != member.size:
                            raise ValueError("Truncated archive member")
                    entries.append((j, n, member.size))
    if dest.suffix.lower() == ".zip":
        # An approved archive may include design sources alongside its images.
        # Keep those in the original download only, never serve as separate previews.
        enclosed = set(g.get("enclosed", []))
        if not enclosed <= {
            "psd",
            "afphoto",
            "afdesign",
            "eps",
            "stl",
            "wav",
            "asd",
            "svg",
            "ai",
            "tmx",
            "tsx",
            "otf",
            "ttf",
        }:
            raise ValueError("Unsupported bundled format")
        hidden = set()
        with zipfile.ZipFile(dest) as z:
            for idx, m in enumerate(z.infolist()):
                if m.is_dir():
                    continue
                n = m.filename
                if m.flag_bits & 1 or (m.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("Unsafe ZIP entry")
                # Reviewed AppleDouble sidecars stay inside the publisher's ZIP.
                # Never expose them as assets, extract them to disk or change indices.
                if (
                    g.get("appleDouble") is True
                    and n.startswith("__MACOSX/")
                    and lib.allowed(n.replace("/._", "/"))
                    and Path(n).name.startswith("._")
                    and 0 < m.file_size <= 512
                    and z.read(m).startswith(b"\x00\x05\x16\x07")
                ):
                    hidden.add(idx)
                    continue
                if (
                    not lib.allowed(n)
                    or lib.ext(n) not in PICTURES | {"pdf", "dd2vtt", "txt"} | enclosed
                ):
                    raise ValueError("Unexpected archive member")
        entries.extend(
            m
            for m in lib.contents(dest)
            if m[0] not in hidden and lib.ext(m[1]) not in enclosed | {"txt"}
        )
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
        kind = (
            g["kind"]
            if idx < 0
            else g.get("memberKind", "Maps")
            if ext != "pdf" or g.get("printMaps")
            else "Books"
        )
        if idx >= 0:
            kind = g.get("memberKinds", {}).get(n, kind)
        title = display if idx < 0 else Path(n).stem.replace("_", " ")
        if idx >= 0 and idx and ext in ("png", "jpg", "dd2vtt", "pdf"):
            if g["creator"] == "Derelict Maps":
                label = (
                    " ".join(title.split("-")[2:]).replace("100ppc", "").strip().title()
                )
                title = display + " · " + (label or ext.upper())
            else:
                title += " · " + Path(n).parent.name
        if cover is None and (ext in PICTURES or idx < 0 and ext == "pdf"):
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
        if idx >= 0 and g.get("iconStyle"):
            # Each contributor has a separate directory in the official ZIP.
            # The collection-level attribution must not mask CC0 exceptions.
            author = Path(n).parent.name
            maker = g["contributors"][author]
            icon = Path(n).stem
            page = f"https://game-icons.net/1x1/{author}/{icon}.html"
            title = icon.replace("-", " ").capitalize() + " · " + g["iconStyle"]
            attrs["credit"] = f"{title}. Icons made by {maker}. Game-icons.net · {page}"
            if author in g["cc0"]:
                attrs.update(
                    licence="CC0 1.0",
                    terms="https://creativecommons.org/publicdomain/zero/1.0/",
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
                    attrs["licence"],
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
            if g["source"] == "https://www.dndbeyond.com/srd":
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
    download = g.get("downloadUrl", g["source"])
    if (
        urlsplit(download).scheme != "https"
        or urlsplit(download).hostname != urlsplit(g["source"]).hostname
    ):
        raise ValueError("Unexpected publisher download host")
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
        downloadName=g.get("downloadName", name),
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


def prepare_icons():
    """Cache the reviewed, small PNG members with bounded parallel WebP encoding."""
    import io
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image

    cache = stage / ".atlas/cache"
    with ThreadPoolExecutor(max_workers=5) as pool:
        for path, digest, fid in db.execute("""select path,hash,f.id from files f
                join grants g on f.id=g.fid where json_extract(g.approval,'$.iconStyle') is not null"""):
            with zipfile.ZipFile(stage / path) as archive:

                def cache_one(row, archive=archive, digest=digest):
                    idx, name = row
                    member = archive.infolist()[idx]
                    if member.filename != name or member.file_size > 1024**2:
                        raise ValueError("Unexpected icon")
                    data = archive.read(member)
                    key = f"{digest}_{idx}"
                    with Image.open(io.BytesIO(data)) as im:
                        if im.format != "PNG" or im.size != (512, 512):
                            raise ValueError("Unexpected icon format")
                        im.save(
                            cache / (key + "_thumb1.webp"),
                            "WEBP",
                            lossless=True,
                            method=0,
                        )
                    (cache / (key + ".png")).write_bytes(data)

                files = db.execute(
                    "select member,name from items where fid=? and member>=0 and ext='png'",
                    (fid,),
                ).fetchall()
                if len(files) != 4180:
                    raise ValueError("Icon archive changed, review the new inventory")
                list(pool.map(cache_one, files))
                print("Icon previews ready", path, flush=True)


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
    if db.execute("select count(*) from grants").fetchone()[0] != len(grants):
        raise ValueError("Missing approved original, keep the previous edition")
    db.commit()
    from map_tags import refresh

    refresh(db)
    import map_sets

    map_sets.refresh(db)
    prepare_icons()
    # The TOM review covers only intact, watermarked stills. Render the
    # whole frame at its original aspect ratio. Fail the edition on a bad image.
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=3) as pool:
        stills = [
            item(i)
            for (i,) in db.execute(
                "select i.id from items i join grants g on i.fid=g.fid "
                "where json_extract(g.approval,'$.licence')='tom'"
            )
        ]
        list(pool.map(lambda row: make(row, "thumb"), stills))
    # A thumbnail depends on the exact original and member, never on private
    # annotations. Reuse only thumbnails already in the previous public edition.
    old = (OUT / "current").resolve()
    for r in db.execute(
        """select i.id,f.hash,i.member from items i join files f on f.id=i.fid
        where i.ext in ('png','jpg','jpeg','webp','pdf','zip','rar','7z','dd2vtt','md','txt') order by i.fid,i.member"""
    ).fetchall():
        try:
            name = f"{r[1]}_{r[2]}_thumb1.webp"
            if (stage / ".atlas/cache" / name).exists():
                continue
            cached = old / ".atlas/cache" / name
            if (
                old.parent == OUT
                and old.name.startswith("edition-")
                and cached.is_file()
                and cached.resolve() == cached
            ):
                try:
                    os.link(cached, stage / ".atlas/cache" / name)
                    continue
                except OSError:
                    pass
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
