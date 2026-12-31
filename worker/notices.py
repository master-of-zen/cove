"""Extract candidate notices to the private audit folder. No automatic publication."""

import libarchive
from media import isolated
from review import *

NOTICES = OUT / "notices"
NOTICES.mkdir(exist_ok=True)


def extract_notices(p):
    t = ext(p.name)
    if t in ("txt", "md"):
        yield p.name, p.read_bytes()[:200000].decode(errors="replace")
    elif t == "pdf":
        yield (
            p.name,
            isolated(p, ["pdftotext", "-enc", "UTF-8", "/input", "-"]).decode(
                errors="replace"
            ),
        )
    elif t == "zip":
        with zipfile.ZipFile(p) as ar:
            for entry in ar.infolist():
                n = entry.filename
                if (
                    not entry.is_dir()
                    and entry.file_size < 300000
                    and (
                        ext(n) in ("txt", "md", "rtf")
                        or re.search(r"(license|licence|COPYING|readme)$", n, re.I)
                    )
                ):
                    yield n, ar.read(entry).decode(errors="replace")
    elif t in archives:
        with libarchive.file_reader(str(p)) as ar:
            for entry in ar:
                n = entry.pathname or ""
                if (
                    entry.isfile
                    and entry.size
                    and entry.size < 300000
                    and (
                        ext(n) in ("txt", "md", "rtf")
                        or re.search(r"(license|licence|COPYING|readme)$", n, re.I)
                    )
                ):
                    yield n, b"".join(entry.get_blocks()).decode(errors="replace")


def check_one(r):
    dst = NOTICES / (r["hash"] + ".json")
    if dst.exists():
        return
    info = {"files": {}}
    try:
        p = readfile(r)
        for name, raw in extract_notices(p):
            text = " ".join(raw.split())
            found = [
                text[max(0, m.start() - 100) : m.end() + 240]
                for m in rights.finditer(text)
            ][:24]
            if found:
                info["files"][name] = found
    except Exception as e:
        info["error"] = type(e).__name__
    record(dst, info)


def scan_notices():
    for r in c.execute(
        "select distinct f.* from files f join sources s on f.id=s.fid where state='live'"
    ).fetchall():
        check_one(r)


if __name__ == "__main__":
    scan_notices()
