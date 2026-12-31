# Cove Atlas operations and release checks

## Active deployment

The native NAS project path is `/home/me/NAS/Cove/cove`. The PC sees it through SSHFS under `/home/pc/NAS/NAS/Cove/cove`. Run server commands on the NAS, in the native checkout. Use `deploy/env` for the local environment and NAS-only caches. Keep builds, temporary files, SQLite and workers on the NAS.

| Location relative to the checkout | Purpose |
|---|---|
| ../TTRPG | Originals and the earlier offline catalogue |
| ../TTRPG/Wayfinder/source/catalogue.json | Source catalogue, still required by the scanner |
| ../TTRPG/Wayfinder/acquisition/records.jsonl | Append-only acquisition history with historical paths |
| ../.atlas/data/atlas.db | Live SQLite WAL database including aliases, manual edits, decisions, journal, jobs, FTS and vectors |
| ../.atlas/private | Password hashes, bootstrap passwords until rotation, model and relay keys. Never commit or expose this directory |
| ../.atlas/exports | Current CSV, JSONL, v1 decisions, checksums and audit summary |
| ../.atlas/backups | Metadata snapshots, separate from originals |
| ../.atlas/staging, ../.atlas/trash | Interrupted downloads and reversible deletions |
| ../.atlas/cache, ../.atlas/logs | Regenerable results and service output |

### Public access update

The default experience is a passwordless, licence-reviewed public catalogue. [Review process and evidence](licenses/README.md) describe approved originals and members, withdrawal steps and exact-byte tests. The former Viewer account is labelled Privileged viewer. Its password and admin credentials are unchanged. Neither account is necessary for public access. Sign-in is required for all private API requests. The public endpoint /open/read/catalog should return 200. The original /api/status probe should still return 401. Use the repository root as the working directory so licenses/reviewed.json is available. Retain that file with your code backups. During disaster recovery rebuild the public edition from verified originals and current grants before enabling the gateway.

The web and model listeners bind to loopback on ports 1337 and 19378. The public address is https://37.27.250.150:1337/. Caddy on the VPS terminates TLS. A dedicated key and restricted cove-relay account allow remote forwarding only on 127.0.0.1:14337. The NAS initiates the SSH connection. This avoids a kernel change or NAS reboot. No root login is required by the relay. The VPS identity was pinned using the authenticated administrative connection. The SSH client reports that the VPS lacks a post-quantum key exchange. Plan an OS and SSH maintenance window separately. No upgrade of the host or VTT was performed.

