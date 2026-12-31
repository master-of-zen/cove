from manage import *

init_admin()
with (B / "run/index.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    reconcile()
if setting("config", {}).get("index", True):
    scan()
else:
    job("index", "paused", "Automatic indexing off")
export()
# Restrict cleanup to Atlas-created files. Never expire originals or staging checkpoints.
cache = B / "cache"
entries_ = []
for p in cache.iterdir():
    if not p.is_file() or not re.match(
        r"^(?:[a-f0-9]{64}_|[a-f0-9]{48}\.zip$|tmp.{8}\.)", p.name
    ):
        continue
    try:
        st = p.stat()
    except FileNotFoundError:
        continue
    entries_.append((st.st_mtime, st.st_size, p))
total = sum(s for _, s, _ in entries_)
for ts, size, p in sorted(entries_):
    age = time.time() - ts
    if age > 3600 and (
        total > 8 * 1024**3 or age > 7 * 86400 or p.name.startswith("tmp")
    ):
        p.unlink(missing_ok=True)
        total -= size
job("cache", "ready", f"{total / 2**30:.2f} GiB derived previews and temporary files")
for p in cache.glob("*_tiles"):
    if (
        re.fullmatch(r"[0-9a-f]{64}_-?\d+_tiles", p.name)
        and p.is_dir()
        and not p.is_symlink()
        and time.time() - p.stat().st_mtime > 86400
    ):
        shutil.rmtree(p)
