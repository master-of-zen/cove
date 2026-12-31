"""Offline map classification tests with isolated in-memory catalogues."""

import importlib.util
import sqlite3
from pathlib import Path

s = importlib.util.spec_from_file_location(
    "atlas_map_tags", Path(__file__).resolve().parents[1] / "worker/map_tags.py"
)
m = importlib.util.module_from_spec(s)
s.loader.exec_module(m)
assert {"city", "battle", "gridless", "water"} <= m.classify(
    "Market Street Bridge - NoGrid.png", "City battle map"
)
assert "grid" not in m.classify("nogrid.png")
assert {"region", "hex"} <= m.classify("World - Hex.jpg")
assert {"cave", "ice", "battle"} <= m.classify("Glacial cave [25x25].png")
assert "city" in m.classify("місто над річкою.png")
assert "dungeon" not in m.classify("Dungeon Tileset")
for omitted in ("Props", "Background"):
    tags = m.classify(f"Morgue · Battle Map · No · {omitted} · Gridless.jpeg")
    assert {"battle", "gridless"} <= tags and not tags & {"tiles", "scenery"}
    assert "battle" not in m.classify(f"Battle Map {omitted}")
assert {"battle", "city", "gridless"} <= m.classify(
    "village-gridless.png", "", edits={"tags": "map:battle, map:city"}
)
assert "other" in m.classify("888.png")
assert {"building", "battle", "forest"} <= m.classify("Forest Inn encounter map")
assert m.classify("assets/maps/Twilight Vault Map Pack/Labelled/Baahm.jpg") == {"city"}
assert "grid" in m.classify("camp-gridded.jpg")
assert "tiles" in m.classify("paperhex tile sets")
gallery = "Endless Questing Map Gallery"
assert {"grid", "battle", "building"} <= m.classify("03 Outpost Blackspire", gallery)
assert {"grid", "dungeon", "cave"} <= m.classify("14 Carahaz", gallery)
assert "grid" not in m.classify("14 Carahaz", gallery, edits={"tags":"map:gridless"})
db = sqlite3.connect(":memory:")
db.executescript("""
create table files(id,state);
insert into files values(1,'live'),(2,'trash');
create table offers(id,info);
insert into offers values('download','{"category":"Packs","title":"Pack A"}'),('unowned','{"title":"Town battlemap"}'),('hidden','{"title":"Pack B"}');
create table items(id,name,title,pack,offer,edited,member,kind,fid);
insert into items values(1,'one.png','Winter castle','01','download','{}',1,'Maps',1),(2,'two.png','Forest','02','hidden','{}',1,'Maps',2);
""")
m.refresh(db)
assert (
    "ice" in db.execute("select labels from mapoffer where id='download'").fetchone()[0]
)
assert db.execute("select count(*) from mapitem").fetchone()[0] == 1
assert db.execute("select count(*) from mapoffer").fetchone()[0] == 2
db.execute('update items set edited=\'{"tags":"map:city"}\' where id=1')
m.refresh(db)
assert "city" in db.execute("select labels from mapitem").fetchone()[0]
db.execute("update files set state='trash'")
m.refresh(db)
assert db.execute("select count(*) from mapitem").fetchone()[0] == 0
assert db.execute("select count(*) from mapoffer").fetchone()[0] == 1
print("Map types, manual overrides, archives, Discover, and withdrawn files OK")
