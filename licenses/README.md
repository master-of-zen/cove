# Public catalogue review

The public shelf is curated for free downloads and personal, noncommercial games. Each entry in [reviewed.json](reviewed.json) approves exactly one SHA-256 and its specific evidence and credits. A creator, a zero price, a membership, checkout access or a private-game permission alone cannot authorize public hosting. These checks rely on the licence notices supplied by the publishers. They cannot establish ownership of every third-party element. No endorsement by the publishers is implied.

## Scope of the expanded edition

The 2026-12-31 edition contains 309 approved originals and 6,983 separately downloadable archive members. Those 7,292 search results include both the source archives and their contents. Two archive-only offerings contain STL models and nonmusical dice recordings. They display a ZIP label.

The current [grant ledger](reviewed.json) lists all approvals, including additional Trilemma adventures, maps, tiles, portraits, tokens, books, graphic assets and nonmusical dice effects. Individual approvals identify the exact publisher link, credit, licence and rationale. A publisher may specify different licences for different files on one page. For example, the two Lydia Comer archives have separate LICENSE.txt files. The free-listing review CSV is private and includes declined and unresolved items.

Map labels are for browsing. They never grant access. Only approved originals and eligible members of approved archives are exposed. Source designs, fonts, ancillary formats, sound files and related notes can remain inside their unmodified archive without separate public endpoints. CC0 dedications use the Creative Commons public domain URL. A separate Public domain label links to the artist’s explicit declaration. This is used for Gordy Higgins’s original artwork. Selected ZIPs include small, reviewed AppleDouble entries. They remain inside the unmodified archive only. Keep any creator notices in the file.

## Initial edition

| Material | Originals | Evidence and scope |
|---|---:|---|
| [Mad’s Maps, The Twilight Vault](https://madlad99.itch.io/twilight-vault-map-pack) | 1 | Publisher page and pack README agree on [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Includes 32 map images. |
| [Derelict Maps Sampler](https://derelictmaps.itch.io/derelict-maps-sampler) | 11 | Sampler booklet and ten archives contain [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/) notices. Includes 120 map, print and VTT files. Share only unchanged, credited originals for noncommercial use. |
| [Trilemma Adventures](https://blog.trilemma.com/2014/03/tannoch-rest-of-kings.html) | 22 | The individual adventure footers specify [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/) for 20 and [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) for two. Per-file credits include co-authors. Other adventures stay private pending review. |
| [Wizards of the Coast SRDs](https://www.dndbeyond.com/srd) | 11 | Checked the Creative Commons legal page of each included 5.1, 5.2 and 5.2.1 document. The [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) editions retain their prescribed attributions. Excludes the OGL-only copy, conversion guide and character sheets. |
| [First Floor TTRPG, Ривок](https://firstfloor.itch.io/dash-ua) | 3 | Publisher asset licence and Ukrainian translation credits specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| [Dense Forest Camp, Пройдисвіт](https://dense-forest-camp.itch.io/projdysvit) | 1 | The rulebook expressly permits copying and distribution with attribution for noncommercial purposes under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). |

The initial edition contained 49 originals and 152 separately downloadable archive members. Archives retain their internal licence documents. Browser display may involve scaling, conversion, page rendering and temporary overlays. Downloads are unchanged. Bundles add a separate credit file. The full source notices still apply. ShareAlike applies to distributing adaptations under the relevant licence. Do not distribute adaptations of NoDerivatives material.

## Operating the boundary

The public API has a dedicated database and filesystem under `../.atlas/open/current`. The web server exposes selected read, media and bundle operations only. Public requests cannot call private workers with a private database or supply a filesystem path. The grant, live file ID and digest are checked before serving cached and uncached assets. Removing a grant from the ledger, changing its metadata, trashing the original or indexing a replacement withdraws public access on subsequent requests. A broken or missing ledger does not widen access. A previously downloaded file cannot be recalled.

1. Review an original and each archive's contents, publisher identity, explicit redistribution terms, third-party exceptions, attribution, whether the material is available for free, and permitted private play. Leave uncertain works private. Record the exact SHA-256, original name, publisher URL, required credit and evidence. The builder accepts only the licence families and file formats explicitly implemented.
2. On the NAS, from the repository, run `deploy/env ../.atlas/venv/bin/python worker/publish.py`. It creates a fresh edition using copy-on-write when supported, verifies every copied file and rebuilds metadata without personal edits. It then switches the current edition atomically. Only enumerated archive members are exposed separately. Check ancillary formats and third-party credits before approving the entire archive. Review new formats before extending the allowlist. No paid sign-in, automated licence inference or cloud service is involved.
3. Run `deploy/env env ATLAS_URL=http://127.0.0.1:1337 CHECK_ALL=1 ../.atlas/venv/bin/python tests/public.py` on the NAS. Release tests compare the active catalogue with the approved ledger and exercise specific sample IDs and filter counts. Update those fixtures alongside an intentional catalogue revision. Test the public browser with `ATLAS_URL=https://37.27.250.150:1337 node tests/public.cjs` using the PC's NAS test environment described in OPERATIONS.md.
4. For immediate withdrawal of the whole public library, move the current symlink aside. Authentication and the private API are separate. To recover, rebuild only from the reviewed ledger and trusted originals. Keep private directories outside the static web root. Rebuild a new edition after restoring an older database. Review old inactive editions for cleanup when outstanding transfers finish.

These grants apply to the listed third-party works. The repository's software licence covers the software separately.
