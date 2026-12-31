"""Recheck uncredentialed official document links. Fetch newly listed character sheet archives."""

from collect import inspect_file
from review import *

DOMAINS = {
    "trilemma.com",
    "www.trilemma.com",
    "bladesinthedark.com",
    "downloads.paizo.com",
    "paizo-images.s3-us-west-2.amazonaws.com",
    "media.dndbeyond.com",
    "www.chaosium.com",
    "downloads.chaosium.com",
}


def check_documents():
    pages = {o["id"]: o for o in listings() if o["channel"] == "Direct"}
    urls = {
        v: k.split(":")[0]
        for k, _, _, _, v, _, _ in json.loads((AC / "directlinks.json").read_text())
    }
    for k in [
        "bitd",
        "paizo3",
        "tril",
        "coc",
        "coc-adventures",
        "coc-investigators",
        "dnd-sheets",
        "srd",
    ]:
        for _, v in json.loads((PAGES / (k + ".json")).read_text()).get("links", []):
            if v.lower().endswith((".pdf", ".zip")):
                urls.setdefault(v.replace("http://", "https://"), k)
    path = OUT / "documents.json"
    doc = json.loads(path.read_text()) if path.exists() else {}
    with requests.Session() as s:
        for v, k in urls.items():
            parts = url.urlsplit(v)
            if (
                parts.scheme != "https"
                or parts.hostname not in DOMAINS
                or parts.query
                or v in doc
            ):
                continue
            fn = url.unquote(parts.path.split("/")[-1])
            if re.search("music|audio|foundry|soundtrack", fn, re.I):
                continue
            try:
                if k == "dnd-sheets" and ext(fn) == "zip":
                    key = k + ":" + hashlib.sha256(v.encode()).hexdigest()[:16]
                    p = STAGE / (hashlib.sha256(key.encode()).hexdigest() + ".part")
                    h = transfer(s, v, p)
                    inspect_file(p, fn)
                    commit(pages[k], key, fn, p, h)
                    status = "Verified ZIP"
                else:
                    with s.get(
                        v, stream=True, headers={"Range": "bytes=0-31"}, timeout=20
                    ) as r:
                        if r.status_code not in [200, 206]:
                            raise Hold("HTTP " + str(r.status_code))
                        magic = r.raw.read(32, decode_content=True)
                        if not magic.startswith((b"%PDF", b"PK\x03\x04")):
                            raise Hold("Review response")
                        status = "File header verified"
            except Exception as e:
                status = why(e)
            doc[v] = [k, status]
            record(path, doc)
            if status == "HTTP 429":
                break
            time.sleep(0.5)
    print(collections.Counter(r[1] for r in doc.values()))


if __name__ == "__main__":
    check_documents()
