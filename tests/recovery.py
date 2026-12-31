"""Run with deploy/env on the NAS. Never mutate the live collection."""

import os, tempfile, sys, shutil, socket, subprocess, time, requests, json, zipfile, hashlib, io
from pathlib import Path

real = Path(os.environ["B"])
with tempfile.TemporaryDirectory(dir=real / "tmp") as root:
    b = Path(root) / ".atlas"
    for d in ("run", "cache", "private", "data", "staging", "public"):
        (b / d).mkdir(parents=True)
    (b / "venv").symlink_to(real / "venv")
    (b / "tess").symlink_to(real / "tess")
    os.environ["B"] = str(b)
    sys.path.insert(0, "worker")
    from manage import *

    (WF / "source").mkdir(parents=True)
    AC.mkdir()
    (WF / "source/catalogue.json").write_text('{"creators":[]}')
    p = ROOT / "demo.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("asset.txt", "hello")
        z.writestr("../escape.png", "abc")
        z.writestr("run.exe", "abc")
        z.writestr("read.html", "abc")
    os.utime(p, (1, 1))
    for j in range(2):
        log(
            dict(
                id="demo:" + str(j),
                status=["Saved", "Duplicate"][j],
                creator="Local",
                source="",
                title="Test",
                sha=digest(p),
                path="demo.zip",
                size=p.stat().st_size,
            )
        )
    init()
    init_admin()
    scan()
    assert c.execute("select count(*) from items").fetchone()[0] == 2
    manage(
        dict(op="edit", ids=[2], fields=dict(tags="fog", rating="5"), kind="Maps/City")
    )
    manage(dict(op="move", fid=1, path="Maps/renamed.zip"))
    manage(dict(op="trash", fid=1))
    scan()
    assert not (ROOT / "Maps/renamed.zip").exists()
    manage(dict(op="restore", fid=1))
    scan()
    assert c.execute("select count(*) from sources where fid=1").fetchone()[0] == 2
    assert json.loads(
        c.execute("select edited from items where id=2").fetchone()[0]
    ) == dict(tags="fog", rating="5")
    assert (EXPORT / "Downloads.csv").read_text().count("Maps/renamed.zip") == 2
    for bad in (
        "../bad.zip",
        ".atlas/bad.zip",
        "cove/app.zip",
        "TTRPG/Wayfinder/bad.zip",
    ):
        try:
            manage(dict(op="move", fid=1, path=bad))
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    print("Aliases, archive filter, metadata, trash/restore, paths OK")

    class Retry:
        def get(self, *a, **kw):
            self.headers = {"Content-Range": "bytes 3-5/6", "Content-Length": "3"}
            self.status_code = 206
            assert kw["headers"]["Range"] == "bytes=3-"
            return self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def iter_content(self, n):
            yield b"def"

    p = b / "staging/part"
    p.write_bytes(b"abc")
    p.with_suffix(".etag").write_text("etag")
    assert transfer(Retry(), "unused", p) == hashlib.sha256(b"abcdef").hexdigest()
    print("Resume and checksum OK")
    exe = real / "bin/cove-atlas"
    subprocess.run([exe, "init"], check=True)
    os.environ["COVE_TEST_PORT"] = "19446"
    proc = subprocess.Popen([exe])
    try:
        time.sleep(0.6)
        url = "http://127.0.0.1:19446/api/"

        def login(r):
            res = requests.post(
                url + "login",
                json=dict(
                    role=r, password=(b / "private" / (r + ".txt")).read_text().strip()
                ),
            )
            s = requests.Session()
            s.headers.update(Authorization="Bearer " + res.json()["token"])
            return s

        a = login("admin")
        v = login("viewer")
        for endpoint in ["save", "command", "upload", "password"]:
            assert v.post(url + "admin/" + endpoint, json={}).status_code == 403
        for endpoint in ["read/manage", "admin/export/Offers.csv"]:
            assert v.get(url + endpoint).status_code == 403
        assert a.post(
            url + "admin/save", json=dict(key="preferences", value={"stars": [2]})
        ).ok
        assert v.get(url + "read/catalog").json()["preferences"] is None
        assert a.get(url + "read/catalog").json()["preferences"]["stars"] == [2]
        assert a.post(
            url + "admin/upload", files={"file": ("upload.txt", b"upload")}
        ).json()["ok"]
        assert (ROOT / "Imports/upload.txt").read_bytes() == b"upload"
        assert a.post(
            url + "admin/password",
            json=dict(role="viewer", password=os.urandom(20).hex()),
        ).ok
        assert v.get(url + "status").status_code == 401 and a.get(url + "status").ok
        print("Admin-only API, upload, preference isolation and session revocation OK")
    finally:
        proc.terminate()
        proc.wait()
