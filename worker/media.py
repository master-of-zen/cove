from catalog import *
import tempfile, struct, math, base64

CACHE = B / "cache"


def item(i):
    r = c.execute(
        "select i.*,f.path,f.hash,f.state,f.mtime,f.bytes from items i join files f on f.id=i.fid where i.id=? and f.state='live'",
        (i,),
    ).fetchone()
    if not r:
        raise FileNotFoundError()
    return r


def key(r):
    return r["hash"] + "_" + str(r["member"])


def atomic(p, fun):
    fd, tmp = tempfile.mkstemp(dir=CACHE, suffix=p.suffix)
    os.close(fd)
    tmp = Path(tmp)
    try:
        fun(tmp)
        if not tmp.stat().st_size:
            raise ValueError("No preview")
        tmp.replace(p)
    finally:
        tmp.unlink(missing_ok=True)


import functools, contextlib


@functools.lru_cache(maxsize=3)
def zip_reader(p, h):
    return zipfile.ZipFile(p)


def extract(r):
    p = readfile(r)
    j = r["member"]
    if j < 0:
        return p
    out = CACHE / (key(r) + "." + r["ext"])
    if out.is_file() and out.stat().st_size == r["size"]:
        return out
    if (
        not allowed(r["name"])
        or r["size"] > 2**31
        or shutil.disk_usage(B).free < 5 * 1024**3
    ):
        raise ValueError("Unavailable")

    def copy(tmp):
        with tmp.open("wb") as dst:
            if p.suffix.lower() == ".zip":
                with contextlib.nullcontext(zip_reader(p, r["hash"])) as z:
                    m = z.infolist()[j]
                    if m.filename != r["name"] or m.file_size != r["size"]:
                        raise ValueError("Member changed")
                    with z.open(m) as src:
                        shutil.copyfileobj(src, dst, 256 * 1024)
            else:
                import libarchive

                with libarchive.file_reader(str(p)) as a:
                    for i, m in enumerate(a):
                        if i != j:
                            continue
                        if not m.isfile or m.pathname != r["name"]:
                            raise ValueError()
                        for b in m.get_blocks():
                            if dst.tell() + len(b) > r["size"]:
                                raise ValueError()
                            dst.write(b)
                        break
            if dst.tell() != r["size"]:
                raise ValueError("Incomplete member")

    atomic(out, copy)
    return out


# These three reviewed Lofty Airport JPEGs are 18,000 by 29,400 pixels.
# Restrict the larger decoder budget to the exact print originals.
LARGE_PRINTS = {
    "4e3c93ac4714ded8caa1fc906cb3bdc7aefbd1305ce03f164252de450156efa9",
    "2e9db3e492be3c77cd04a802ee4115ad80a7a39808656aa0a730795d1ce2ce3e",
    "3bfe3a40fb09c44791dddf3766e53b7d409c803cdd3afebca5f6487f02a9fc21",
}


def isolated(p, args, timeout=32, outdir=None, *, large_print=False):
    # Private network and mount namespaces. Only one input file is visible.
    cmd = [
        "bwrap",
        "--die-with-parent",
        "--unshare-all",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib",
        "/lib64",
        "--symlink",
        "usr/bin",
        "/bin",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--ro-bind",
        str(B / "tess"),
        "/tess",
        "--ro-bind",
        str(p),
        "/input",
        "--chdir",
        "/tmp",
        "--clearenv",
        "--setenv",
        "PATH",
        "/usr/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "LANG",
        "C.UTF-8",
        "--setenv",
        "TESSDATA_PREFIX",
        "/tess",
        "--",
        "prlimit",
        "--as=4800000000" if large_print else "--as=1800000000",
        "--cpu=110" if large_print else "--cpu=30",
        "--",
        *args,
    ]
    if outdir:
        cmd[1:1] = ["--bind", str(outdir), "/output"]
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=timeout,
    ).stdout


def photo(r, p, target=None):
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 125000000
    if r["ext"] in video:
        return Image.open(
            io.BytesIO(
                isolated(
                    p,
                    [
                        "ffmpeg",
                        "-threads",
                        "1",
                        "-i",
                        "/input",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=720:-2",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "png",
                        "-",
                    ],
                )
            )
        )
    if r["ext"] in ["uvtt", "dd2vtt"]:
        if r["size"] > 180000000:
            raise ValueError()
        return Image.open(
            io.BytesIO(base64.b64decode(json.loads(p.read_bytes())["image"]))
        )
    if r["ext"] == "svg":
        return Image.open(
            io.BytesIO(
                isolated(
                    p,
                    [
                        "magick",
                        "-limit",
                        "memory",
                        "160MiB",
                        "svg:/input",
                        "-thumbnail",
                        "1200x1200",
                        "png:-",
                    ],
                )
            )
        )
    image = Image.open(p)
    if target and image.format == "JPEG":
        # Request decoder downsampling before allocating a full print raster.
        image.draft("RGB", (target, target))
    return ImageOps.exif_transpose(image)


