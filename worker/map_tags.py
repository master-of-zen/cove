"""Multi-label map search. Only read the current edition's own descriptive data."""

import json
import re
from pathlib import Path


def words(text):
    return re.sub(
        r"[\W_]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).casefold()
    ).strip()


def pattern(s):
    return re.compile(r"\b(?:" + s + r")\b")


rules = {
    "battle": r"battle ?maps?|battlefields?|combat maps?|encounter maps?|tactical|arenas?|colosseum|vtt maps?|бойов\w+ мап\w*|\d+ ?[xх×] ?\d+",
    "city": r"cities|city|towns?|settlements?|villages?|urban|districts?|market ?places?|streets?|alleys?|townscapes?|metropolis|міст[оае]|село|міськ\w+|поселен\w*",
    "region": r"worlds?|regions?|regional|continents?|kingdoms?|overworld|hexcrawl|islands?|archipelago|країн\w*|регіон\w*|світ[уа]?",
    "dungeon": r"dungeons?|crypts?|catacombs?|labyrinths?|mazes?|tombs?|sewers?|mines?|підземел\w*|склеп\w*",
    "building": r"interior[s]?|houses?|mansions?|manors?|floors?\d*|floor ?plans?|inns?|taverns?|bars?|shops?|castles?|forts?|fortress(?:es)?|keeps?|temples?|church(?:es)?|monaster(?:y|ies)|lodges?|towers?|facilit(?:y|ies)|prisons?|libraries|library|barracks|зам\w*ок|будин\w*|таверн\w*|храм\w*",
    "water": r"(?:air|star|space)?ship(?:wreck)?s?|boats?|harbou?rs?|ports?|docks?|naval|coasts?|coastal|beach(?:es)?|ocean|seas?|lakes?|rivers?|waterfalls?|ponds?|bridges?|underwater|озер\w*|мор[ея]|кораб\w*|річк\w*",
    "forest": r"forests?|woods?|woodlands?|jungles?|groves?|trees?|holt|ліс\w*|джунгл\w*",
    "wild": r"wilderness|hills?|mountains?|plains?|outdoors?|fields?|grasslands?|cliffs?|canyons?|valleys?|гори|гора|поля",
    "cave": r"caves?|caverns?|underdark|tunnels?|underground|печер\w*",
    "ice": r"snow\w*|winter|glaci\w*|ice|icy|frozen|arctic|зим\w*|сні\w*",
    "sand": r"deserts?|dunes?|sands?|oasis|пустел\w*",
    "ruins": r"ruins?|ruined|abandoned|wrecks?|руї\w*",
    "space": r"sci ?fi|science fiction|spaceships?|starships?|space|starports?|aliens?|cyberpunk|косм\w*",
    "tiles": r"tiles?(?:sets?)?|tile sets?|props?|map assets?|map ?making|map parts?|part pack|extenders?|hex tiles?",
    "scenery": r"backgrounds?|panoramas?|backdrops?|wallpapers?|portraits?|puzzles?|screenshots?",
}
patterns = {k: pattern(v) for k, v in rules.items()}
nongrid = pattern(r"no ?grids?|without (?:a )?grid|grid ?less|ungridded|без сітки")
square = pattern(r"grid(?:s|ded)?|square grid|з сіткою")
hexgrid = pattern(r"hex(?:es|agonal)?(?: ?grid)?")
map_title = pattern(r"(?:battle ?)?maps?|cartography|tiles?sets?|мап\w*|карт[аиу]")
twilight = {
    "baahm",
    "bortai",
    "cena",
    "dawold",
    "elwick",
    "gewic",
    "lamor",
    "llandy",
    "ondos",
    "toogrove",
}


