"""Regression test for the curated public surface."""

import json, os, requests, hashlib, zipfile, io, sqlite3
from pathlib import Path

base = os.environ.get("ATLAS_URL", "http://127.0.0.1:19448")
s = requests.Session()


def get(path, **kwargs):
    return s.get(base + path, timeout=50, **kwargs)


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
    and i["attr"].get("terms", "").startswith("https://creativecommons.org/")
    and i["edited"] == {}
    for i in items
)
assert all(not i["path"].startswith("TTRPG/") for i in items)
assert public("find?ids=1,224,225")["total"] == 1
offers = [r["info"] for r in public("find?scope=discover&limit=120")["items"]]
assert len(offers) == len(grants)
by_id = {o["id"]: o for o in offers}
for sha, grant in grants.items():
    o = by_id["open-" + sha[:24]]
    assert o["price"] == 0 and o["downloadName"] == grant["name"]
    assert o["url"] == grant["source"]
    if o["url"] == "https://www.dndbeyond.com/srd":
        folder = "5.1" if "v5.1" in grant["name"] else "5.2"
        assert (
            o["downloadUrl"]
            == f"https://media.dndbeyond.com/compendium-images/srd/{folder}/{grant['name']}"
        )
    else:
        assert o["downloadUrl"] == grant["source"]
for i in items:
    assert by_id[i["offer"]]["url"] == i["attr"]["source"]
assert public("find?scope=discover&cost=paid")["total"] == 0
assert public("find?scope=discover&owned=missing")["total"] == 0
assert public("find?q=Forgotten+Adventures")["total"] == 0
assert public("find?licence=CC+BY-NC+4.0&kind=Maps")["total"] == 32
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
    for i in originals:
        ident = i["id"]
        d = public("item?id=" + str(ident))
        assert d["offers"][0]["info"] == by_id[i["offer"]]
        assert d["hash"] in grants and d["attr"]["terms"].endswith(
            grants[d["hash"]]["licence"] + "/"
        )
        with get("/open/asset/file/" + str(ident), stream=True) as r:
            r.raise_for_status()
            sha = hashlib.sha256()
            for chunk in r.iter_content(262144):
                sha.update(chunk)
            assert sha.hexdigest() == d["hash"]
        if i["ext"] == "zip":
            with zipfile.ZipFile(root / i["path"]) as z:
                for j in items:
                    if j["fid"] == i["fid"] and j["member"] >= 0:
                        with z.open(j["name"]) as f:
                            ref = hashlib.file_digest(f, "sha256").digest()
                        r = get("/open/asset/file/" + str(j["id"]))
                        r.raise_for_status()
                        assert hashlib.sha256(r.content).digest() == ref
    print("All HTTP downloads match reviewed originals and archive member digests")
