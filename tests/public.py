"""Regression test for the curated public surface."""

import json, os, requests, hashlib, zipfile, io, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import local

base = os.environ.get("ATLAS_URL", "http://127.0.0.1:19448")
sessions = local()
s = sessions.client = requests.Session()


def get(path, **kwargs):
    if not hasattr(sessions, "client"):
        sessions.client = requests.Session()
    return sessions.client.get(base + path, timeout=50, **kwargs)


def public(path):
    r = get("/open/read/" + path)
    r.raise_for_status()
    return r.json()


grants = {
    g["sha256"]: g for g in json.loads(Path("licenses/reviewed.json").read_text())
}
catalog = public("catalog")
assert catalog["admin"] is False and not catalog["preferences"]
items = []
for offset in range(0, public("find?limit=1")["total"], 120):
    items.extend(public(f"find?limit=120&offset={offset}")["items"])
originals = [i for i in items if i["member"] == -1]
assert len(originals) == len(grants) == catalog["files"][0]["n"]
assert all(
    i["attr"].get("credit")
    and (
        i["attr"].get("terms", "").startswith("https://creativecommons.org/")
        or (
            i["who"] == "Tom Cartos"
            and i["attr"]["licence"] == "Tom’s Open Map License"
            and i["attr"]["terms"] == "https://www.tomcartos.com/toms-open-map-license"
            and "https://www.tomcartos.com/" in i["attr"]["credit"]
            and i["member"] == -1 and i["ext"] in {"jpg", "jpeg", "png"}
        )
        or (
            i["attr"].get("licence") == "Public domain"
            and i["attr"]["terms"] == i["attr"]["source"]
        )
    )
    and i["edited"] == {}
    for i in items
)
assert all(not i["path"].startswith("TTRPG/") for i in items)
assert public("find?ids=1,224,225")["total"] == 1
offers = [
    r["info"]
    for offset in range(0, len(grants), 120)
    for r in public(f"find?scope=discover&limit=120&offset={offset}")["items"]
]
assert len(offers) == len(grants)
by_id = {o["id"]: o for o in offers}
for sha, grant in grants.items():
    o = by_id["open-" + sha[:24]]
    assert o["price"] == 0 and o["downloadName"] == grant.get(
        "downloadName", grant["name"]
    )
    assert o["url"] == grant["source"]
    if o["url"] == "https://www.dndbeyond.com/srd":
        folder = "5.1" if "v5.1" in grant["name"] else "5.2"
        assert (
            o["downloadUrl"]
            == f"https://media.dndbeyond.com/compendium-images/srd/{folder}/{grant['name']}"
        )
    else:
        assert o["downloadUrl"] == grant.get("downloadUrl", grant["source"])
for i in items:
    assert by_id[i["offer"]]["url"] == i["attr"]["source"]
by_offer = {"open-" + h[:24]: g for h, g in grants.items()}
icons = [i for i in items if i["who"] == "Game-icons.net" and i["member"] >= 0]
assert len(icons) == 4 * 4180
for i in icons:
    g = by_offer[i["offer"]]
    folder = Path(i["name"]).parent.name
    assert g["contributors"][folder] in i["attr"]["credit"]
    assert i["attr"]["licence"] == ("CC0 1.0" if folder in g["cc0"] else "CC BY 3.0")
assert (
    public("find?creator=Game-icons.net&kind=Assets&mode=mapsets&limit=1")["total"]
    == 4180
)
assert public("find?creator=Endless+Questing&kind=Maps&limit=1")["total"] == 16
for creator, pack, sets, variants in [
    ("Roy+Bijster", "Roy+Bijster+Battle+Maps", 10, 4),
    ("Derelict+Maps", "Boarding+Party+-+14+Sci-Fi+Battle+Maps", 14, 13),
]:
    query = f"find?kind=Maps&maps=1&maptype=battle&creator={creator}&pack={pack}"
    assert public(query)["total"] == sets * variants
    result = public(query + "&mode=mapsets&limit=50")
    assert result["total"] == sets
    titles = set()
    for card in result["items"]:
        post = public("item?id=" + str(card["id"]))
        assert len(post["variations"]) == variants
        assert len({v["label"] for v in post["variations"]}) == variants
        titles.add(post["post"])
    assert len(titles) == sets

