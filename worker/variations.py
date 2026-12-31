"""Automatic non-map renditions and persistent owner decisions for every kind."""

import hashlib
import re
import secrets
from collections import defaultdict

# Preserve numbered scenes/pages and the folder hierarchy. Only remove known
# rendition descriptors. Keep format-only matches within a compatible medium.
FORMATS = {
    ext: medium
    for medium, exts in {
        "picture": "png jpg jpeg webp avif bmp gif svg tif tiff psd afphoto",
        "book": "pdf epub docx odt mobi",
        "sound": "ogg wav mp3 m4a flac opus aac",
        "film": "mp4 mov mkv webm avi",
        "model": "obj gltf glb stl ply fbx 3mf",
        "archive": "zip rar 7z",
    }.items()
    for ext in exts.split()
}
QUALIFIER = re.compile(
    r"(?i)(?<![^\W_])(?:day|night|dusk|dawn|midnight|morning|evening|snow|winter|summer|spring|autumn"
    r"|rain|fog|sunset|dungeon master|gm|player|players|print friendly|printer friendly|print|screen|vtt"
    r"|unlabelled|labelled|unlabeled|labeled|color|colour|transparent|borderless|framed|unframed"
    r"|red|blue|green|black|white|yellow|orange|purple|pink|grey|gray|teal|brown|gold|silver"
    r"|loop|looping|instrumental|stereo|mono|short|long|low poly|high poly|low res|high res"
    r"|англійська|українська|день|ніч|english|ukrainian|(?:\d{2,5})(?:px|ppi|dpi|kbps|p)|\d{3,5}x\d{3,5}|[1248]k)"
    r"(?![^\W_])"
)
SPACE = re.compile(r"[\s_.-]+")
FA_ROOT = re.compile(r"^fa_(?:assets|tokens)(?:_webp)?/", re.IGNORECASE)
LAB = re.compile(
    r"_(?:\d+)(day|night|dawn|dusk|rain|fog|snow|blackout|sunset|storm|sunny|evening|noon)$",
    re.IGNORECASE,
)


