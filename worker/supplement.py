"""Second pass for confirmed map media, art files and named-but-extensionless uploads."""

from collect import *

# Per-listing exceptions after reviewing the actual publisher's file list.
maps = {
    "it1032578",
    "it5415305",
    "it5730926",
    "it1514061",
    "it5625453",
    "it5075144",
    "it893682",
}
movies = {
    "it5034100",
    "it5153095",
    "it5581958",
    "it5597826",
    "it2567844",
    "it4835421",
    "it4832977",
}
sfx = {
    "it2098555",
    "it2646561",
    "it3861390",
    "it5173118",
    "it5598062",
    "it5784802",
    "it4284219",
    "it4574290",
}
sheets = {
    "it2665137",
    "it2666582",
    "it2803923",
    "it3143506",
    "it3619492",
    "it3619596",
    "it3677992",
}
extras = {"it3340854": {"afdesign~lock~"}, "it4181522": set(), "it4412781": {"zip"}}
# Game rules and powers only. No map modules. Never install or run any archive.
compendia = {
    "it4574591",
    "it5109626",
    "it5109644",
    "it5119424",
    "it5148024",
    "it5149246",
    "it5615139",
    "it5615204",
}
for k in ("it4914164", "it5219666", "it5255843"):
    extras[k] = {"zip"}
extras["it5132396"] = {"png~"}
extras["it5287662"] = {"afpackage"}
extras["it732931"] = {"", "lst", "zip"}  # InDesign font lists and bundled design files
# These source/demo files remain inert inside private archives. They are
# excluded from media routes, executable previews and public grants.
extras.update(
    {
        "it4574591": {"", "log", "old"},
        "it5353008": set(),
        "it5379968": {"html", "js"},
        "it4333780": {"html", "js"},
        "it5325502": {"rpy", "webm", "mp4", "apng", "html"},
        "it5434414": {"tscn", "tres", "gdshader", "gd", "godot", "gdshaderinc"},
        "it5440918": {"js", "html"},
        "it5497623": {"js", "html"},
    }
)
movies.update({"it5235222", "it5598085", "it5415305"})
sfx.update({"it5508382", "it5834779"})
reviewed = compendia | movies | maps | sfx | sheets | set(extras)


def candidate(k, n, r):
    if n.startswith(("http:", "https:")):
        return False
    if r in ["Tracked", "Transferred", "Recovered"]:
        return False
    if k in {"it4137823", "it4864036"}:
        return ext(n) in ("afdesign", "json")
    if k in reviewed:
        return True
    if r.startswith("Archive review: ") and r.split(": ", 1)[1] in passive:
        return True
    if r == "Review format" and ext(n) in misc:
        return True
    return False


def run_more():
    lock = (B / "run/fetch.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    c.execute("pragma busy_timeout=180000")
    setup()
    resume()
    for o in sorted(listings(), key=lambda x: x["id"] != "it893682"):
        k = o["id"]
        p = RESULTS / (k + ".json")
        if not p.exists():
            continue
        obj = json.loads(p.read_text())
        retry = {n for n, r in obj if candidate(k, n, r)}
        if not retry:
            continue
        u = o["url"]
        out = [x for x in obj if x[0] not in retry]
        resolved = set()
        try:
            with requests.Session() as s:
                for fid, n, b, pg in free(s, u):
                    if "" not in retry and n not in retry:
                        continue
                    if music.search(n) or (ext(n) in audio and k not in sfx):
                        continue
                    resolved.add(n)
                    key = k + ":" + fid
                    if c.execute(
                        'select 1 from sources join files f on f.id=fid where sources.id=? and f.state="live"',
                        [key],
                    ).fetchone():
                        out.append([n, "Tracked"])
                        continue
                    if k not in reviewed | {"it4137823", "it4864036"} and reason(
                        o, n, {}
                    ):
                        out.append([n, reason(o, n, {})])
                        continue
                    tmp = STAGE / (hashlib.sha256(key.encode()).hexdigest() + ".part")
                    try:
                        h = transfer(s, button(s, u, fid, b, pg), tmp)
                        fn = (
                            n
                            if k not in maps or ext(n) in passive | archives
                            else n.replace(".zip OLD PACK", " OLD PACK")
                        )
                        if k == "it5434414" and fn.startswith("Godot"):
                            fn += ".zip"
                        if k == "it893682" and fn.endswith("(PDF)"):
                            fn += ".pdf"
                        if k == "it3143506":
                            fn = fn.split(" (2k")[0]
                        if k in sheets and not ext(fn):
                            fn += ".json" if "JSON" in fn else ".txt"
                        if k == "it4181522" and "Doc Version" in fn:
                            fn += ".docx"
                        fn = inspect_file(
                            tmp,
                            fn,
                            video
                            if k in movies
                            else audio | {"asd", "sfk"}
                            if k in sfx
                            else extras.get(k, ()),
                            compendium=k in compendia,
                        )
                        commit(o, key, fn, tmp, h)
                        out.append([n, "Recovered"])
                    except Exception as e:
                        log(note(o, key, why(e), filename=n))
                        out.append([n, why(e)])
                        if isinstance(e, Hold):
                            tmp.unlink(missing_ok=True)
                        if why(e) == "HTTP 429":
                            return
                    time.sleep(0.5)
            if resolved:
                out.extend(x for x in obj if x[0] in retry - resolved and x[0])
                record(p, out)
        except Exception as e:
            print(k, why(e), flush=True)
            if why(e) == "HTTP 429":
                return
        print(k, len(out), flush=True)
        time.sleep(0.8)


if __name__ == "__main__":
    run_more()
