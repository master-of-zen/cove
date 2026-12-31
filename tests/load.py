"""Two browser-equivalent bearer sessions, repeated warm requests, concurrent bounded transfer."""

import os, sys, time, threading, statistics, concurrent.futures, requests, pathlib

B = pathlib.Path(os.environ["B"])
root = os.getenv("ATLAS_URL", "http://127.0.0.1:1337") + "/api/"


def login():
    s = requests.Session()
    r = s.post(
        root + "login",
        json=dict(
            role="viewer", password=(B / "private/viewer.txt").read_text().strip()
        ),
    )
    r.raise_for_status()
    s.headers.update(Authorization="Bearer " + r.json()["token"])
    return s


def read(s, path):
    r = s.get(root + "read/" + path, timeout=50)
    r.raise_for_status()
    return r.json()


s = login()
a = login()
scenarios = [
    "q=dragon",
    "kind=Maps",
    "q=замок",
    "kind=Assets",
    "tags=river",
    "ext=pdf",
    "scope=discover&q=dragon",
    "originals=1",
    "kind=Maps&q=dragon",
    "q=castle",
]


def run():
    for k in scenarios:
        t = time.monotonic()
        r = read(s, "find?" + k)
        yield round((time.monotonic() - t) * 1000)


print("First pass", list(run()), flush=True)
i = read(a, "find?originals=1&sort=size&limit=1")["items"][0]


def transfer():
    with a.get(
        root + "asset/file/" + str(i["id"]),
        headers={"Range": "bytes=0-33554431"},
        stream=True,
        timeout=40,
    ) as d:
        assert d.status_code == 206
        n = 0
        for b in d.iter_content(131072):
            n += len(b)
            time.sleep(0.022)
        assert n == 33554432
    return n


with concurrent.futures.ThreadPoolExecutor(1) as pool:
    f = pool.submit(transfer)
    times = list(run()) + list(run()) + list(run())
    print(
        "Warm",
        times,
        "p95",
        sorted(times)[28],
        "ms",
        f.result(),
        "bytes of",
        i["size"],
        flush=True,
    )
maps = read(s, "find?originals=1&kind=Maps&sort=name&limit=3")["items"]


def thumb(m):
    r = s.get(root + "asset/thumb/" + str(m["id"]))
    r.raise_for_status()
    assert r.content[:4] == b"RIFF"


with concurrent.futures.ThreadPoolExecutor(3) as pool:
    for _ in range(2):
        t = time.monotonic()
        list(pool.map(thumb, maps))
        print("3 map previews", round((time.monotonic() - t) * 1000), "ms")
for text in ["castle", "замок"]:
    r = s.post(root + "semantic", json={"text": text})
    r.raise_for_status()
    assert r.json()["ids"]
ref = __import__("base64").b64encode(s.get(root + "asset/thumb/1").content).decode()
assert s.post(root + "semantic", json={"image": ref}).json()["ids"]
print("Bilingual and reference searches OK")
for session in [s, a]:
    session.post(root + "logout")