for author, pack, editions in [
    ("JFUR", "The+Court+of+the+Shivering+Moon", 4),
    ("Robert+Raulus", "Gully+of+the+Golden+Gorgon", 3),
    ("Jaclyn+Lewis", "Ascend+Nousta%27s+Tower", 2),
]:
    query = f"find?kind=Adventures&creator={author}&pack={pack}"
    assert public(query)["total"] == editions
    assert public(query + "&mode=mapsets")["total"] == 1

# Check edition labels and actual file selection, not just the bundle title.
for title, count in [("Hell+or+High+Water", 2), ("On+the+Brink", 4)]:
    query = f"find?kind=Adventures&creator=Rough+Gem+Games&pack={title}"
    assert public(query)["total"] == count
    for system in ("D%26D+5e", "Pathfinder+2e"):
        posts = public(query + "&mode=mapsets&system=" + system)
        assert posts["total"] == 1
        post = public("item?id=" + str(posts["items"][0]["id"]))
        labels = {v["label"] for v in post["variations"]}
        assert {"D&D 5e", "Pathfinder 2e"} <= labels and len(labels) == count

query = "find?kind=Maps&maps=1&maptype=battle&creator=Nic%27s+Atlas"
assert public(query)["total"] == 186
cards = public(query + "&mode=mapsets")["items"]
counts = []
for card in cards:
    variants = public("item?id=" + str(card["id"]))["variations"]
    labels = {v["label"] for v in variants}
    assert len(labels) == len(variants)
    assert all(label.endswith(("Gridless", "Grid")) for label in labels)
    counts.append(len(labels))
assert sorted(counts) == [10, 16, 28, 32, 40, 60]

tom = [i for i in items if i["who"] == "Tom Cartos"]
assert len(tom) == 1554 and len({i["pack"] for i in tom}) == 581
assert public("find?creator=Tom+Cartos&kind=Maps&mode=mapsets&limit=1")["total"] == 581
assert all(by_offer[i["offer"]]["licence"] == "tom" for i in tom)
venue = [i for i in tom if i["pack"] == "Local Music Venue"]
assert len(venue) == 4
r = s.post(base + "/open/bundle", json=[i["id"] for i in venue], timeout=60)
r.raise_for_status()
with zipfile.ZipFile(io.BytesIO(r.content)) as z:
    credit = z.read("CREDITS.txt").decode()
    assert len(z.namelist()) == 5
    assert credit.count("Cartography by Tom Cartos") == 4
    assert "https://www.tomcartos.com/toms-open-map-license" in credit
    for i in venue:
        data = z.read(f"{i['id']}-{i['name']}")
        assert hashlib.sha256(data).hexdigest() == by_offer[i["offer"]]["sha256"]

masters = [i for i in items if i["who"] == "2-Minute Tabletop"]
assert len(masters) == 606
assert len({i["pack"] for i in masters}) == 154
assert sum(i["ext"] == "pdf" for i in masters) == 144
assert (
    public(
        "find?creator=2-Minute+Tabletop&kind=Maps&maps=1&maptype=battle&mode=mapsets&limit=1"
    )["total"]
    == 154
)
for i in items:
    if i["who"] == "2-Minute Tabletop":
        assert i["kind"] == "Maps" and " · Web " not in i["name"]
        g = by_offer[i["offer"]]
        if "archiveMember" in g:
            assert g["archiveMember"] and len(g["archiveSha256"]) == 64
        if i["ext"] != "pdf":
            assert g["width"] * g["height"] > 800 * 555
        assert "https://2minutetabletop.com/" in i["attr"]["credit"]
        assert i["attr"]["licence"] == "CC BY-NC 4.0"
        assert by_id[i["offer"]]["downloadUrl"].startswith(
            "https://2minutetabletop.com/product/"
        )

