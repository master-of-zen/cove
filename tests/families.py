"""A short-lived, loopback-only test library. No real credentials or content."""

import os, tempfile, sys, shutil, subprocess, time, json, zipfile, wave
from pathlib import Path

real = Path(os.environ["B"])
with tempfile.TemporaryDirectory(dir=real / "tmp") as d:
    b = Path(d) / ".atlas"
    for name in ["data", "private", "run", "cache", "staging"]:
        (b / name).mkdir(parents=True)
    for name in ["public", "venv", "tess"]:
        (b / name).symlink_to(real / name)
    os.environ["B"] = str(b)
    sys.path.insert(0, "worker")
    from manage import *

    (WF / "source").mkdir(parents=True)
    AC.mkdir()
    (WF / "source/catalogue.json").write_text('{"creators":[]}')
    FORM.touch()
    p = Path(d)
    (p / "mesh.obj").write_text(
        "v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 2 3\nf 1 4 2\nf 1 3 4\nf 2 4 3\n"
    )
    with wave.open(str(p / "silence.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0" * 32000)
    (p / "module.json").write_text(
        '{"title":"Example","version":"1","packs":[],"scripts":["never.js"]}'
    )
    (p / "broken.pdf").write_text("not a document")
    (p / "notes.md").write_text("safe <script>alert(1)</script>")
    with zipfile.ZipFile(p / "collection.zip", "w") as z:
        z.writestr("member.txt", "fixture")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=240x240:d=1",
            "-an",
            str(p / "still.webm"),
        ],
        check=True,
    )
    for f in p.iterdir():
        if f.is_file():
            os.utime(f, (1, 1))
    scan()
    init_admin()
    exe = real / "bin/cove-atlas"
    subprocess.run([exe, "init"], check=True)
    os.environ["COVE_TEST_PORT"] = "19447"
    proc = subprocess.Popen([exe])
    signal = real / "tmp/fixture-ready"
    try:
        time.sleep(0.5)
        signal.write_text(str(b))
        for _ in range(180):
            if not signal.exists():
                break
            time.sleep(1)
    finally:
        proc.terminate()
        proc.wait()
        signal.unlink(missing_ok=True)
