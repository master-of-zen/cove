"""Owner-only catalogue operations. No shell or user-supplied paths outside content."""

from export import *

TRASH = B / "trash"
TRASH.mkdir(exist_ok=True)


def journal(op, d):
    c.execute(
        "insert into journal(ts,op,detail) values(unixepoch(),?,?)",
        (op, json.dumps(d, ensure_ascii=False)),
    )


def init_admin():
    setup()
    c.execute(
        "create table if not exists moves(fid integer primary key,op text,src text,dst text)"
    )


def apply_move(r):
    fid, op, src, dst = r
    f = c.execute("select * from files where id=?", [fid]).fetchone()
    binfile = TRASH / str(fid)
    a = binfile if op == "restore" else safe(src)
    b = binfile if op == "trash" else safe(dst)
    if a.exists() and b.exists() and not a.samefile(b):
        raise ValueError("Name occupied")
    if a.exists():
        if a.stat().st_mtime_ns != f["mtime"] or a.stat().st_size != f["bytes"]:
            raise ValueError("Source changed")
        if not b.exists():
            os.link(a, b)
        if a != b:
            a.unlink()
    if not b.is_file() or b.stat().st_size != f["bytes"]:
        raise ValueError("Missing file")
    if op == "trash":
        c.execute("insert or ignore into suppressed values(?)", [f["hash"]])
    else:
        c.execute("delete from suppressed where hash=?", [f["hash"]])
        c.execute(
            "update items set name=?,title=? where fid=? and member=-1",
            (dst, b.stem, fid),
        )
    c.execute(
        "update files set path=?,state=? where id=?",
        (dst, "trash" if op == "trash" else "live", fid),
    )
    c.execute("delete from moves where fid=?", [fid])
    journal(op, dict(fid=fid, src=src, dst=dst))
    c.commit()


def reconcile():
    for r in c.execute("select * from moves").fetchall():
        apply_move(r)


def edit(v):
    op = v["op"]
    if op in ("move", "trash", "restore", "purge"):
        fid = int(v["fid"])
        f = c.execute("select * from files where id=?", [fid]).fetchone()
        if f["state"] != ("trash" if op in ("restore", "purge") else "live"):
            raise ValueError("Wrong state")
        src = f["path"]
        dst = src
        if op == "purge":
            if v.get("confirm") != src:
                raise ValueError("Type the full path to purge")
            (TRASH / str(fid)).unlink(missing_ok=True)
            c.execute(
                "update files set path=?,state='deleted' where id=?",
                (".deleted/" + str(fid), fid),
            )
            journal(op, dict(fid=fid, path=src))
            c.commit()
            return
        if op == "move":
            dst = norm(v["path"].strip())
            if ext(dst) != ext(src) or str(Path(dst)) != dst:
                raise ValueError("Keep original file extension")
            p = safe(dst)
            if (
                p.exists()
                or c.execute("select 1 from files where path=?", [dst]).fetchone()
            ):
                raise ValueError("Choose an unused path")
            p.parent.mkdir(parents=True, exist_ok=True)
        if op == "restore" and safe(dst).exists():
            raise ValueError("Original path occupied")
        move = (fid, op, src, dst)
        c.execute("insert into moves values(?,?,?,?)", move)
        c.commit()
        apply_move(move)
    elif op == "edit":
        ids = v["ids"]
        if not 1 <= len(ids) <= 200:
            raise ValueError("Edit 1–200 items")
        before = []
        for iid in ids:
            r = c.execute(
                "select i.* from items i join files f on f.id=i.fid where i.id=? and f.state='live'",
                (int(iid),),
            ).fetchone()
            edited = json.loads(r["edited"])
            a = json.loads(r["attr"])
            before.append(
                dict(
                    id=iid,
                    kind=r["kind"],
                    pack=r["pack"],
                    edited=edited.copy(),
                    attr=a.copy(),
                )
            )
            for k, val in v["fields"].items():
                if not isinstance(val, str) or len(val) > 6000 or len(k) > 80:
                    raise ValueError("Field too long")
                if val.strip():
                    edited[k] = val.strip()
                else:
                    edited.pop(k, None)
            if v.get("feedback") in ("accept", "reject"):
                a = {v["feedback"]: v["label"][:100]}
                c.execute(
                    "insert or replace into settings values('has_feedback','true')"
                )
            kind = v.get("kind", "").strip() or r["kind"]
            pack = v.get("pack", "").strip() or r["pack"]
            base = r["words"].split("\n")[0]
            w = base + "\n" + words(" ".join([kind, pack, *edited.values()]))
            c.execute(
                "update items set kind=?,pack=?,edited=?,attr=?,words=? where id=?",
                (
                    kind,
                    pack,
                    json.dumps(edited, ensure_ascii=False),
                    json.dumps(a),
                    w,
                    iid,
                ),
            )
        journal(op, dict(before=before))
        c.commit()
    elif op == "upload":
        p = STAGE / v["stage"]
        if not re.fullmatch("[a-zA-Z0-9]{48}", v["stage"]):
            raise ValueError()
        n = Path(v["name"]).name
        e = ext(n)
        if e not in img | archives | video | audio | models | books | misc:
            raise ValueError("Unsupported format")
        dest = safe("Imports/" + clean(Path(n).stem) + "." + e)
        dest.parent.mkdir(exist_ok=True)
        h = digest(p)
        if (
            dest.exists()
            or c.execute("select 1 from files where hash=?", [h]).fetchone()
        ):
            raise ValueError("Already present or name occupied")
        os.link(p, dest)
        os.utime(dest, (time.time() - 5,) * 2)
        journal("upload", dict(name=dest.name, sha=h))
        c.commit()
    else:
        raise ValueError("Unknown operation")


def manage(v):
    init_admin()
    with (B / "run/index.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        reconcile()
        if v["op"] == "variations":
            import variations

            with c:
                c.execute("begin immediate")
                variations.save(c, v)
                journal("variations", dict(original=[r["id"] for r in v["original"]],
                    members=[r["id"] for r in v["members"]], main=v.get("main")))
            return
        if v["op"] != "scan":
            edit(v)
    if v["op"] in ("scan", "upload"):
        scan()
    export()


if __name__ == "__main__":
    try:
        manage(json.load(sys.stdin))
        print('{"ok":true}')
    except (ValueError, OSError, sqlite3.Error) as e:
        c.rollback()
        print(
            json.dumps(
                dict(
                    error=str(e)[:160]
                    if isinstance(e, ValueError)
                    else type(e).__name__
                )
            )
        )
