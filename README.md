# Cove Atlas

Atlas serves a public collection and a private tabletop library from the NAS. Rust handles authentication, search, administrative routes, file delivery and HTTP ranges. Python workers handle filesystem transactions, extraction, OCR, image analysis and downloads. The browser uses TypeScript and the Spirit theme. Assets and catalogue records stay under Cove, outside this repository.

## Open the library

- [Local Atlas](http://127.0.0.1:1337/) uses a loopback-only SSH forward to the NAS. The PC starts no application server. Run `deploy/local` on the PC after reboot or logout to restore the transient forward. This avoids installing a service or key on the PC. Check that cove-local.service owns the forward before entering credentials.
- [Remote Atlas](https://37.27.250.150:1337/) works independently of the PC. Use HTTPS and a valid certificate. Public visitors enter immediately. **Sign in** opens the Privileged viewer and Administrator options. Sign out returns to the public collection.
- The two initial passwords are in separate files under `../.atlas/private`, readable by the NAS owner. Keep admin.txt private. Share the public URL alone for the public collection. The existing viewer password opens all private material in read-only mode, including downloads. Give that password only to trusted people entitled to those files. A password does not grant redistribution rights.
- **Manage Atlas → Access** changes a password and revokes that role's sessions. Rotation removes its initial text file. Store the new password securely. Sessions expire after 12 hours and on server restart. The site uses tab-scoped bearer tokens. Avoid sharing an unlocked browser session.
- The admin has synchronized preferences. Viewer favourites, history, bookmarks, filters and sidebar order are local to each browser profile and origin. People sharing a browser profile share its viewer preferences.

## Free-listing audit

Administrators can download **FreeReview.csv** from the export controls. The report records the last publisher check, acquisition outcomes, saved and public originals, licence evidence, paths and checksums. Open a record in Discover for its publisher link. Pricing and availability can change. The timestamp indicates when Atlas checked each page. Signed-in Discover shows the last download check and rights summary. A purchase or account badge overrides the original zero-price label where the publisher's current download flow differs.

## Public library

Public browsing, search, previews, individual downloads and collections use a separate, reviewed catalogue. The licence selector narrows this collection. Open an item for the original source, credits and licence. **Download from Atlas** saves a local copy. The adjacent publisher link opens the original PDF or download page in a new tab. For itch.io, choose **Download Now** and look for the filename shown in Atlas. Individual maps link to their parent pack. Free listings in Discover also link to their publisher. Keep attribution and notices. Public bundles include CREDITS.txt.

The public collection is for private games. Some licences limit commercial use, derivatives or how adaptations can be shared. See the [review ledger and publication process](licenses/README.md). Free prices, admin notes and new downloads never grant public visibility. The full private catalogue, AI image search, private metadata and administrative tools require sign-in. Public and privileged viewer preferences are stored separately.

## Browse and select

Home shows recent items, favourites, new originals and suggestions. Customize sidebar changes the recommendation query and preferred grouping. Press / to search. Search stays in the current scope and shows counts and suggestions elsewhere. Switch between Library and Discover with the widening action.

- **Library** browses both original files and members of archives. Choose Originals only for the physical files. Choose Gallery, Bookshelf, Table, Map viewer, Folders or Collections, or leave Automatic enabled. Filters support required words, any words, exclusions, tags, sizes, systems, language and custom fields. Save searches to run them against the latest index.
- **[Maps](https://37.27.250.150:1337/#maps)** and **[Discover maps](https://37.27.250.150:1337/#discover-maps)** share a filter bar. Choose a type, then narrow by environment or grid. For example, [cities and towns](https://37.27.250.150:1337/#maps/city) includes settlements and streets. [Battle maps](https://37.27.250.150:1337/#maps/battle) includes tactical locations. Type counts overlap because a fighting arena can also be a building. A pack in Discover can span several types. Reset map filters keeps your text query. Use **More options** on a phone for grouping and saved searches.
- **Classification** uses names, pack descriptions, formats, genre and tags. Unknown or ambiguous files can appear under Other maps. A missing grid label means Atlas has no clear evidence. The administrator can add comma-separated tags in Edit item such as `map:city, map:battle, map:gridless`. Each edited group overrides the automatic labels at the next index pass. Public classifications use the reviewed edition only.
- **Map variations** appear together by default. Look for the stacked layers icon, **Variations** and a count. Open the post and select a thumbnail below the preview, or use the arrows beside the variation counter. **Download this map** saves the selected file. **Download all variations** saves the whole set, including variants outside your current search filter. Public ZIPs include credits. A publisher link always follows the selected file.
- Atlas infers groups from the creator, collection, filenames and archive folders. It prioritizes daytime and gridless images for the cover when available. A filter can select a different matching cover. Unusual names can lead to missed or incorrect matches. Choose **All files** to see the individual files. This leaves every original, link and favourite intact.
- **Map preview** opens a side panel on click and full screen on double-click. Use the explicit controls on touch devices. Left and right move through the current results. Zoom, drag, set grid columns and select two points to measure squares. Large images request original-resolution tiles on zoom. Copy link shares an item ID, never a credential.
- **PDFs** have page navigation, thumbnails, text, in-document search and a saved page. An empty text field can mean OCR is still pending. Adventure levels, duration, summary and licence are editable fields. Related maps are linked by collection. Scene JSON is displayed as inert data. Scripts and remote 3D dependencies are disabled. Browser media codecs, unsupported source formats, very large inputs and encrypted archives can limit previews.
- **Discover** contains creator offers, including 2-Minute Tabletop and Czepeku. A creator can have several listings. Filter by free or paid, platform, price, availability or metadata. Price caps use each listing's original currency without conversion. Cross-check prices and archive access before buying. A decision does not authorize checkout or claim a file exists. The download count is calculated from live linked files.
- **Decisions** are edited by the admin in Discover. To bring in prior Wayfinder browser choices, export a v1 backup from that browser, then use Manage Atlas → Exports and Wayfinder import. The preview counts conflicts before replacing matching entries. Older choices remain in the database journal. The original offline Wayfinder site and workbook are preserved.
- **Downloads** include originals, individual supported members, a page or collection ZIP. Temporary bundles are limited to 120 items and 1 GiB. Use original downloads for larger packs. Direct transfer tickets expire after 45 seconds and work once. The authenticated asset route accepts byte ranges.

## Add and organize material

Copy completed files into a content folder under Cove, or use the admin upload for a single file up to 1 GiB. The continuous scan runs about once per minute. Allow a few seconds after closing files for the stability check. Hidden paths, symlinks, project code, Wayfinder internals, reports, secrets, partials and unsupported extensions are excluded. ZIP, 7z and RAR members are indexed without unpacking the entire library. External changes are reconciled by path and digest. Scanner issues appear in Manage Atlas.

Use Edit item or Edit this page to correct categories, custom fields, tags and ratings. The category separator is /. Configure aliases as one group per line, for example castle = замок, fortress. Model suggestions stay separate from manual tags. Accept and reject store feedback for future similar images. Unverified pairs keep independent predictions. Visual variants and verified equivalent formats have separate grouping modes.

Moves and renames use Cove-relative paths and update file references. Editing a member's collection changes its virtual organization. Moving an archive moves all members. Trash is reversible until the owner types the complete path for permanent removal. The event log keeps historic paths. Current locations appear in Details, Downloads.csv and Offers.csv.

## Operations

Read [Operations and recovery](OPERATIONS.md) for service names, storage paths, backups and test results. See [the local model comparison](tests/RESULTS.md) for known limits of automated tagging.
