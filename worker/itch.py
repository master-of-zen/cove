"""Use only the publisher's free-download form and its public file buttons."""

import requests, bs4, re, urllib.parse as url


class Hold(Exception):
    pass


def check(r):
    if r.status_code != 200:
        raise Hold("HTTP " + str(r.status_code))
    return r


def free(s, u):
    host = url.urlsplit(u).hostname
    if not u.startswith("https://") or not host.endswith(".itch.io"):
        raise Hold("Review source")
    r = check(s.get(u + "/purchase", timeout=18, allow_redirects=False))
    b = bs4.BeautifulSoup(r.content, "html.parser")
    if not b.select_one(".direct_download_btn"):
        raise Hold("No free option")
    token = b.select_one("input[name=csrf_token]")
    if not token:
        raise Hold("Manual checkout")
    r = check(
        s.post(
            u + "/download_url",
            data={"csrf_token": token["value"]},
            headers={"Referer": u + "/purchase"},
            timeout=18,
            allow_redirects=False,
        )
    )
    response = r.json()
    if not response.get("url"):
        if "must buy" in str(response.get("errors", "")).casefold():
            raise Hold("Purchase required")
        raise Hold("No public files")
    page = url.urljoin(u, response["url"])
    if url.urlsplit(page).hostname != host or not page.startswith("https://"):
        raise Hold("Manual step")
    b = bs4.BeautifulSoup(
        check(s.get(page, timeout=18, allow_redirects=False)).content, "html.parser"
    )
    files = b.select(".upload:has(.download_btn[data-upload_id])")
    if not files:
        raise Hold("No public files")
    for row in files:
        fid = row.select_one(".download_btn")["data-upload_id"]
        if fid.isdecimal():
            yield fid, row.select_one(".name").get_text(strip=True), b, page


def button(s, u, fid, b, page):
    token = b.select_one("meta[name=csrf_token]")["value"]
    a = check(
        s.post(
            u + "/file/" + fid,
            data={"csrf_token": token},
            headers={"Referer": page, "X-Requested-With": "XMLHttpRequest"},
            timeout=22,
            allow_redirects=False,
        )
    ).json()
    if a.get("lightbox") or a.get("external") or not a.get("url"):
        raise Hold("Manual download")
    v = a["url"]
    if not v.startswith("https://") or not url.urlsplit(v).hostname.endswith(
        (".itch.zone", ".itch.io", ".hwcdn.net", ".cloudflarestorage.com")
    ):
        raise Hold("External download")
    return v
