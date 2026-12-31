"""One row per zero-price offer, backed by page evidence and the live file registry."""

from export import spreadsheet
from review import *


def read_json(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def disposition(text):
    if re.search(
        r"\b(?:do not|cannot|never|no|not allowed to|may not|can.t)\b.{0,65}\b(?:re.?distribut\w*|re.?upload\w*|resell\w*|repackage\w*|share|sell)|personal use only|all rights reserved|заборонено",
        text,
        re.I,
    ):
        return "Restrictions found — review scope"
    if re.search(
        r"creative commons|creativecommons|\bcc[ -]?(?:by|0)|public domain|may redistribute|free to share|may share|ліцензія CC",
        text,
        re.I,
    ):
        return "Possible permission — needs file review"
    if rights.search(text):
        return "Terms found — no verified hosting grant"
    return "No explicit redistribution notice found"


# Scope notes are never permission. The live hash ledger controls publication.
SCOPE = {
    "iron": "Only text reuse is licensed. Art and design are excluded. https://tomkinpress.com/pages/licensing",
    "it3642169": "Text only. The illustrated edition needs separate permission.",
    "it4214507": "Only text reuse confirmed.",
    "it964108": "The credit applies to source material. No grant confirmed for this pack.",
    "it1603536": "BY-SA metadata conflicts with the BY-ND link.",
    "it4502176": "Asset metadata and creator description specify different terms.",
    "it3633849": "The PDFs and the project page specify different CC terms.",
    "it3361319": "Standalone redistribution specifically prohibited.",
    "it3930746": "Publisher prohibits inclusion in another stock-art collection.",
    "it1153263": "Free paper miniatures for personal use. The CC licence covers a paid file.",
    "it1249004": "Mixed ownership. CC0 applies only to certain folders.",
    "it4907536": "Third-party trademark and licence provisions require review.",
    "it4914164": "Third-party exceptions for game logos and iconography.",
    "it4914580": "Separate licences for portraits and text.",
    "tril": "Only individually licensed editions are public. Three early PDFs lack clear permission.",
    "srd": "Only reviewed CC editions are public.",
    "bitd": "Permission covers the SRD. https://bladesinthedark.com/licensing",
    "dragon": "Free store quickstart. No verified redistribution grant.",
    "opd": "Annual compilation rights need separate review.",
    "tta": "External music excluded.",
    "it4044195": "Reviewed small AppleDouble metadata entries remain in the original archive only.",
    "it2453238": "Pack includes personal image metadata. Separate review needed before publishing.",
    "it4716292": "Archive includes additional RTF and hidden metadata outside the reviewed formats.",
    "it4685611": "Third-party adventure art and additional hidden metadata need review.",
    "it3340854": "Includes application lock files and hidden metadata.",
    "it1780480": "BY-NC notice lacks an explicit version.",
    "it2119760": "BY 4.0 notice refers to the underlying Second Guess System.",
    "it1643394": "Application installers and binaries excluded.",
    "it1511682": "Separate compatibility and trademark terms apply.",
    "it1692107": "Underlying licence does not establish translation rights.",
    "it3877699": "Translation attribution alone does not establish rights to the illustrations.",
    "it4615268": "Mixed archive with sound content and unrecognized member. Held for review.",
    "it4640348": "Mixed audiovisual archive. Soundtrack rights not verified.",
    "it3816786": "Design source format has no standalone public handler.",
    "it4724228": "Permission to share at a game table does not cover public hosting.",
    "it4691486": "Archive includes additional RTF files and hidden system metadata.",
    "it3875446": "Daggerheart SRD, DPCGL and trademark terms also apply.",
    "it4171846": "Attribution requested, but exact licence version not confirmed.",
    "it4706811": "Licence credit refers to the underlying Blades in the Dark material.",
    "it5625453": "A CC0 texture credit does not cover the entire sampler.",
}


for key in [
    "it5109626",
    "it5109644",
    "it5119424",
    "it5148024",
    "it5149246",
    "it5615139",
    "it5615204",
]:
    SCOPE[key] = (
        "Foundry compilation. Underlying system terms alone cannot establish redistribution rights to every included file."
    )
for key in [
    "it1474966",
    "it1513186",
    "it1515436",
    "it1519553",
    "it1529726",
    "it1960382",
    "it2385035",
    "it2402022",
    "it2416986",
    "it2433515",
    "it3478966",
    "it3479399",
    "it3487841",
    "it3501387",
    "it4154694",
    "it4422766",
    "it4463865",
    "it4596096",
    "it4853962",
    "it5333990",
]:
    SCOPE[key] = (
        "Public-domain art, references or tags. No verified grant covering the complete release."
    )
for key in ["it1300421", "it1560003", "it3904244", "it4181522", "it785523"]:
    SCOPE[key] = (
        "Attribution or references to other works. Scope unclear for this download."
    )


def report():
    docs = read_json(OUT / "documents.json", {})
    grants = read_json(Path("licenses/reviewed.json"), [])
    open_db = sqlite3.connect(
        (B / "open/current/.atlas/data/atlas.db").resolve().as_uri() + "?mode=ro",
        uri=True,
    )
    active = {
        json.loads(r[0])["sha256"]: json.loads(r[0])
        for r in open_db.execute("select approval from grants")
    }
    public = {g["sha256"]: g for g in grants if active.get(g["sha256"]) == g}
    saved = collections.defaultdict(dict)
    for key, h, path in c.execute(
        "select offer,hash,path from files join sources on sources.fid=files.id where files.state='live'"
    ):
        saved[key][h] = path
    out = [
        [
            "Listing",
            "Creator",
            "Title",
            "Publisher download",
            "HTTP",
            "Checked UTC",
            "Download check",
            "Acquisition details",
            "Saved originals",
            "Public originals",
            "Reviewed licences",
            "Other rights evidence",
            "Publisher licence URLs",
            "Page excerpt",
            "File notice excerpt",
            "Cove paths",
            "SHA-256",
            "File outcomes",
            "Scope notes",
            "Public credits and source",
            "AI image exclusion",
        ]
    ]
    excluded = set(read_json(OUT / "no-vision.json", []))
    for o in listings():
        key = o["id"]
        d = read_json(PAGES / (key + ".json"), {})
        result = read_json(OUT / "files" / (key + ".json"), [])
        docs_for = [s for k, s in docs.values() if k == key]
        check = "Pending" if not d else "Page unavailable"
        if key == "dragon" and d.get("status") == 403:
            check = "NAS HTTP 403. Publisher confirms a zero-cost checkout with DriveThruRPG delivery."
        if d.get("status") == 200:
            if result and result[0][1] in (
                "Purchase required",
                "Free account claim required",
            ):
                check = result[0][1]
            elif docs_for:
                check = f"{sum(x in ('Verified ZIP', 'File header verified') for x in docs_for)}/{len(docs_for)} file links confirmed"
            elif o["channel"] == "Direct":
                check = {
                    "open-roy-bijster": "Three original ZIPs verified with PNGs and Universal VTT maps",
                    "game-icons-png": "Four publisher ZIP downloads verified with matching contributor inventories",
                    "endless-questing-maps": "16 original images checked against the publisher gallery",
                    "iron": "Alternate creator page — five direct PDF downloads",
                    "opd": "Store page — separate checkout",
                    "pry": "Patreon — individual posts",
                    "tta": "Music excluded",
                    "facore": "Publisher library — saved previously",
                    "fatok": "Publisher library — saved previously",
                }.get(key, "Page only")
            elif "Download or claim" in d.get("buttons", []) and not saved[key]:
                check = "Account claim required or no anonymous files"
            elif result and all(
                s in ("Manual download", "External download") for _, s in result
            ):
                check = "External application or manual download"
            elif result and any(fn for fn, s in result):
                check = "Free file buttons confirmed"
            elif d.get("buttons"):
                check = "Page: " + d["buttons"][0]
            else:
                check = "No public download action located"
        if key.startswith(("cze-", "tom-")) and result and d.get("status") == 200:
            check = o["method"] + " • original files verified"
        paths = saved[key]
        released = [public[h] for h in paths if h in public]
        local = []
        flags = []
        for h in paths:
            notice = read_json(OUT / "notices" / (h + ".json"), None)
            if notice is None or notice.get("error"):
                flags.append("Notice extraction incomplete")
                continue
            for lines in notice["files"].values():
                local += lines
        text = (
            d.get("text", "")
            + " "
            + " ".join(d.get("licences", []))
            + " "
            + " ".join(local)
        )
        label = disposition(text)
        if d.get("status") != 200:
            label = "Page unavailable — rights unresolved"
        if key.startswith("cze-") and paths and not released:
            label = "Private games only. No verified standalone redistribution grant."
        if key.startswith("tom-") and paths:
            label = "Private except for individually approved TOM licence files."
        if released and len(released) == len(paths):
            label = "All saved originals reviewed for publication"
        elif flags:
            label += "; " + flags[0]
        details = collections.Counter(s for _, s in result)
        if docs_for:
            details.update(docs_for)
        out.append(
            [
                key,
                o["creator"],
                o["title"],
                o.get("downloadUrl", o["url"]),
                d.get("status", d.get("error")),
                time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(d["ts"]))
                if "ts" in d
                else "",
                check,
                ", ".join(f"{k} ({n})" for k, n in details.items()),
                len(paths),
                len(released),
                ", ".join(sorted({g["licence"] for g in released})),
                label,
                " ".join(d.get("licences", [])),
                " ".join(d.get("evidence", []))[:1600],
                " ".join(local)[:1400],
                "\n".join(paths.values()),
                "\n".join(paths),
                "\n".join(s + " — " + n for n, s in result)[:30000],
                SCOPE.get(key, ""),
                "\n".join(
                    dict.fromkeys(g["credit"] + " — " + g["source"] for g in released)
                )[:30000],
                "Yes" if key in excluded else "",
            ]
        )
    # Only summary fields go to private Discover. No excerpts, file paths,
    # signed links or automatic approvals in searchable offer metadata.
    c.execute("pragma busy_timeout=180000")
    with c:
        for row in out[1:]:
            check = row[6]
            badge = {
                "Free account claim required": "Free with account",
                "Purchase required": "Purchase required",
            }.get(check)
            summary = dict(
                checked=row[5][:10],
                link=check,
                outcome=row[7] or check,
                badge=badge,
                public=row[9],
                rights=row[11],
                scope=row[18],
            )
            c.execute(
                "update offers set info=json_set(info,'$.review',json(?)) where id=? and json_extract(info,'$.price')=0",
                [json.dumps(summary, ensure_ascii=False), row[0]],
            )
        done = {p.stem for p in (OUT / "files").glob("it*.json")}
        audited = [r[0] for r in out[1:] if r[0] in done]
        if audited:
            c.executemany(
                "insert into attempts values(?,1,'Checked',unixepoch()) on conflict(id) do update set why='Checked',ts=unixepoch() where why!='Checked'",
                [(k,) for k in audited],
            )
    if audited:
        job(
            "itch.io",
            "ready",
            f"{len(audited)} listings checked. See FreeReview.csv for file outcomes and holds.",
        )
    spreadsheet("FreeReview.csv", out)
    print(
        "Total",
        len(out) - 1,
        "saved listings",
        sum(bool(r[8]) for r in out[1:]),
        "public listings",
        sum(bool(r[9]) for r in out[1:]),
    )


if __name__ == "__main__":
    report()
