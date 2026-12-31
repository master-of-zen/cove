"""Check map identities and withdrawal without touching the library."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
import map_sets


def test_variations():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        create table files(id integer primary key, state);
        create table items(id integer primary key,fid,member,name,who,pack,ext,size,kind);
    """)

    def add(i, name, who="A", pack="Places", archive=None, kind="Maps"):
        fid = archive or i
        db.execute("insert or ignore into files values(?, 'live')", (fid,))
        db.execute(
            "insert into items values(?,?,?,?,?,?,?,100,?)",
            (i, fid, 0 if archive else -1, name, who, pack, name.split(".")[-1], kind),
        )

    add(1, "Harbor_Night_Grid.png")
    add(2, "Harbor_Day_NoGrid.jpg")
    add(3, "Harbor_Day_Grid.jpg", who="B")
    add(4, "Harbor_Day_Grid.jpg", pack="Other")
    add(5, "Harbor_Day_Grid.jpg", kind="Tokens")
    add(6, "Labelled/Keep Level 1.png", archive=90)
    add(7, "Unlabelled/Keep Level 1.png", archive=90, kind="Maps/City")
    add(8, "Unlabelled/Keep Level 2.png", archive=90)
    add(9, "Old Mill/Map_Day.jpg", archive=90)
    add(10, "Square/Map_Night.jpg", archive=90)
    add(11, "Місто день.png")
    add(12, "Місто ніч.png")
    add(13, "Oasis.webp")
    add(14, "Oasis.jpg")
    add(15, "West/Well.jpg", archive=90)
    add(16, "East/Well.jpg", archive=90)
    map_sets.refresh(db)
    rows = {r[0]: r[1:] for r in db.execute("select * from mapsets")}
    assert set(rows) == {1, 2, 6, 7, 11, 12, 13, 14}
    assert len({r[0] for r in rows.values()}) == 4
    assert rows[2][1:] == ("Harbor", "Day · Gridless", 0)
    assert rows[1][1:] == ("Harbor", "Night · Grid", 1)
    assert rows[6][2] == "Labelled" and rows[7][2] == "Unlabelled"
    assert rows[11][2] == "Day" and rows[12][2] == "Night"
    version = {
        "name": "10 Bar/Color/id/id-pair-sand-night-grid-100ppc.png",
        "member": 1,
        "pack": "Space",
        "who": "Derelict Maps",
    }
    _, title, label = map_sets.describe(version)
    assert title == "10 Bar" and label.startswith("Night · Grid ·")
    writes = db.total_changes
    map_sets.refresh(db)
    assert db.total_changes == writes
    db.execute("update files set state='trash' where id=2")
    map_sets.refresh(db)
    assert not db.execute("select 1 from mapsets where id in (1,2)").fetchone()


def test_master_downloads():
    def variant(i, text, ext="png"):
        return dict(
            id=i,
            name=f"Swamp · Battle Map · {text}.{ext}",
            member=-1,
            pack="Swamp",
            who="2-Minute Tabletop",
            ext=ext,
            size=50000,
        )

    uploads = [
        variant(1, "Day · 1540×1120"),
        variant(2, "Night · 6600×4800"),
        variant(3, "Colour · Print", "pdf"),
        variant(4, "Day · 6600×4800"),
        variant(5, "Web 800×555", "jpg"),
        dict(variant(6, "Day · 1540×1120"), pack="Another swamp"),
    ]
    posts = list(map_sets.groups(uploads))
    assert [row[0] for row in posts] == [4, 2, 1, 5, 3]
    assert {row[2] for row in posts} == {"Swamp"}
    assert posts[-1][3].endswith("PDF")

    sets = [
        dict(variant(i, label, ext), who="Czepeku")
        for i, label, ext in [
            (7, "Autumn · Gridless", "jpeg"),
            (8, "Original · Night · Gridless", "jpg"),
            (9, "Original · Day · Grid", "png"),
            (10, "Original · Day · Gridless", "jpeg"),
            (11, "Original · Day · Animated", "webm"),
        ]
    ]
    combined = list(map_sets.groups(uploads + sets))
    assert combined[:5] == posts
    assert [r[0] for r in combined[5:]] == [10, 9, 8, 7, 11]
    assert combined[0][1] != combined[5][1]


if __name__ == "__main__":
    test_master_downloads()
    test_variations()
    print("Map families, labels, ranks, repeat indexing and withdrawal OK")