The certificate uses the [Let's Encrypt short-lived IP profile](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/) with Certbot 5.12.1 standalone HTTP validation. Reserve TCP 80 for challenges. Caddy 2.11.9 serves only 1337. Do not configure host-wide HSTS or forward cookies. The cove-renew timer runs every six hours and restarts the gateway after issuance. A failure or less than 36 hours remaining generates a VPS system log alert. No notification recipient is configured.

## Health and recovery

On the NAS, check the admin dashboard and these services.

```bash
systemctl status cove@{web,index,model,vision,text,pairs,fetch} cove-relay cove-backup.timer
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:1337/api/status
sudo tail -n 25 ../.atlas/logs/web.log
```

An anonymous status probe should return 401. A public 502 with a healthy NAS usually means a broken relay. Inspect cove-relay.service and the pinned host key before restarting it. Never disable host checking. A failed renewal can be diagnosed on the VPS with the following commands.

```bash
systemctl status cove-renew.timer cove-renew.service cove-edge.service
/opt/cove-edge/venv/bin/certbot renew --cert-name cove-ip --dry-run --no-random-sleep-on-renew
openssl x509 -in /etc/letsencrypt/live/cove-ip/cert.pem -noout -dates
```

After resolving an error, start cove-renew.service and recheck the served certificate. To take the public service offline, stop cove-edge on the VPS and cove-relay on the NAS. For permanent rollback disable those units and cove-renew.timer. Remove only the dedicated relay key and 99-cove.conf if retiring the account. Validate with sshd -t before reloading SSH. Leave existing VTT services alone.

## Updates and data safety

The checkout uses Rust edition 2024, Cargo.lock, Bun 1.4.2, web/bun.lock and a Python 3.14 virtual environment in ../.atlas/venv. Runtime dependencies include libarchive, Bubblewrap, Poppler, ffmpeg, Tesseract with English and Ukrainian language data, libvips, ImageMagick and the Python packages in deploy/requirements.txt. The existing external runtime includes Iosevka Charon in data/font.ttf, Bun in bin, local model weights and pilot vectors in models, and the CPU build of llama.cpp in llbuild. Preserve these separately. The repository alone is not a complete appliance image.

On the configured NAS, run `deploy/env deploy/update` to build with the locked dependencies, snapshot metadata, migrate the index, rebuild the UI and restart the web and worker units. Update installed unit files separately when changed, then reload systemd. The updater retains the previous binary and switches back on failure to start. For a code rollback, restore the corresponding source revision in a clean checkout, rebuild the UI and reinstall the matching binary. Preserve any unpublished work. Service restarts revoke browser sessions.

All variation posts use the derived `mapsets` table. The indexer refreshes private groups and the publisher calculates public groups independently from the reviewed edition. The private `variation_edits` table stores owner decisions, including intentional separations. Preserve it in backups. The public service overlays decisions only for items with matching approved file and member IDs. It never substitutes private filenames for public names. To force a full non-map regroup when changing inference rules, increment the cache version in `worker/variations.py` and rebuild the reviewed edition. Run `tests/variations.py` for in-memory regression checks. The browser test `tests/variations.cjs` modifies groups and must only target a disposable QA database. `tests/paging.cjs` uses public reads and a temporary token ZIP. If restoring a public edition from before this feature, rebuild it with the current publisher before serving it. Keep the public and private indexes separate. For regression checks run `deploy/env ../.atlas/venv/bin/python tests/map_sets.py` on the NAS, then run `node tests/map_sets.cjs` on the PC with `B` set to the mounted .atlas directory and `ATLAS_URL` set to the server origin. The browser test expects the four public Planar Portals versions. It compares a selected download byte for byte with its ZIP member and checks the credits for all four.

Run `deploy/env ../.atlas/venv/bin/python worker/backup.py` for an on-demand snapshot. The timer runs daily at 04:30 NAS time. It keeps seven verified snapshots. It copies the database through SQLite's backup API and includes password hashes, source catalogue, history and deployment templates. A separate temporary restore runs SQLite quick_check, compares settings, journal, files and aliases, tests search, checks credential permissions and recomputes 16 original digests. A pending directory is never a successful snapshot.

For recovery, stop all cove@ units and the relay. Preserve the existing database, WAL, SHM and source history together before doing anything else. Copy a verified snapshot into an isolated NAS directory and verify its paths and date. Restore atlas.db into an empty data location without stale WAL or SHM files. Preserve font.ttf. Restore the two role hashes with owner-only permissions if needed. Confirm the associated source data and merge any newer acquisition events instead of overwriting them. Check the recovered file paths against the originals, then run the catalogue and export workers. Start web locally and verify sign-in, search and sample downloads before restarting the other units and the relay. Reissue lost credentials locally. The snapshot contains no plaintext password, model key, SSH private key or TLS key.

**A metadata snapshot on the same NAS cannot recover lost originals or survive a failed NAS.** No additional copy of the 24.25 GiB corpus was made. Original-file protection and external backup remain separate. To verify current originals, run `sha256sum --check .atlas/exports/SHA256SUMS` from Cove on the NAS. Expect sustained disk reads.

## Acquisition and AI

Use one acquisition writer. Keep the old PC downloader stopped. The NAS fetch queue is paused. No purchases, credentials, paid-only files or music are part of this workflow. Prefer standalone maps and retain the hold on a VTT module unless the content is distinct. The dated review covers 990 itch.io and 15 direct listings. The price field records discovery data, which can become stale. See the administrator's FreeReview.csv for actual download outcomes, per-file rights evidence, publisher links, private paths, hashes and unresolved cases.

1. Run the following scripts on the NAS from the repository with `deploy/env ../.atlas/venv/bin/python worker/SCRIPT.py`. Keep the reviewed data under `../.atlas/review/` private. Back up that directory with the ledger. Page and result checkpoints are resumable. Archive old pages, documents.json and file checkpoints before a fresh audit. Preserve no-vision.json and previous evidence.
2. Run `review` to check pages. Review creator restrictions before ingest. Add relevant offer IDs to the JSON array in no-vision.json before enabling image analysis. This excludes every linked original from the vision queue, ranking and feedback. Remove derived vectors for newly excluded material. Document text extraction runs independently.
3. Stop cove@fetch during ingestion. Run `direct_review` for approved publisher document hosts, `collect` for anonymous itch.io downloads and `supplement` for individually reviewed file types. Recheck supplements against current uploads first. They are specific to this audit. Do not run the three together. The transfer ledger uses SHA-256 and supports interruption recovery. Restore cove@fetch afterwards. Allow cove@index to reconcile new records.
4. Run `notices` to gather local licence excerpts. Inspect actual notices and the individual work before granting a hash. Review publisher terms, credit, third-party material and conflicts as described in [the release guide](licenses/README.md). Run `free_report` after indexing and each publication to update the admin-only snapshot. The live Downloads.csv and SHA256SUMS exports refresh separately. For immediate reconciliation run `export` followed by `deploy/env ../.atlas/venv/bin/python tests/free_review.py` after the index is current.

The queue, archive-member index, derived images and text are independent. Search for filenames immediately. Document and semantic coverage grows in the background. The model is local and uses no metered API. Cloud preference is recorded only. No connector was verified for included subscription inference. Job state lives in SQLite. Pauses apply between units of work. Forecast image coverage from the current jobs, since throughput depends on disk and CPU load. Cache cleanup removes old derived files and evicts eligible results above the soft 8 GiB threshold. Tiles expire after a day. Protected originals and unfinished transfers do not participate in eviction.

## Verified release

| Change | Commit |
|---|---|
| NAS foundation | a319094 |
| Inventory | bb06d3b |
| Spirit library | bb87950 |
| Previews | 9060e9a |
| Search and AI | 85cfd36 |
| Acquisition | afeca7a |
| Administration | 36bae13 |
| HTTPS and relay | a2def8b |
| Final tuning and checks | f08a7ff |

The optimized public-library executable SHA-256 is `3b55fce54b3469b19b83c96b4b30da7a9dd96b38a67dea77eeb2f3360011688c`. The figures below refer to the original private release.

- Verified 504 distinct original hashes and paths, 511 linked records, 306,065 archive members, 306,569 total entries and a full match between item and FTS IDs. The import added 25 new PDF files and one duplicate reference across three new publisher listings. All 504 files link to Discover. Both named creators are in the catalogue.
- On the Ryzen 5600G NAS with background workers active, two authenticated sessions issued 30 timed queries while reading a 32 MiB range from a 3.92 GB archive. The initial tuned build measured local p95 271 ms, public p95 924 ms. Three warm map thumbnails took 45 ms locally and 336 ms remotely. Tests use a bounded range, not a full large-file transfer. Full grouping queries can take seconds. Final optimized public browser runs reached the first viewer tile in 1.48 s and admin tile in 1.33 s including sign-in. Timing is workload dependent.
- Local and public login, anonymous denial, viewer management rejection, password revocation, admin preference isolation, item deep links, single-use download, member digest, ZIP bundle, page thumbnails, 580% map zoom, archive inspection, viewports 320/390/768/1440 and English/Ukrainian and image queries were exercised. A temporary library covered a 3D mesh, silent waveform, video, archive, text, inert scene, broken PDF, upload, rename, tags, deletion, restore and partial transfer. Browser and parser support can still vary by individual file.
- The VPS returned 502 with the tunnel stopped and recovered to 401 for an anonymous API call after reconnection. Local access continued. Existing 30000 and 40000 process IDs stayed unchanged and 30000 still returned 302. Certificate issuance, simulated renewal, timer activation and an expiry threshold check passed.
- Unit startup and restart were verified. No physical NAS reboot or PC shutdown was performed. Continuous indexing is still running. No claim is made that every preview or inference has finished. Unrecognized proprietary formats offer the original when available. The site is intended for trusted users, with no external security audit.

Browser checks in tests use this PC's installed Playwright and Chromium. Set B to the absolute mounted .atlas path and point TMPDIR and XDG_CACHE_HOME to its tmp and cache subdirectories. Run tests/ui.cjs, tests/journey.cjs and tests/tiles.cjs with Node. ATLAS_URL selects the remote endpoint for journey.cjs and tests/load.py. The tile fixture refers to original ID 107. Tests using bootstrap credentials stop working after rotation. Never restore old passwords just to run a test. On the NAS, tests/recovery.py creates a disposable library. tests/families.py serves a disposable fixture on loopback 19447 for tests/families.cjs through an SSH forward.
