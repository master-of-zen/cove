"""Read-only cross-checks after a completed NAS acquisition and publication pass."""

import csv
import json
import os
import sqlite3
from pathlib import Path

base = Path(os.environ["B"]).resolve()
db = sqlite3.connect((base / "data/atlas.db").as_uri() + "?mode=ro", uri=True)


def rows(name):
    with (base / "exports" / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


audit = rows("FreeReview.csv")
by_key = {r["Listing"]: r for r in audit}
offers = {
    k: json.loads(raw)
    for k, raw in db.execute(
        "select id,info from offers where json_extract(info,'$.price')=0"
    )
}
assert len(audit) == len(by_key) and by_key.keys() == offers.keys()
assert not db.execute("select count(*) from pending").fetchone()[0]
downloads = {r["Record ID"]: r for r in rows("Downloads.csv")}
grants = {g["sha256"] for g in json.loads(Path("licenses/reviewed.json").read_text())}
live = {}
for rid, key, path, sha in db.execute(
    "select s.id,s.offer,f.path,f.hash from sources s join files f on s.fid=f.id where f.state='live'"
):
    if key not in by_key:
        continue
    assert (
        downloads[rid]["SHA-256"] == sha
        and downloads[rid]["Cove relative path"] == path
    )
    live.setdefault(key, {})[sha] = path
    assert (base.parent / path).is_file()
    assert (base / "review/notices" / (sha + ".json")).is_file()

approved = set()
for key, row in by_key.items():
    assert row["Checked UTC"] and row["Download check"] != "Pending"
    assert row["Publisher download"].startswith("https://")
    if offers[key]["channel"] == "itch.io":
        assert json.loads((base / "review/files" / (key + ".json")).read_text())
    found = dict(
        zip(row["SHA-256"].splitlines(), row["Cove paths"].splitlines(), strict=True)
    )
    assert found == live.get(key, {}) and len(found) == int(row["Saved originals"]), key
    released = grants.intersection(found)
    if key.startswith("cze-"):
        assert found and not released, key
        assert row["Publisher download"] == offers[key]["url"]
        assert "redistribution" in row["Other rights evidence"]
    approved.update(released)
    assert (
        len(released) == int(row["Public originals"]) == offers[key]["review"]["public"]
    )
    if released:
        assert row["Reviewed licences"] and row["Public credits and source"]
assert approved == grants

# The Czepeku release is private. Guest Discover links go to the publisher.
czepeku = {
    sha for key, files in live.items() if key.startswith("cze-") for sha in files
}
assert len(czepeku) == 2008 and czepeku.isdisjoint(grants)
tom = {sha for key, files in live.items() if key.startswith("tom-") for sha in files}
tom_grants = {
    g["sha256"]
    for g in json.loads(Path("licenses/reviewed.json").read_text())
    if g["creator"] == "Tom Cartos" and g["licence"] == "tom"
}
assert len(tom) == 2070 and len(tom_grants) == 1554
assert tom.intersection(grants) == tom_grants
assert all(
    by_key[key]["Publisher download"] == offers[key]["url"]
    for key in live if key.startswith("tom-")
)
for row in rows("Queue.csv"):
    assert row["Record ID"] not in live, "Obsolete offer-level hold"
print(
    len(audit),
    "listings,",
    len(live),
    "with saved files,",
    len(approved),
    "approved hashes. Catalogue and exports match.",
)
