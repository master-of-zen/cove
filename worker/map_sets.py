"""Index alternate renders of the same map. Never move, rename or merge files."""

import re
import unicodedata
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import PurePosixPath

WORDS = re.compile(r"[^\W_]+")
QUALIFIERS = {
    "day": "Day",
    "daytime": "Day",
    "день": "Day",
    "night": "Night",
    "nighttime": "Night",
    "ніч": "Night",
    "morning": "Morning",
    "noon": "Noon",
    "evening": "Evening",
    "dawn": "Dawn",
    "dusk": "Dusk",
    "sunset": "Sunset",
    "sunrise": "Sunrise",
    "midnight": "Midnight",
    "lit": "Lit",
    "unlit": "Unlit",
    "nolights": "Unlit",
    "nolight": "Unlit",
    "grid": "Grid",
    "grids": "Grid",
    "gridded": "Grid",
    "lines": "Grid",
    "nogrid": "Gridless",
    "gridless": "Gridless",
    "ungridded": "Gridless",
    "hexgrid": "Hex",
    "labelled": "Labelled",
    "labeled": "Labelled",
    "unlabelled": "Unlabelled",
    "unlabeled": "Unlabelled",
    "noback": "No background",
    "transparent": "Transparent",
    "bw": "B&W",
    "colour": "Colour",
    "color": "Colour",
    "gm": "GM",
    "dm": "GM",
    "player": "Player",
    "players": "Player",
    "print": "Print",
    "vtt": "VTT",
    "animated": "Animated",
    "static": "Static",
    "compressed": "Compressed",
    "hires": "Hi-res",
    "lowres": "Low-res",
    "withroof": "Roof",
    "withroofs": "Roof",
    "wroofs": "Roof",
    "noroofs": "No roof",
    "noroof": "No roof",
}
SUFFIX = {
    "winter",
    "summer",
    "spring",
    "autumn",
    "fall",
    "snow",
    "snowy",
    "rain",
    "rainy",
    "fog",
    "foggy",
    "storm",
    "lightning",
    "default",
    "normal",
    "nightfall",
    "holiday",
    "cryptid",
    "sunny",
    "text",
    "large",
    "daylight",
    "low",
    "high",
}
SIZE = re.compile(r"\d{2,5}(?:px|ppi|dpi|ppc|p)|[1-9]\d?k|\d{3,5}x\d{3,5}|vtt\d+")
DIM = re.compile(r"\d{1,2}x\d{1,2}")
RENDER = {"png", "jpg", "jpeg", "webp", "avif", "gif", "bmp", "tif", "tiff"}
TIME = ["Day", "Morning", "Dawn", "Noon", "Evening", "Dusk", "Night", "Midnight"]


def words(name):
    name = unicodedata.normalize("NFKC", name).replace("×", "x")
    name = re.sub(r"\s+\(\d\)$", "", name)
    name = re.sub(r"(?i)['’]s\b", "’s", name)
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    name = re.sub(
        r"(?<=\d)(?=Compressed|Grid|Day|Night)|(?<=[a-zA-Z])(?=\d+x\d+)", " ", name
    )
    name = " ".join(WORDS.findall(name))
    name = re.sub(
        r"(?i)\b(?:no|without)(?: a)? (?:grid|lines)\b|без сітки", "nogrid", name
    )
    name = re.sub(r"(?i)\b(?:no grid|no lines|un gridded)\b", "nogrid", name)
    name = re.sub(
        r"(?i)\b(no|with|hi|high|low|hex) (roof[s]?|lights?|res|grid|back)\b",
        r"\1\2",
        name,
    )
    name = re.sub(r"(?i)\b(\d+) (dpi|ppi|px|ppc)\b", r"\1\2", name)
    name = re.sub(r"(?i)\b(\d+) x (\d+)\b", r"\1x\2", name)
    return name.split()