def classify(name, pack="", genre="", edits=None):
    edits = edits or {}
    local = words(name + " " + str(edits.get("tags", "")))
    # A map without props or a background is still a playable map.
    text = re.sub(r"\bno (?:props|background)\b", "", local) + " " + words(pack)
    labels = {k for k, expr in patterns.items() if expr.search(text)}
    if patterns["space"].search(words(genre)):
        labels.add("space")
    if "paperhex" in text or "lobit overworld" in text:
        labels.add("tiles")
    if "paperhex" in text:
        labels.add("hex")
    if pack == "Modern Map Pack" and "free" in text:
        labels.add("region")
    if "twilight vault map pack" in text:
        if set(local.split()) & twilight:
            labels.add("city")
        if "lylbenbel" in local:
            labels.add("region")
        if "goblin pit" in local:
            labels.add("dungeon")
    # Visual review of the numbered maps in Endless Questing's gallery.
    # Use the publisher's numbering because names alone omit grids and terrain.
    if pack == "Endless Questing Map Gallery":
        match = re.match(r"^(0[1-9]|1[0-6])\b", local)
        if match:
            number = int(match[1])
            labels.update({"battle", "grid"})
            if number in {2, 3, 13, 16}:
                labels.add("building")
            else:
                labels.add("dungeon")
            if number in {1, 4, 5, 6, 8, 9, 10, 12, 14}:
                labels.add("cave")
            if number in {1, 5}:
                labels.add("water")
    if pack == "Roy Bijster Battle Maps":
        if "thetree" in local or "tree king" in local:
            labels.add("forest")
        else:
            labels.add("building")
    if pack.startswith("Boarding Party - 14 Sci-Fi"):
        labels.update({"battle", "space"})
    if pack in {"Hell or High Water", "On the Brink"}:
        if "town map" in local:
            labels.add("city")
        else:
            labels.add("battle")
            if "kraken" in local or "pride of the heart" in local:
                labels.add("water")
            if "lighthouse" in local or "hospital" in local or "gatehouse" in local:
                labels.add("building")
    if pack == "The Harvest · 5e Battle Maps":
        labels.add("building")
    if "botanical garden" in local and "grid" in local:
        if re.search(r"(?:gridded|gridless) \d+ \d+ caves", local):
            labels.add("cave")
        else:
            labels.discard("cave")
            labels.add("building")
    if "rocky shore" in local or "swamp camp" in local:
        labels.update({"wild", "water"})
    if "derelict maps sampler" in text:
        labels.add("battle")
    if "scenery" in labels or "tiles" in labels:
        labels -= set(["battle", "building", "region", "city", "dungeon"])
    if nongrid.search(local):
        labels.add("gridless")
    if square.search(nongrid.sub("", local)):
        labels.add("grid")
    if hexgrid.search(local):
        labels.add("hex")
    if not labels.intersection(
        ("battle", "building", "region", "city", "dungeon", "scenery", "tiles")
    ):
        labels.add("other")
    manual = {
        x.strip().casefold()[4:]
        for x in str(edits.get("tags", "")).split(",")
        if x.strip().casefold().startswith("map:")
    }
    valid = manual & (set(rules) | {"other", "grid", "gridless", "hex"})
    for axis in [
        {
            "battle",
            "building",
            "region",
            "city",
            "dungeon",
            "other",
            "tiles",
            "scenery",
        },
        {"grid", "gridless", "hex"},
        {"cave", "forest", "wild", "sand", "ice", "space", "ruins", "water"},
    ]:
        if axis & valid:
            labels = (labels - axis) | (axis & valid)
    return labels


def refresh(db):
    offers = {}
    info = {}
    for key, raw in db.execute("select id,info from offers"):
        o = json.loads(raw)
        info[key] = o
        if "Maps" in o.get("category", "") or map_title.search(
            words(o.get("title", ""))
        ):
            offers[key] = classify(
                o["title"],
                o.get("info", "") if o.get("channel") == "Publisher" else "",
                o.get("genre", ""),
            )
    items = {}
    for iid, name, title, pack, key, edited, member in db.execute(
        "select id,name,title,pack,offer,edited,member from items where (kind='Maps' or kind glob 'Maps/*') and fid not in (select id from files where state!='live')"
    ):
        o = info.get(key, {})
        label = (name if member >= 0 else Path(name).name) + " " + title
        tags = classify(label, pack, o.get("genre", ""), json.loads(edited))
        items[iid] = tags
        if key in info:
            offers.setdefault(key, set()).update(tags)
    for table, keys, kind in [
        ("mapitem", items, "integer"),
        ("mapoffer", offers, "text"),
    ]:
        db.execute(
            f"create table if not exists {table}(id {kind} primary key, labels text not null)"
        )
        prev = dict(db.execute(f"select id,labels from {table}"))
        db.executemany(
            f"delete from {table} where id=?", [(k,) for k in prev.keys() - keys.keys()]
        )
        batch = []
        for k, tags in keys.items():
            if (
                table == "mapoffer"
                and len(tags & (set(rules) | {"other"})) > 1
                and tags
                & {
                    "battle",
                    "region",
                    "city",
                    "dungeon",
                    "building",
                    "tiles",
                    "scenery",
                }
            ):
                tags.discard("other")
            raw = json.dumps(sorted(tags))
            if prev.get(k) != raw:
                batch.append((k, raw))
        db.executemany(f"insert or replace into {table} values(?,?)", batch)
    db.commit()