assert public("find?scope=discover&cost=paid")["total"] == 0
assert public("find?scope=discover&owned=missing")["total"] == 0
# Several open Trilemma PDFs contain both words in the body or footer.
# Enforce the creator boundary and verify every actual text hit is granted.
assert public("find?creator=Forgotten+Adventures")["total"] == 0
assert public("find?scope=discover&creator=Forgotten+Adventures")["total"] == 0
hits = public("find?q=Forgotten+Adventures&limit=120")
assert hits["total"] == len(hits["items"]) > 0
assert all(
    i["who"] != "Forgotten Adventures" and i["offer"] in by_id for i in hits["items"]
)
assert (
    public("find?licence=CC+BY-NC+4.0&kind=Maps&pack=The+Twilight+Vault+Map+Pack")[
        "total"
    ]
    == 32
)
for scope in ["kind=Maps", "scope=discover"]:
    result = public(f"find?{scope}&maps=1")
    counts = {k["tag"]: k["n"] for k in result["facets"]}
    for tag in ["city", "battle", "region", "dungeon"]:
        assert public(f"find?{scope}&maps=1&maptype={tag}")["total"] == counts[tag] > 0
    assert public(f"find?{scope}&maps=1&terrain=ice&maptype=battle")["total"] > 0
assert public("find?licence=Public+domain")["total"] > 0
assert public("find?language=Ukrainian")["total"] >= 4
for route in [
    "read/item?id=1",
    "read/item?id=224",
    "read/pages?id=224&page=1",
    "read/manage",
    "picture/7ebf1ecd9064ce1e.png",
    "admin/export/History.jsonl",
]:
    assert get("/open/" + route).status_code == 404, route
for mode in ["file", "media", "page", "preview", "thumb", "tile", "scene", "document"]:
    assert (
        get("/open/asset/" + mode + "/1", headers={"Range": "bytes=0-8"}).status_code
        == 404
    )
for route in [
    "read/catalog",
    "read/manage",
    "read/find",
    "asset/file/1",
    "admin/export/FreeReview.csv",
    "admin/export/Offers.csv",
]:
    assert get("/api/" + route).status_code == 401
for route in [
    "semantic",
    "ticket/1",
    "bundle",
    "admin/password",
    "admin/save",
    "admin/command",
    "admin/upload",
]:
    assert s.post(base + "/api/" + route, json={}).status_code == 401
assert s.post(base + "/open/bundle", json=[225, 1]).status_code == 404
assert s.post(base + "/open/bundle", json=[225, 225]).status_code == 404
r = s.post(base + "/open/bundle", json=[301487, 301098], timeout=60)
r.raise_for_status()
with zipfile.ZipFile(io.BytesIO(r.content)) as z:
    credit = z.read("CREDITS.txt").decode()
    assert "CC BY-NC-ND" in credit and "CC BY-NC 4.0" in credit
    assert len(z.namelist()) == 3
pool = [i for i in masters if i["pack"] == "Dungeon Pool"]
assert len(pool) == 2 and {i["ext"] for i in pool} == {"png", "pdf"}
r = s.post(base + "/open/bundle", json=[i["id"] for i in pool], timeout=60)
r.raise_for_status()
with zipfile.ZipFile(io.BytesIO(r.content)) as z:
    credit = z.read("CREDITS.txt").decode()
    assert len(z.namelist()) == 3
    assert credit.count("Ross McConnell") == credit.count("CC BY-NC 4.0") == 2
    for i in pool:
        data = z.read(f"{i['id']}-{i['name']}")
        assert hashlib.sha256(data).hexdigest() == by_offer[i["offer"]]["sha256"]