def describe(r):
    path = PurePosixPath(r["name"].replace("\\", "/"))
    pack = r["pack"] or ""
    creator = r["who"] or ""
    stem = path.stem
    folders = path.parts[:-1] if r["member"] >= 0 else ()
    if creator in {"2-Minute Tabletop", "Czepeku", "Tom Cartos"} and r["member"] < 0 and pack:
        # Only group files explicitly named for this product. The private
        # gallery JPEG can still be browsed as the last rendition.
        prefix = pack + " · Battle Map · "
        if stem.startswith(prefix):
            label = stem[len(prefix) :]
            if creator == "Czepeku":
                label = re.sub(r"\bNo · (Props|Background)\b", r"No \1", label)
            return (creator, pack), pack, label
    if creator == "Nic's Atlas" and folders:
        match = re.fullmatch(r"\d+\.\d+_(.+?)_(\[.+\])", stem)
        if match and folders[-1] in {"01_Gridless", "02_Gridded"}:
            scene = match[1]
            flags = [
                flag
                for flag in re.findall(r"\[([^\]]+)\]", match[2])
                if not re.fullmatch(r"\d+(x\d+|dpi)", flag)
            ]
            flags.append("Grid" if folders[-1] == "02_Gridded" else "Gridless")
            return (creator, pack, scene), scene, " · ".join(flags)
    # Keep the deck number, even when the publisher prefixes it with a
    # render ID or numbers the decks in descending order.
    if creator == "Derelict Maps" and folders and pack.startswith("Boarding Party"):
        deck = re.search(r"-deck-?(\d+)-", stem)
        if deck:
            site = re.sub(r"^\d+ ", "", folders[0])
            title = f"{site} · Deck {deck[1]}"
            if r["ext"] == "pdf":
                style = "Plan" if "Plan" in folders else "Colour"
                label = style + " · " + stem.rsplit("-", 1)[-1].title()
            elif "-plan" in stem:
                label = "Plan · Named" if "-names" in stem else "Plan"
            elif r["ext"] == "dd2vtt":
                label = "Colour"
            else:
                label = ("Night" if "-night" in stem else "Day") + (
                    " · Grid" if "-grid" in stem else " · Gridless"
                )
            return (creator, pack, title), title, label
    if creator == "Roy Bijster":
        museum = re.fullmatch(r"MUSEUM-(?:DAY|EVENING)_(-?[0-5])", stem)
        if museum:
            level = int(museum[1])
            floor = {-1: "Basement", 0: "Ground floor", 5: "Roof"}.get(
                level, f"Floor {level}"
            )
            title = f"Museum of Magic Items and Relics · {floor}"
        elif stem in ("00-Ground-Floor", "01-Bed-Rooms"):
            title = "The Seventh Sin · " + (
                "Bedrooms" if stem.startswith("01") else "Ground floor"
            )
        elif stem in ("TheTree-daytime", "TheTree-nighttime"):
            title = "Hall of the Forgotten Tree King"
        else:
            return
        label = "Day" if "daytime" in str(path).lower() else "Night"
        return (creator, pack, title), title, label
    labels = []
    bases = []
    dimensions = []
    # Pure rendition folders (Grid/Day, Labelled, etc.) also carry meaning.
    parents = []
    for folder in folders:
        keep = []
        for word in words(folder):
            token = word.casefold()
            if token in QUALIFIERS:
                labels.append(QUALIFIERS[token])
            elif SIZE.fullmatch(token):
                labels.append(token.upper())
            elif token not in {"jpg", "png", "webp", "resolution", "screen", "small"}:
                keep.append(token)
        if keep:
            parents.append(" ".join(keep))
    # For repeated or generic filenames the directory or the parent archive
    # identifies the location. Never infer equivalence from "map" alone.
    if creator == "Derelict Maps" and folders:
        parts = words(folders[0])
        suffix = [x.casefold() for x in words(stem.split("-", 2)[-1])]
        labels.extend(
            QUALIFIERS.get(x, x.title()) for x in suffix if not SIZE.fullmatch(x)
        )
        if ("day" in suffix or "night" in suffix) and "grid" not in suffix:
            labels.append("Gridless")
    else:
        parts = words(stem)
        if creator == "PossumPunks":
            parts = ["Grid" if x == "GIRD" else x for x in parts]
    for pos, word in enumerate(parts):
        token = word.casefold()
        if token == "s" and bases and re.search(r"['’]s\b", stem):
            bases[-1] += "’s"
            continue
        if token in QUALIFIERS:
            labels.append(QUALIFIERS[token])
        elif SIZE.fullmatch(token):
            labels.append(token.upper())
        elif DIM.fullmatch(token):
            dimensions.append(token)
        elif creator == "colorlesslab" and re.fullmatch(
            r"\d(?:normal|dark|arcane|colorless)", token
        ):
            labels.append(token[1:].title())
        elif (
            token in SUFFIX
            and bases
            and (
                pos == len(parts) - 1
                or all(
                    x.casefold() in QUALIFIERS
                    or SIZE.fullmatch(x.casefold())
                    or DIM.fullmatch(x.casefold())
                    for x in parts[pos + 1 :]
                )
            )
        ):
            labels.append(token.title())
        elif token not in {"resolution", "version", "super"}:
            bases.append(word)
    if (
        creator == "ItsDaValen"
        and bases
        and bases[0].lower().removesuffix("’s") == "itsdavalen"
    ):
        bases = bases[1:]
    if creator == "Big Jim's Forge":
        bases = [x for x in bases if not re.fullmatch("bjf|v2b?", x, re.IGNORECASE)]
    if creator == "PossumPunks":
        if bases and bases[0] == "Classroon":
            bases[0] = "Classroom"
        if bases and bases[-1] == "in" and "Autumn" in labels:
            bases.pop()
        if bases and bases[-1] == "Map" and "Horror Stream" in stem:
            bases.pop()
    if "iceberg" in stem.lower() and len(bases) >= 2 and bases[0].lower() == "phase":
        labels.append("Phase " + bases[1])
        bases = bases[2:]
    if creator == "The Lore Observer" and "Vintage" in bases:
        labels.append(" ".join(bases[3:]))
        bases = bases[:3]
    # Keep numbered rooms, levels, floors and named sites distinct.
    name = " ".join(bases)
    generic = not name or re.fullmatch(
        r"(?:battle ?map|map|scene|image|export|render|floor|roofs?|ground|\d+)(?: \d+)?",
        name,
        re.IGNORECASE,
    )
    identity = name.casefold()
    if generic:
        identity = " / ".join([*parents, identity])
        if (
            not parents
            and (not name or name.lower() in {"map", "battlemap", "scene", "image"})
            and r["member"] >= 0
        ):
            identity += f"/archive {r['fid']}"
        name = " · ".join(
            x for x in [parents[-1].title() if parents else pack, name] if x
        )
    if not creator or not pack:
        identity += f"/{path.parent}" if r["member"] < 0 else f"/{r['fid']}"
    if not name or not identity or name.lower().startswith(("thumb ", "preview ")):
        return
    if dimensions:
        labels.extend(dimensions)
    labels = list(dict.fromkeys(labels))
    # The same label may occur in a folder and in the filename.
    label = " · ".join(
        sorted(
            labels,
            key=lambda v: 0 if v in TIME else 1 if v in ("Grid", "Gridless") else 2,
        )
    )
    code = (creator.casefold(), pack.casefold(), identity)
    return code, name, label