def tiles(r, p, page):
    if r["ext"] not in ("png", "jpg", "jpeg", "webp"):
        raise ValueError()
    target = CACHE / (key(r) + "_tiles")
    if not target.exists():
        with (B / "run/tiles.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if not target.exists():
                header = isolated(p, ["vipsheader", "/input"]).decode()
                w, h = map(int, re.search(r": (\d+)x(\d+)", header).groups())
                large = r["hash"] in LARGE_PRINTS and (w, h) == (18000, 29400)
                if (
                    max(w, h) > 64000
                    or (w * h > 200000000 and not large)
                    or shutil.disk_usage(B).free < 8 * 1024**3
                ):
                    raise ValueError()
                with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
                    isolated(
                        p,
                        [
                            "vips",
                            "--vips-concurrency=2",
                            "dzsave",
                            "/input",
                            "/output/map",
                            "--tile-size",
                            "512",
                            "--overlap",
                            "0",
                            "--depth",
                            "one",
                            "--suffix",
                            ".webp[Q=91]",
                        ],
                        135 if large else 65,
                        tmp,
                        large_print=large,
                    )
                    (Path(tmp) / "size.json").write_text(json.dumps([w, h]))
                    Path(tmp).rename(target)
    if page == 1:
        return target / "size.json"
    x = (page - 2) % 128
    y = (page - 2) // 128
    return target / "map_files/0" / f"{x}_{y}.webp"


def make(r, kind, page=1):
    p = extract(r)
    e = r["ext"]
    if kind == "file":
        return p
    if kind == "tile":
        return tiles(r, p, page)
    if kind == "document":
        out = CACHE / (key(r) + "_doc.json")
        if out.exists():
            return out
        if e == "pdf":
            meta = isolated(p, ["pdfinfo", "/input"]).decode(errors="replace")
            v = dict(
                pages=int(re.search(r"Pages:\s+(\d+)", meta)[1]),
                description=meta[:1600],
            )
        elif e in ("docx", "xlsx", "epub", "odt"):
            import xml.etree.ElementTree as ET

            with zipfile.ZipFile(p) as z:
                body = ""
                for m in z.infolist():
                    if m.file_size > 4000000 or not (
                        m.filename
                        in ("word/document.xml", "xl/sharedStrings.xml", "content.xml")
                        or m.filename.endswith(".xhtml")
                    ):
                        continue
                    body += " ".join(ET.fromstring(z.read(m)).itertext())
                    if len(body) > 90000:
                        break
                v = dict(description=body[:90000])
        elif e in books:
            with p.open("rb") as f:
                # Full-length text editions can exceed 90 KB. Bound the preview
                # independently of the original file download.
                limit = 512 * 1024 if e in {"md", "txt"} else 90000
                v = dict(
                    description=f.read(limit).decode("utf-8-sig", errors="replace")
                )
        else:
            raise ValueError()
        atomic(out, lambda tmp: tmp.write_text(json.dumps(v)))
        return out
    if kind == "media":
        if e not in audio | video | {
            "pdf",
            "glb",
            "3mf",
            "gltf",
            "obj",
            "stl",
            "ply",
            "txt",
            "md",
            "csv",
            "gif",
            "webp",
            "png",
            "jpg",
            "jpeg",
        }:
            raise ValueError()
        return p
    out = CACHE / (
        key(r)
        + "_"
        + kind
        + str(page)
        + (".json" if kind in ("scene", "wave") else ".webp")
    )
    if out.is_file():
        return out

    def generate(tmp):
        from PIL import Image

        if kind == "scene":
            if (
                e not in ("json", "dd2vtt", "uvtt", "dungeondraft_map")
                or r["size"] > 180000000
            ):
                raise ValueError()
            v = json.loads(p.read_bytes())
            v = {
                k: v[k]
                for k in (
                    "id",
                    "name",
                    "title",
                    "version",
                    "description",
                    "resolution",
                    "grid",
                    "width",
                    "height",
                    "background",
                    "compatibility",
                    "packs",
                )
                if k in v
            }
            tmp.write_text(json.dumps(v))
            return
        if kind == "wave" and e in audio:
            raw = isolated(
                p,
                [
                    "ffmpeg",
                    "-threads",
                    "1",
                    "-i",
                    "/input",
                    "-ac",
                    "1",
                    "-ar",
                    "100",
                    "-t",
                    "7200",
                    "-f",
                    "s16le",
                    "-",
                ],
            )
            vals = [abs(x[0]) for x in struct.iter_unpack("<h", raw)]
            peak = max(vals + [1])
            step = max(1, len(vals) // 180)
            tmp.write_text(
                json.dumps(
                    [max(vals[i : i + step]) / peak for i in range(0, len(vals), step)]
                )
            )
            return
        n = 480 if kind == "thumb" else 2800
        if r["hash"] in LARGE_PRINTS:
            # libvips can shrink JPEGs during decoding. Serialize with tile jobs.
            with (B / "run/tiles.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                with tempfile.TemporaryDirectory(dir=CACHE) as directory:
                    isolated(
                        p,
                        [
                            "vips",
                            "thumbnail",
                            "/input",
                            "/output/map.webp[Q=86]",
                            str(n),
                            f"--height={n}",
                            "--size=down",
                            "--vips-concurrency=2",
                        ],
                        outdir=directory,
                        large_print=True,
                    )
                    shutil.copyfile(Path(directory) / "map.webp", tmp)
            return
        if e == "pdf":
            a = str(max(1, page))
            raster = isolated(
                p,
                [
                    "pdftoppm",
                    "-f",
                    a,
                    "-l",
                    a,
                    "-scale-to",
                    str(n),
                    "-singlefile",
                    "-jpeg",
                    "/input",
                ],
            )
            im = Image.open(io.BytesIO(raster))
        elif e in {"md", "txt"} and kind in {"thumb", "preview"}:
            import textwrap
            from PIL import ImageDraw, ImageFont

            # A text-only edition has no cover art. Typeset the first lines,
            # without evaluating markup or fetching linked images.
            with p.open("rb") as source:
                text = source.read(8192).decode("utf-8-sig", errors="replace")
            text = re.sub(r"!?\[([^\]]{0,256})\]\([^)]*\)", r"\1", text)
            text = re.sub(r"(?m)^\s*#+\s*|\*\*|\[\[|\]\]", "", text)
            im = Image.new("RGB", (720, 960), "#f6f1e5")
            draw = ImageDraw.Draw(im)
            try:
                font = ImageFont.truetype("DejaVuSans.ttf", 25)
            except OSError:
                font = ImageFont.load_default(size=25)
            draw.rectangle((48, 48, 672, 54), fill="#21776c")
            y = 86
            for line in text.splitlines():
                if y > 875:
                    break
                for part in textwrap.wrap(line.strip(), width=43):
                    if y > 875:
                        break
                    draw.text((48, y), part, font=font, fill="#142127")
                    y += 36
                y += 12
        elif e in img | video | {"svg", "dd2vtt", "uvtt"}:
            im = photo(r, p, n)
        elif e in archives:
            first = c.execute(
                "select id from items where fid=? and member>=0 and ext in ('jpg','webp','png','pdf') and size<160000000 order by size>=20000000,member limit 1",
                (r["fid"],),
            ).fetchone()
            if not first:
                raise ValueError()
            shutil.copyfile(make(item(first[0]), kind, page), tmp)
            return
        else:
            raise ValueError()
        im.thumbnail((n, n))
        im.save(tmp, "WEBP", quality=86, method=2)

    atomic(out, generate)
    return out


def bundle(ids, public=False):
    if len(ids) > 200 or not ids:
        raise ValueError()
    rows = [item(i) for i in ids]
    size = sum(r["size"] for r in rows)
    if size > 2**30 or shutil.disk_usage(B).free < 2 * size + 5 * 1024**3:
        raise ValueError("Bundle limit")
    import secrets

    out = CACHE / (secrets.token_hex(24) + ".zip")

    def build(tmp):
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            if public:
                credits = [
                    "Cove Atlas · Originals unchanged. Retain the creators’ credits and notices. See each licence for reuse conditions."
                ]
                for r in rows:
                    a = json.loads(r["attr"])
                    credits.append(
                        "\n".join(
                            [
                                str(r["id"]) + "-" + Path(r["name"]).name,
                                r["pack"],
                                a["credit"],
                                a["source"],
                                a["licence"],
                                a["terms"],
                                a.get("notice", ""),
                            ]
                        )
                    )
                z.writestr("CREDITS.txt", "\n\n".join(credits))
            for r in rows:
                z.write(extract(r), str(r["id"]) + "-" + Path(r["name"]).name)

    atomic(out, build)
    return out


if __name__ == "__main__" and sys.argv[1] in ("bundle", "public-bundle"):
    print(
        json.dumps(
            dict(
                path=str(bundle(json.load(sys.stdin), sys.argv[1] == "public-bundle")),
                name="Cove.zip",
            )
        )
    )
    sys.exit()
if __name__ == "__main__":
    kind, i, n = sys.argv[1:]
    r = item(int(i))
    print(
        json.dumps(
            dict(path=str(make(r, kind, max(1, int(n)))), name=Path(r["name"]).name)
        )
    )