def describe(who, pack, kind, member, name, ext):
    folder, _, file = name.replace("\\", "/").rpartition("/")
    if member < 0:
        folder = ""
    if who == "Rough Gem Games" and member >= 0 and ext == "pdf":
        if "5E" in file or "PF2E" in file or "Pathfinder 2E" in file:
            system = "D&D 5e" if "5E" in file else "Pathfinder 2e"
            label = system + (" · Print" if "Printer friendly" in file else "")
            return (who, pack, kind, "systems"), pack, label
    # Curated standalone editions use the collection title followed by a
    # middle dot and an explicit format. Never merge numbered adventures.
    if member < 0 and pack and file.startswith(pack + " · "):
        edition = file[len(pack) + 3 :].rsplit(".", 1)[0]
        if edition in {
            "Standard",
            "Pages",
            "Spreads",
            "Print",
            "Quick print",
            "High quality print",
            "A4",
            "Letter",
            "Digital",
            "English",
            "Spanish",
            "Monochrome",
            "Colour",
            "PDF",
            "PNG",
            "Markdown",
        }:
            return (who, pack, kind, "editions"), pack, edition
    if who == "Game-icons.net" and member == -1 and ext == "zip":
        match = re.fullmatch(
            r"Game Icons - ((?:Black|White) on (?:Transparent|White|Black))\.zip", file
        )
        if match:
            return (who, pack, "archive"), "Game Icons · Full PNG collection", match[1]
    if who == "Game-icons.net" and member >= 0 and ext == "png":
        # The same icon name can be drawn by different contributors.
        parts = folder.split("/")
        if len(parts) == 5 and parts[0] == "icons" and parts[3] == "1x1":
            colors = {
                "000000": "Black",
                "ffffff": "White",
                "transparent": "Transparent",
            }
            if parts[1] in colors and parts[2] in colors:
                label = f"{colors[parts[1]]} on {colors[parts[2]]}"
                title = file[:-4].replace("-", " ").capitalize()
                return (who, pack, parts[-1], file), title, label
    if who == "Forgotten Adventures":
        folder = FA_ROOT.sub("", folder + "/").rstrip("/")
    labels = []
    path = []
    for part in folder.split("/"):
        if QUALIFIER.fullmatch(part):
            labels.append(part)
        elif part.lower() not in {
            "png",
            "webp",
            "jpg",
            "jpeg",
            "pdf",
            "wav",
            "mp3",
            "ogg",
        }:
            path.append(part.casefold())
    stem = file.rsplit(".", 1)[0]
    if who == "Dom Bosco" and "lydia-comer-femme-char-tokens/" in folder.lower():
        match = re.fullmatch(
            r"(.+?)(square|portrait|transp|w-t|token)(\d*)_?", stem, re.IGNORECASE
        )
        if match:
            path = []
            stem = match[1]
            labels.append(
                {"transp": "Transparent", "w-t": "W-T"}.get(match[2].lower(), match[2])
                + match[3]
            )
    if who == "dan qui dam" and (
        match := re.fullmatch(
            r"(.+)_(gris|lines|color_page|color)", stem, re.IGNORECASE
        )
    ):
        stem = match[1]
        labels.append(match[2].replace("_", " "))
    if kind in ("Tokens", "Assets") and (
        match := re.search(r"(?i)[_ -]+(v\d+|variant[_ -]*\d+|no bg|bg)$", stem)
    ):
        labels.append(match[1])
        stem = stem[: match.start()]
    if who == "colorlesslab" and (match := LAB.search(stem)):
        labels.append(match[1])
        stem = stem[: match.start()]

    def label(match):
        labels.append(match[0])
        return " "

    title = SPACE.sub(" ", QUALIFIER.sub(label, stem)).strip()
    title = title.replace("( )", "").replace(" )", ")").strip()
    if not title or title.casefold() in {
        "license",
        "licence",
        "credits",
        "readme",
        "read me",
        "index",
        "manifest",
        "module",
        "preview",
        "cover",
        "example",
        "thumbnail",
        "changelog",
    }:
        return
    if not who or not pack:
        return
    key = (who, pack, kind, FORMATS.get(ext, ext), tuple(path), title.casefold())
    return (
        key,
        title,
        " · ".join(
            dict.fromkeys(s if s.lower().endswith("px") else s.title() for s in labels)
        ),
    )


def other_groups(rows):
    buckets = defaultdict(list)
    for iid, member, name, who, pack, ext, kind in rows:
        parts = describe(who, pack, kind, member, name, ext)
        if parts:
            key, title, label = parts
            buckets[key].append((iid, title, label, ext))
    for key, members in buckets.items():
        if len(members) < 2 or len(members) > 120:
            continue
        # A collision (two identical descriptors and formats) can be different
        # designs in different bundles. Leave those for the owner.
        if len({(r[2].casefold(), r[3]) for r in members}) != len(members):
            continue
        members.sort(
            key=lambda r: (
                r[2] != "White on Black"
                if key[0] == "Game-icons.net"
                else r[2] not in {"Standard", "Digital", "Pages", "English", "PDF"}
                if key[-1] == "editions"
                else bool(r[2]) and "Day" not in r[2],
                r[2],
                r[3] not in ("png", "pdf", "wav", "glb", "mp4"),
                r[0],
            )
        )
        title = members[0][1]
        family = "n:" + hashlib.sha256(repr(key).encode()).hexdigest()[:24]
        formats = len({r[3] for r in members}) > 1
        for pos, (iid, _, label, ext) in enumerate(members):
            if formats and key[-1] != "editions":
                label = " · ".join(filter(None, (label, ext.upper())))
            yield iid, family, title, label or "Original", pos


def setup(db):
    db.execute("""create table if not exists variation_edits(
        id integer primary key, fid integer not null, member integer not null,
        family text not null, title text not null, label text not null,
        position integer not null, custom_title text, custom_label text)""")
    # Rebuild the large asset index only when its inputs change.
    db.execute(
        "create table if not exists variation_cache(version integer primary key)"
    )
    for table, event in (
        ("items", "insert"),
        ("items", "delete"),
        ("items", "update of kind,pack,who,ext,name,member"),
        ("files", "update of state"),
    ):
        db.execute(f"""create trigger if not exists renditions_{table}_{event.split()[0]}
            after {event} on {table} begin delete from variation_cache; end""")