r = get("/open/asset/file/225", headers={"Range": "bytes=0-7"})
assert (
    r.status_code == 206
    and r.content.startswith(b"%PDF")
    and "creativecommons.org" in r.headers.get("Link", "")
)
print(
    len(originals),
    "originals",
    len(items),
    "entries, licences, guest scope and range checks passed",
)
if os.environ.get("CHECK_ALL"):
    root = Path(os.environ["B"]) / "open/current"
    c = sqlite3.connect(
        (root / ".atlas/data/atlas.db").resolve().as_uri() + "?mode=ro", uri=True
    )

    def check_original(i):
        ident = i["id"]
        d = public("item?id=" + str(ident))
        assert d["offers"][0]["info"] == by_id[i["offer"]]
        grant = grants[d["hash"]]
        if grant["licence"] == "tom":
            assert d["attr"]["terms"] == "https://www.tomcartos.com/toms-open-map-license"
            assert grant["watermark"] in {"TOM CARTOS", "TC MODERN"}
            assert grant["soleAuthor"] and not grant["commission"]
            assert grant["release"].startswith("https://www.patreon.com/")
            assert grant["archiveMember"] and len(grant["archiveSha256"]) == 64
        elif grant["licence"] == "public-domain":
            assert d["attr"]["terms"] == grant["source"]
        else:
            assert d["attr"]["terms"].endswith(grant["licence"] + "/")
        with get("/open/asset/file/" + str(ident), stream=True) as r:
            r.raise_for_status()
            sha = hashlib.sha256()
            for chunk in r.iter_content(262144):
                sha.update(chunk)
            assert sha.hexdigest() == d["hash"]
        if i["ext"] in ("md", "txt"):
            source = (root / i["path"]).read_bytes()
            document = get("/open/asset/document/" + str(ident))
            document.raise_for_status()
            assert document.json()["description"] == source[: 512 * 1024].decode(
                "utf-8-sig", errors="replace"
            )
            thumb = get("/open/asset/thumb/" + str(ident))
            thumb.raise_for_status()
            assert thumb.content[8:12] == b"WEBP"
        if i["ext"] in ("rar", "7z"):
            import libarchive

            members = {
                j["member"]: j
                for j in items
                if j["fid"] == i["fid"] and j["member"] >= 0
            }
            with libarchive.file_reader(str(root / i["path"])) as ar:
                for idx, m in enumerate(ar):
                    if idx in members:
                        j = members.pop(idx)
                        assert j["name"] == m.pathname
                        r = get("/open/asset/file/" + str(j["id"]))
                        r.raise_for_status()
                        assert r.content == b"".join(m.get_blocks())
            assert not members
        if i["ext"] == "zip":
            with zipfile.ZipFile(root / i["path"]) as z:
                for j in items:
                    if j["fid"] == i["fid"] and j["member"] >= 0:
                        with z.open(j["name"]) as f:
                            ref = hashlib.file_digest(f, "sha256").digest()
                        r = get("/open/asset/file/" + str(j["id"]))
                        r.raise_for_status()
                        assert hashlib.sha256(r.content).digest() == ref

    # After a full check, an append-only release can reuse the previous HTTP
    # results if every prior approval, digest, path and member is identical.
    # publish.py always hashes every original during the new build.
    previous = os.environ.get("VERIFY_BASE")
    if previous:
        old = (root.parent / previous).resolve()
        assert (
            old.parent == root.parent
            and old != root.resolve()
            and old.name.startswith("edition-")
        )
        with sqlite3.connect(
            (old / ".atlas/data/atlas.db").as_uri() + "?mode=ro", uri=True
        ) as prior:

            def fingerprints(connection):
                return {
                    fid: (
                        sha,
                        path,
                        approval,
                        connection.execute(
                            "select id,member,name,ext,size from items where fid=? order by id",
                            [fid],
                        ).fetchall(),
                    )
                    for fid, sha, path, approval in connection.execute(
                        "select f.id,hash,path,approval from files f join grants g on g.fid=f.id"
                    )
                }

            before, after = fingerprints(prior), fingerprints(c)
            assert before and len(after) > len(before)
            assert all(after.get(fid) == record for fid, record in before.items())
            originals = [i for i in originals if i["fid"] not in before]
            assert len(originals) == len(after) - len(before)
            print(
                len(before), "previously checked originals and their members unchanged"
            )
    # Keep requests sequential by default. For NAS verification, individual
    # originals can be checked concurrently without sharing archive handles.
    with ThreadPoolExecutor(
        max_workers=min(3, int(os.getenv("VERIFY_WORKERS", "1")))
    ) as pool:
        for done, _ in enumerate(pool.map(check_original, originals), 1):
            if done % 50 == 0:
                print("Verified", done, "originals and their members")
    print(len(originals), "HTTP originals and all their members match approved digests")

    # Exercise concurrent WAL opens and closes on the isolated release server.
    # Use both full catalogue reads and single-asset authorization.
    def mixed_reads(worker):
        for _ in range(150):
            if worker % 2:
                r = get("/open/asset/thumb/376573")
                r.raise_for_status()
                assert r.content[8:12] == b"WEBP"
            else:
                assert len(public("item?id=376573")["variations"]) == 13

    if int(os.getenv("VERIFY_WORKERS", "1")) > 1:
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(mixed_reads, range(6)))
        print("900 mixed item and thumbnail requests passed")
