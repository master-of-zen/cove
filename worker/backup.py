"""Create an online metadata snapshot and verify a separate restored copy."""

from catalog import *
import tempfile, datetime

now = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d-%H%M%S")
root = B / "backups"
p = root / (".pending-" + now)
p.mkdir(mode=0o700)
with sqlite3.connect(p / "atlas.db") as out:
    c.backup(out, pages=-1)
for src in [
    AC / "records.jsonl",
    WF / "source/catalogue.json",
    B / "private/admin.hash",
    B / "private/viewer.hash",
]:
    shutil.copy2(src, p / src.name)
shutil.copytree("deploy", p / "deploy")
with tempfile.TemporaryDirectory(dir=B / "tmp") as tmp:
    test = Path(tmp) / "restore"
    shutil.copytree(p, test)
    with sqlite3.connect(test / "atlas.db") as d:
        assert d.execute("pragma quick_check").fetchone()[0] == "ok"
        d.execute("attach database ? as snap", (str(p / "atlas.db"),))
        for table in ["settings", "journal", "files", "sources"]:
            assert not d.execute(
                f"select * from main.{table} except select * from snap.{table} limit 1"
            ).fetchone()
        sample = d.execute(
            "select id,path,hash from files where state='live' order by bytes limit 16"
        ).fetchall()
        for fid, path, h in sample:
            assert digest(safe(path)) == h
        assert (
            d.execute(
                "select count(*) from search where search match 'dragon'"
            ).fetchone()[0]
            > 0
        )
        for name in ["viewer.hash", "admin.hash"]:
            assert digest(p / name) == digest(test / name) and not (
                (test / name).stat().st_mode & 0o077
            )
        count = d.execute("select count(*) from items").fetchone()[0]
        print("Restore verified", count, len(sample))
p.rename(root / ("snapshot-" + now))
for old in sorted(root.glob("snapshot-????????-??????"))[:-7]:
    shutil.rmtree(old)
job("backup", "verified", f"{now} UTC · {count:,} entries · {len(sample)} file checks")
