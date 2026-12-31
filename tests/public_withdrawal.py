"""Exercise anonymous download revocation with disposable NAS-only fixtures."""

import json
import os
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

import requests

base = Path(os.environ["B"])
binary = base / "target/release/cove-atlas"
port = 19449
with tempfile.TemporaryDirectory(dir=base / "tmp") as tmp:
    root = Path(tmp)
    home = root / ".atlas"
    edition = home / "open/edition-test"
    for d in (root / "licenses", home / "data", home / "private", edition / ".atlas/data"):
        d.mkdir(parents=True)
    (home / "open/current").symlink_to(edition)
    (edition / "test.zip").write_bytes(b"sample")
    (edition / ".atlas/cache").mkdir()
    (edition / ".atlas/cache/test_3.png").write_bytes(b"sample")
    ledger = root / "licenses/reviewed.json"
    grant = {"sha256": "test", "name": "original"}
    approved = json.dumps([grant])
    ledger.write_text(approved)
    with sqlite3.connect(edition / ".atlas/data/atlas.db") as public:
        public.executescript("""
            create table files(id,path,hash,bytes,mtime,state,issue);
            insert into files values(7,'test.zip','test',6,0,'live',null);
            create table grants(fid,approval);
            create table items(id,fid,member,ext,name,attr);
            insert into items values(8,7,-1,'zip','test.zip','{"terms":"https://example.org/"}');
            insert into items values(9,7,3,'png','test.png','{"terms":"https://example.org/"}');
        """)
        public.execute("insert into grants values(7,?)", [json.dumps(grant)])
    with sqlite3.connect(home / "data/atlas.db") as private:
        private.executescript("""
            create table files(id,hash,state);
            insert into files values(7,'test','live');
        """)
    proc = subprocess.Popen(
        [binary],
        cwd=root,
        env=dict(os.environ, B=str(home), COVE_TEST_PORT=str(port)),
    )

    def check(status):
        assert proc.poll() is None
        for ident in [8, 9]:
            r = requests.get(f"http://127.0.0.1:{port}/open/asset/file/{ident}", timeout=5)
            assert r.status_code == status, (r.status_code, status)
            assert (r.content == b"sample") == (status == 200)

    try:
        time.sleep(0.5)
        check(200)
        stamp = ledger.stat().st_mtime_ns
        ledger.write_text(approved.replace("original", "modified"))
        os.utime(ledger, ns=(stamp, stamp))
        check(404)
        ledger.write_text("[]")
        check(404)
        ledger.write_text("{")
        check(500)
        ledger.unlink()
        check(500)
        ledger.write_text(approved)
        check(200)
        for digest, state in [("test", "trash"), ("replaced", "live")]:
            with private:
                private.execute("update files set hash=?,state=?", (digest, state))
            check(404)
        print("Changed, removed and invalid approvals and inactive or replaced files denied")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
