"""Exercise all media kinds and owner decisions in a disposable catalogue."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
import map_sets
import variations


def test_edits():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        create table files(id integer primary key,state);
        create table items(id integer primary key,fid,member,name,who,pack,ext,size,kind);
        insert into files values(1,'live'),(2,'live');
    """)
    for n, (kind, first, second) in enumerate(
        [
            ("Tokens", "128px/bob001.png", "64px/bob001.png"),
            ("Assets", "Rose_Red.png", "Rose_Blue.png"),
            ("Books", "Guide.pdf", "Guide.epub"),
            ("Audio", "wind.wav", "wind.ogg"),
            ("Adventures", "Lake.pdf", "Lake_print.pdf"),
            ("3D models", "horse.obj", "horse.glb"),
            ("Foundry", "Tavern_Day.json", "Tavern_Night.json"),
            ("Packs", "Kingdom.zip", "Kingdom.7z"),
            ("Maps", "Camp_Day.png", "Camp_Night.png"),
        ]
    ):
        for k, name in enumerate((first, second)):
            iid = 2 * n + k + 1
            db.execute(
                "insert into items values(?,?,?,?,'Author','Box',?,100,?)",
                (iid, k + 1, iid, name, name.split(".")[-1], kind),
            )
    map_sets.refresh(db)
    assert db.execute(
        "select count(*),count(distinct family) from mapsets"
    ).fetchone() == (18, 9)

    def members():
        return [
            {"id": i, "family": f, "label": label}
            for i, f, label in db.execute(
                "select id,family,label from mapsets where family=(select family from mapsets where id=1) order by position"
            )
        ]

    initial = members()
    assert len(initial) == 2
    data = {"original": initial, "members": [], "main": None}
    with db:
        variations.save(db, data)
    map_sets.refresh(db)
    assert not members()
    with db:
        variations.save(
            db,
            {
                "original": [{"id": 1}],
                "members": [
                    {"id": 1, "label": "Small"},
                    {"id": 2, "label": "Великий", "renamed": True},
                ],
                "main": 2,
                "title": "Hero",
                "renamePost": True,
            },
        )
    current = members()
    assert [(r["id"], r["label"]) for r in current] == [(2, "Великий"), (1, "Small")]
    assert db.execute(
        "select custom_label from variation_edits where id=1"
    ).fetchone() == (None,)
    for bad in (
        data,
        {"original": current, "members": current, "main": 3, "title": "Invalid"},
        {
            "original": current,
            "members": [current[0], dict(current[1], label="")],
            "main": 1,
            "title": "Invalid",
        },
    ):
        try:
            with db:
                variations.save(db, bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid or stale edit accepted")
        assert members() == current
    db.execute("update files set state='trash' where id=2")
    map_sets.refresh(db)
    db.execute("update files set state='live' where id=2")
    map_sets.refresh(db)
    assert members() == current
    assert db.execute("select count(*) from mapsets").fetchone() == (18,)


if __name__ == "__main__":
    test_edits()
    print("Nine media categories, persistent owner edits, rollback and restoration OK")
