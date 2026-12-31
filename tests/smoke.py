import os, pathlib, requests, hashlib, json

B = pathlib.Path(os.environ["B"])
url = "http://127.0.0.1:1337/api/"


def login(role):
    r = requests.post(
        url + "login",
        json=dict(
            role=role, password=(B / "private" / (role + ".txt")).read_text().strip()
        ),
    )
    assert r.ok, r
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + r.json()["token"]
    return s


if __name__ == "__main__":
    assert requests.get(url + "status").status_code == 401
    a = login("admin")
    v = login("viewer")
    assert a.get(url + "status").ok
    assert v.post(url + "admin/password", json={}).status_code == 403
    assert v.post(url + "logout").ok and v.get(url + "status").status_code == 401
    print("Authentication and revocation OK")
    v = login("viewer")
    for path in (
        "catalog",
        "find?q=accounting",
        "find?scope=discover&q=castle",
        "item?id=1",
    ):
        r = v.get(url + "read/" + path)
        assert r.ok, r
    d = v.get(url + "read/item?id=1").json()
    assert d["offers"] and d["member"] == -1
    for name in ["thumb", "file"]:
        link = url + "asset/" + name + "/1"
        assert requests.get(link).status_code == 401
        r = v.get(link)
        assert r.ok, r
        if name == "file":
            assert hashlib.sha256(r.content).hexdigest() == d["hash"]
    print("Real offer + map + checksum OK")
    t = v.post(url + "ticket/1", json={}).json()["url"]
    assert requests.get(url[:-5] + t, headers={"Range": "bytes=0-7"}).status_code == 206
    assert requests.get(url[:-5] + t).status_code == 401
    import zipfile, io

    i = v.get(url + "read/find?ext=png&limit=120").json()["items"]
    m = next(x for x in i if x["member"] >= 0)
    data = v.get(url + "asset/file/" + str(m["id"])).content
    f = v.get(url + "read/item?id=" + str(m["id"])).json()
    if f["path"].endswith(".zip"):
        with zipfile.ZipFile(B.parent / f["path"]) as z:
            assert data == z.read(f["name"])
    with zipfile.ZipFile(
        io.BytesIO(v.post(url + "bundle", json=[m["id"]]).content)
    ) as z:
        assert data == z.read(z.namelist()[0])
    print("Single-use streaming, member and bundle OK")