def order(r, label):
    flags = label.split(" · ")
    phase = next((int(s.split()[1]) for s in flags if re.fullmatch(r"Phase \d+", s)), 0)
    area = 0
    if r["who"] == "Tom Cartos":
        return (
            r["ext"] not in RENDER,
            "Full Map" not in flags,
            "Night" in label or "Clean" in label,
            "Gridless" not in flags,
            label,
            r["id"],
        )
    if r["who"] == "Czepeku":
        # Prefer an original gridless still before alternate treatments and video.
        return (
            r["ext"] not in RENDER,
            not ({"Original", "Full Map"} & set(flags)),
            min((TIME.index(t) for t in flags if t in TIME), default=1),
            "Gridless" not in flags,
            "Hex Grid" in flags,
            "Print" in flags,
            label,
            r["id"],
        )
    if r["who"] == "2-Minute Tabletop":
        pixels = re.search(r"(\d+)×(\d+)$", label)
        if pixels and not label.startswith("Web "):
            area = int(pixels[1]) * int(pixels[2])
    return (
        r["ext"] not in RENDER,
        -area,
        phase,
        min((TIME.index(t) for t in flags if t in TIME), default=1),
        "Grid" in flags,
        "Compressed" in flags,
        "Print" in flags,
        -r["size"],
        label,
        r["id"],
    )


def groups(rows):
    buckets = defaultdict(list)
    for r in rows:
        result = describe(r)
        if result:
            key, title, label = result
            buckets[key].append((r, title, label))
    for key, group in buckets.items():
        if len(group) < 2:
            continue
        # A repeated basename by itself is insufficient evidence across folders.
        if len({(label, r["ext"]) for r, _, label in group}) == 1:
            continue
        group.sort(key=lambda x: order(x[0], x[2]))
        title = group[0][1]
        if title.islower():
            title = title.title()
        family = sha256(repr(key).encode()).hexdigest()[:24]
        common = set.intersection(*(set(t.split(" · ")) for _, _, t in group))
        group = [
            (r, n, " · ".join(x for x in label.split(" · ") if x not in common))
            for r, n, label in group
        ]
        counts = Counter(label for _, _, label in group)
        seen = Counter()
        for rank, (r, _, label) in enumerate(group):
            if not label:
                label_text = "Original"
            else:
                label_text = label
            if counts[label] > 1 or r["ext"] not in RENDER:
                label_text += " · " + r["ext"].upper()
            seen[label_text] += 1
            if seen[label_text] > 1:
                label_text += f" ({seen[label_text]})"
            yield r["id"], family, title, label_text, rank


def refresh(db):
    db.execute(
        "create table if not exists mapsets(id integer primary key,family text not null,title text not null,label text not null,position integer not null)"
    )
    db.execute("create index if not exists mapfamilies on mapsets(family,position)")
    rows = db.execute("""select i.id,i.fid,i.member,i.name,i.who,i.pack,i.ext,i.size
        from items i join files f on f.id=i.fid
        where f.state='live' and (i.kind='Maps' or i.kind glob 'Maps/*')""")
    fields = [f[0] for f in rows.description]
    current = set(groups(dict(zip(fields, row)) for row in rows))
    import variations

    variations.sync(db, current)
