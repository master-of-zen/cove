from acquire import *


def write(name, data):
    p = EXPORT / name
    temp = p.with_suffix(".new")
    temp.write_text(data)
    temp.replace(p)


def spreadsheet(name, rows):
    f = io.StringIO()
    w = csv.writer(f)
    for row in rows:
        w.writerow(
            [
                "'" + str(x)
                if isinstance(x, str) and x.lstrip().startswith(("=", "@", "+", "-"))
                else x
                for x in row
            ]
        )
    write(name, "\ufeff" + f.getvalue())


def export():
    lock = (B / "run/export.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    events = list(entries())
    latest = {r["id"]: r for r in events}
    files = c.execute("select * from files where state='live' order by path").fetchall()
    refs = {
        r["id"]: r
        for r in c.execute(
            "select s.id,f.path,f.state,f.hash from sources s join files f on f.id=s.fid"
        )
    }
    # A listing-level timeout from an earlier pass is obsolete once the
    # listing has a current review. Preserve all history and file-level holds.
    reviewed = {
        k: json.loads(summary)
        for k, summary in c.execute(
            "select id,json_extract(info,'$.review') from offers where json_type(info,'$.review')='object'"
        )
    }
    names = [
        "Status",
        "Creator",
        "Collection",
        "File",
        "Bytes",
        "Cove relative path",
        "Publisher page",
        "SHA-256",
        "Record ID",
        "Recorded",
    ]
    downloads = [names]
    issues = [names]
    seen = collections.defaultdict(set)
    for key, r in latest.items():
        if key in reviewed and key not in refs:
            continue
        f = refs.get(key)
        p = f["path"] if f else ""
        status = r["status"]
        if f and f["state"] != "live":
            status = f["state"]
        if f and f["state"] == "live":
            seen[key.split(":")[0]].add(p)
        out = downloads if status in ("Saved", "Duplicate") and p else issues
        out.append(
            [
                status,
                r["creator"],
                r["title"],
                r.get("filename", Path(p).name),
                r.get("size"),
                p,
                r["source"],
                r.get("sha"),
                key,
                r.get("time"),
            ]
        )
    for r in files:
        if r["path"] not in {f["path"] for f in refs.values()}:
            downloads.append(
                [
                    "Local",
                    "Local",
                    "",
                    Path(r["path"]).name,
                    r["bytes"],
                    r["path"],
                    "",
                    r["hash"],
                    "file:" + str(r["id"]),
                    "",
                ]
            )
    d = setting("decisions", dict(v=1, people={}, offers={}))
    offers = [
        [
            "Creator",
            "Offer",
            "Channel",
            "Price",
            "Currency",
            "Period",
            "Retention",
            "URL",
            "Status",
            "Notes",
            "Downloaded",
            "Locations",
            "ID",
            "Category",
            "System",
            "Language",
            "Genre",
            "Creator rating",
            "Creator notes",
        ]
    ]
    for key, raw in c.execute("select id,info from offers order by creator"):
        o = json.loads(raw)
        dec = d["offers"].get(key, {})
        person = d["people"].get(o["cid"], {})
        offers.append(
            [
                o.get(x)
                for x in [
                    "creator",
                    "title",
                    "channel",
                    "price",
                    "currency",
                    "period",
                    "keep",
                    "url",
                ]
            ]
            + [
                dec.get("status"),
                dec.get("notes"),
                len(seen[key]),
                "\n".join(sorted(seen[key])),
                key,
            ]
            + [o.get(x) for x in ["category", "system", "language", "genre"]]
            + [person.get("rating"), person.get("notes")]
        )
        if not seen[key] and (key not in latest or key in reviewed):
            status = reviewed.get(key, {}).get("outcome") or "Review"
            issues.append(
                [
                    status,
                    o["creator"],
                    o["title"],
                    "",
                    "",
                    "",
                    o.get("downloadUrl", o["url"]),
                    "",
                    key,
                    "",
                ]
            )
    spreadsheet("Offers.csv", offers)
    spreadsheet("Downloads.csv", downloads)
    spreadsheet("Queue.csv", issues)
    write("Decisions.json", json.dumps(d, ensure_ascii=False, indent=2))
    write(
        "History.jsonl",
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in events),
    )
    write("SHA256SUMS", "".join(r["hash"] + "  " + r["path"] + "\n" for r in files))
    free, total = shutil.disk_usage(B).free, shutil.disk_usage(B).total
    summary = f"{len(files)} live files · {len(downloads) - 1} linked records · {len(offers) - 1} offers · {len(issues) - 1} queue and review rows"
    write(
        "Audit.txt",
        time.ctime()
        + "\n"
        + summary
        + "\n"
        + str(collections.Counter(r["status"] for r in latest.values()))
        + "\nPaths start at Cove. Historical source paths are immutable.\n",
    )
    job("exports", "ready", summary)
    job("storage", "ready", f"{free / 2**40:.2f} TiB free of {total / 2**40:.2f} TiB")


if __name__ == "__main__":
    export()