def sync(db, maps):
    setup(db)
    dirty = not db.execute("select 1 from variation_cache where version=4").fetchone()
    if dirty:
        rows = db.execute("""select i.id,i.member,i.name,i.who,i.pack,i.ext,i.kind from items i
            join files f on i.fid=f.id where f.state='live' and i.kind!='Maps' and i.kind not glob 'Maps/*'""")
        maps.update(other_groups(rows))
    edits = {r[0] for r in db.execute("select id from variation_edits")}
    maps = {row for row in maps if row[0] not in edits}
    old = {
        tuple(r)
        for r in db.execute(
            "select * from mapsets where family<'g'"
            + (" or family glob 'n:*'" if dirty else "")
        )
    }
    with db:
        db.executemany(
            "delete from mapsets where id=?", [(row[0],) for row in old - maps]
        )
        db.executemany("insert into mapsets values(?,?,?,?,?)", maps - old)
        if dirty:
            db.execute("insert or replace into variation_cache values(4)")


def save(db, payload):
    """One atomic change. Every removed member remains pinned as a single."""
    original = payload.get("original")
    members = payload.get("members")
    if (
        not isinstance(original, list)
        or not isinstance(members, list)
        or not original
        or len(original) > 120
        or len(members) > 120
    ):
        raise ValueError("Choose up to 120 variations")
    if len(members) == 1:
        raise ValueError("Choose at least two files or separate the whole group")

    def clean(value, limit):
        if (
            not isinstance(value, str)
            or len(value) > limit
            or not value.strip()
            or not value.isprintable()
        ):
            raise ValueError(f"Use a name between 1 and {limit} characters")
        return value.strip()

    def entries(rows):
        if any(
            not isinstance(r, dict)
            or type(r.get("id")) is not int
            or r["id"] < 1
            or r["id"] > 2**63 - 1
            for r in rows
        ):
            raise ValueError("Invalid file")
        ids = {r["id"]: r for r in rows}
        if len(ids) != len(rows):
            raise ValueError("Duplicate file")
        return ids

    before = entries(original)
    chosen = entries(members)
    if chosen and before.keys().isdisjoint(chosen):
        raise ValueError("Keep at least one original file")
    family = "u:" + secrets.token_hex(16)
    title = clean(payload.get("title"), 240) if chosen else ""
    main = payload.get("main")
    if chosen and (type(main) is not int or main not in chosen):
        raise ValueError("Select a main file")
    current = {}
    for iid, spec in (before | chosen).items():
        row = db.execute(
            """select i.fid,i.member,m.family,m.label,m.title,e.custom_label,e.custom_title
            from items i join files f on f.id=i.fid left join mapsets m on m.id=i.id
            left join variation_edits e on e.id=i.id where i.id=? and f.state='live'""",
            (iid,),
        ).fetchone()
        if not row or row[2] != spec.get("family"):
            raise ValueError("This group has changed. Reopen the editor.")
        current[iid] = tuple(row)
    base = current[next(iter(before))]
    expected = {
        r[0]
        for r in db.execute(
            """select m.id from mapsets m join items i on i.id=m.id
        join files f on f.id=i.fid where family=? and f.state='live'""",
            (base[2],),
        )
    }
    if (expected or {next(iter(before))}) != set(before):
        raise ValueError("Reopen the group before saving")
    custom_title = title if payload.get("renamePost") is True else base[6]
    for pos, iid in enumerate(sorted(current, key=lambda i: i != main)):
        fid, member, _, _, _, custom_label, _ = current[iid]
        db.execute("delete from mapsets where id=?", (iid,))
        if iid in chosen:
            label = clean(chosen[iid].get("label"), 180)
            # A default private filename must never become a public label.
            if chosen[iid].get("renamed") is True:
                custom_label = label
            values = (family, title, label, pos)
            db.execute("insert into mapsets values(?,?,?,?,?)", (iid, *values))
            public = (custom_title, custom_label)
        else:
            values = ("", "", "", 0)
            public = (None, None)
        db.execute(
            "insert or replace into variation_edits values(?,?,?,?,?,?,?,?,?)",
            (iid, fid, member, *values, *public),
        )
