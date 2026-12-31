const facts = (v) =>
  "<dl>" +
  Object.entries(v)
    .filter(([k, v]) => v != null && v !== "")
    .map(
      ([k, v]) =>
        "<dt>" +
        E(k) +
        "</dt><dd>" +
        E(typeof v === "object" ? JSON.stringify(v) : v) +
        "</dd>",
    )
    .join("") +
  "</dl>";
const sourceLink = (o) =>
  /^https?:\/\//i.test(o.url)
    ? '<a rel="noreferrer" target="_blank" href="' +
      E(o.url) +
      '">' +
      E(o.creator + " ↗") +
      "</a>"
    : "";
function publisherDownload(o, item = null) {
  if (o.price !== 0) return "";
  let url;
  try {
    url = new URL(o.downloadUrl || o.url);
  } catch {
    return "";
  }
  if (url.protocol !== "https:" || url.username || url.password) return "";
  const itch = url.hostname.endsWith(".itch.io");
  const pdf = /\.pdf$/i.test(url.pathname);
  const direct = /\.(?:zip|png|jpg|jpeg|webp)$/i.test(url.pathname);
  const label =
    o.review?.badge === "Purchase required"
      ? "Check current price"
      : pdf
        ? "Download publisher PDF"
        : itch
          ? "Download from itch.io"
          : direct
            ? "Download from publisher"
            : "Publisher download page";
  const file = o.downloadName || item?.path?.split("/").pop();
  const hint =
    pdf || direct
      ? ""
      : [
          o.review?.badge ||
            (itch ? "Use the free download option on itch.io." : ""),
          file ? (item?.member >= 0 ? "Included in " : "Look for ") + file : "",
        ]
          .filter(Boolean)
          .join(" ");
  return (
    '<div class="publisher"><a class="publisher-download" href="' +
    E(url.href) +
    '" target="_blank" rel="noopener noreferrer">' +
    label +
    " ↗</a>" +
    (hint ? "<small>" + E(hint) + "</small>" : "") +
    "</div>"
  );
}
let clickTimer,
  serial = 0,
  cleanup = () => {};
function rights(a) {
  if (!a?.terms) return "";
  return (
    '<section class="grant"><div><a href="' +
    E(a.terms) +
    '" target="_blank" rel="noreferrer">' +
    E(a.licence || a.keep) +
    ' ↗</a> · <a target="_blank" rel="noreferrer" href="' +
    E(a.source || a.url) +
    '">Source ↗</a></div><small>' +
    (a.terms === "https://www.tomcartos.com/toms-open-map-license"
      ? 'Cartography by <a href="https://www.tomcartos.com/" target="_blank" rel="noreferrer">Tom Cartos ↗</a> · Keep the watermark visible. No edits, AI training or NFT use. See full terms before reuse.'
      : E(a.credit)) +
    "</small><small>Original unchanged · " +
    E((a.licence || a.keep).includes("NC") ? "Noncommercial use · " : "") +
    E((a.licence || a.keep).includes("ND") ? "No sharing adaptations · " : "") +
    E((a.licence || a.keep).includes("SA") ? "Share alike · " : "") +
    ((a.licence || a.keep) === "Public domain"
      ? "Publisher declares public domain"
      : (a.licence || a.keep).startsWith("CC0")
        ? "Public domain dedication"
        : "Credit required") +
    "</small>" +
    (a.notice
      ? "<details><summary>Attribution notice</summary>" +
        E(a.notice) +
        "</details>"
      : "") +
    "</section>"
  );
}
function metadata(i) {
  return (
    facts({
      Creator: i.who,
      Collection: i.pack,
      Category: i.kind,
      "Map filters": i.mapLabels
        ?.map(({ tag }) => ({ ...mapTypes, ...terrainNames, ...grids })[tag])
        .filter(Boolean)
        .join(" · "),
      Format: i.ext.toUpperCase(),
      Size: bytes(i.size),
      Cove: i.path,
      Member: i.member >= 0 ? i.name : "",
      ...i.edited,
    }) +
    '<div class="row">' +
    btn("related", "Same collection") +
    (i.kind === "Adventures" || i.kind === "Books"
      ? btn("packMaps", "Maps in collection")
      : "") +
    btn("packZip", "Collection ZIP") +
    btn("formats", "Other formats") +
    (token ? btn("nearest", "Similar images") : "") +
    (i.member >= 0 ? btn("contents", "Inside archive") : "") +
    "</div>" +
    (i.issue ? "<p>" + E(i.issue) + "</p>" : "") +
    i.offers
      .map(
        ({ info: o }) =>
          "<hr>" +
          sourceLink(o) +
          facts({
            Source: o.title,
            Licence: o.keep,
            Access: o.method,
            System: o.system,
            Language: o.language,
            Genre: o.genre,
          }),
      )
      .join("") +
    "<details><summary>Original SHA-256</summary>" +
    E(i.hash) +
    "</details>"
  );
}
const starLabel = (i) =>
  prefs.stars.includes(i.id) ? "★ Favourite" : "☆ Favourite";
function variationStrip(i) {
  if (!i.variations) return "";
  const pos = i.variations.findIndex((v) => v.id === i.id);
  return (
    '<section class="variation-panel" aria-label="Variations">' +
    '<div class="variation-head">' +
    setBadge(i.variations.length) +
    '<span aria-live="polite">' +
    E(i.variations[pos].label) +
    "</span>" +
    '<span class="position">' +
    (pos + 1) +
    " / " +
    i.variations.length +
    "</span>" +
    '<button aria-label="Previous variation" data-a="variationStep" data-v="-1">‹</button>' +
    '<button aria-label="Next variation" data-a="variationStep" data-v="1">›</button></div>' +
    '<div class="variation-strip" role="group" aria-label="Choose a variation">' +
    i.variations
      .map(
        (v) =>
          '<button class="rendition" data-a="variation" data-v="' +
          v.id +
          '" aria-pressed="' +
          (v.id === i.id) +
          '" title="' +
          E(v.title + " · " + v.ext.toUpperCase() + " · " + bytes(v.size)) +
          '" aria-label="' +
          E(v.label) +
          '">' +
          pic({ ...v, who: v.who || i.who }) +
          "<span>" +
          E(v.label) +
          "</span></button>",
      )
      .join("") +
    "</div></section>"
  );
}
function moveVariation(delta) {
  const set = active?.variations;
  if (!set) return;
  const index = set.findIndex((v) => v.id === active.id);
  return act.variation(
    set[(index + Number(delta) + set.length) % set.length].id,
  );
}
function actions(i) {
  return (
    '<div class="row">' +
    btn(
      "download",
      i.variations
        ? i.mapLabels
          ? "Download this map"
          : "Download this file"
        : "Download from Atlas",
      i.id,
      "gold",
    ) +
    (i.variations
      ? btn(
          "allVariations",
          "Download all variations (" + i.variations.length + ")",
          i.id,
          "set-download",
        ) + '</div><div class="row">'
      : "") +
    [...new Set(i.offers.map(({ info }) => publisherDownload(info, i)))].join(
      "",
    ) +
    '</div><div class="row">' +
    btn("star", starLabel(i), i.id) +
    btn("copy", "Copy link", i.id) +
    (i.kind === "Packs" ? btn("contents", "Browse contents") : "") +
    (admin
      ? btn("editVariations", "Manage variations", i.id) +
        btn("manage", "Edit item")
      : "") +
    "</div>"
  );
}
let detailItem;
async function details(id) {
  const i = await read("item", { id });
  if (!i) throw Error("Item unavailable");
  detailItem = active = i;
  return (
    heading(i.post || i.title, btn("back", "‹ Back")) +
    '<div class="columns"><section>' +
    (i.variations
      ? '<button class="post-preview' +
        (lightPreview(i) ? " light-preview" : "") +
        '" data-a="expand" data-v="' +
        i.id +
        '" aria-label="Open full screen"><span>' +
        E(i.title) +
        '</span><img hidden data-src="asset/preview/' +
        i.id +
        '" alt="' +
        E(i.title) +
        '"></button>'
      : tile(i)) +
    variationStrip(i) +
    btn("expand", "Open full screen", id) +
    "</section><section>" +
    rights(i.attr) +
    actions(i) +
    metadata(i) +
    "</section></div>"
  );
}
async function openItem(id, full = false, switching = false) {
  const strip = $(".variation-strip", pop);
  const scroll = switching && strip ? strip.scrollLeft : 0;
  const t = ++serial;
  const i = await read("item", { id });
  if (t !== serial) return;
  if (!i) throw Error("This item is no longer in the library");
  cleanup();
  cleanup = () => {};
  pop.classList.toggle("full", full);
  replace(
    pop,
    '<div class="row tools">' +
      btn("close", "Close") +
      btn("step", "←", "-1") +
      btn("step", "→", "1") +
      btn("expand", full ? "Side panel" : "Full screen", id) +
      btn("detail", "View details", id) +
      "</div><div id=body>Loading…</div>",
  );
  if (!pop.open) pop.showModal();
  if (!switching) pop.scrollTop = 0;
  pop.classList.toggle("has-variations", !!i.variations);
  active = i;
  prefs.recent = [i.id, ...prefs.recent.filter((x) => x !== i.id)].slice(
    0,
    100,
  );
  save();
  replace(
    $("#body"),
    "<h2>" +
      E(i.post || i.title) +
      '</h2><div id="stage"><span class="preview-wait">Preparing preview…</span></div>' +
      variationStrip(i) +
      (i.variations
        ? actions(i) + rights(i.attr)
        : rights(i.attr) + actions(i)) +
      "<footer>" +
      metadata(i) +
      "</footer>",
  );
  const selected = $('.rendition[aria-pressed="true"]', pop);
  if (selected) {
    const rail = selected.parentElement;
    rail.scrollLeft = scroll;
    const left = selected.offsetLeft - rail.scrollLeft;
    if (left < 0 || left + selected.offsetWidth > rail.clientWidth)
      rail.scrollLeft =
        selected.offsetLeft - (rail.clientWidth - selected.offsetWidth) / 2;
    if (switching) selected.focus({ preventScroll: true });
  }
  const area = $("#stage");
  try {
    await preview(i, area, t);
  } catch (e) {
    if (t === serial)
      area.innerHTML =
        '<p class="note">Preview unavailable for this ' +
        E(i.ext.toUpperCase()) +
        " file. You can still download the original.</p>";
  }
}
pop.onclose = () => {
  if (state.page === "Details" && Number(state.id) === detailItem?.id)
    active = detailItem;
  serial++;
  cleanup();
  clear(pop);
  pop.replaceChildren();
};
function leave(n) {
  if (pop.open) pop.close();
  dialog.close();
  go(n);
}
let offerId;
Object.assign(act, {
  item: (id, el, e) => {
    clearTimeout(clickTimer);
    if (!e.detail || e.detail > 1) return openItem(id, e.detail > 1);
    clickTimer = setTimeout(() => openItem(id).catch(fail), 230);
  },
  copy: async (id) => {
    let url = "https://37.27.250.150:1337/#item/" + id;
    try {
      await navigator.clipboard.writeText(url);
      modal(
        "Link copied",
        "<p>Anyone with the viewer password can open this item.</p>",
      );
    } catch {
      prompt("Copy the private link", url);
    }
  },
  variation: (id) => {
    if (Number(id) === active?.id) return;
    if (pop.open) return openItem(id, pop.classList.contains("full"), true);
    return go({ page: "Details", id }, false);
  },
  variationStep: moveVariation,
  close: () => pop.close(),
  expand: (id) => openItem(id, !pop.open || !pop.classList.contains("full")),
  detail: (id) => leave({ page: "Details", id }),
  step: (n) => {
    let j = rows.findIndex((i) => i.id === active?.id);
    if (j < 0 && active?.variations)
      j = rows.findIndex((i) => active.variations.some((v) => v.id === i.id));
    if (j >= 0 && rows.length > 1)
      openItem(
        rows[(j + Number(n) + rows.length) % rows.length].id,
        pop.classList.contains("full"),
      );
  },
  star: (id, el) => {
    toggle(prefs.stars, +id);
    el.textContent = starLabel({ id: +id });
    save();
  },
  contents: () =>
    leave({ page: "Library", fid: active.fid, label: active.pack }),
  packMaps: () =>
    leave({
      page: "Maps",
      pack: active.pack,
      creator: active.who,
      label: active.pack + " · Maps",
    }),
  related: () =>
    leave({
      page: "Library",
      pack: active.pack,
      creator: active.who,
      label: active.pack,
    }),
  variants: () =>
    leave({
      page: "Library",
      variant: active.variant,
      label: "Variants of " + active.title,
    }),
  formats: () =>
    leave({
      page: "Library",
      group: active.grp,
      label: "Formats of " + active.title,
    }),
  owned: (id) =>
    leave({
      page: "Library",
      offer: id,
      originals: 1,
      label: offers.get(id).info.title,
    }),
  offer: async (id) => {
    offerId = id;
    const { info: o, saved } = offers.get(id);
    modal(
      o.title,
      '<div class="row">' +
        (publisherDownload(o) || sourceLink(o)) +
        (saved
          ? btn("owned", saved + " downloaded", id, "gold")
          : "<small>Not in Atlas</small>") +
        "</div>" +
        rights(o) +
        facts({
          Creator: o.creator,
          Platform: o.channel,
          Price:
            o.price == null
              ? "Unverified"
              : o.price === 0
                ? o.review?.badge || "Free"
                : o.currency + " " + o.price + " / " + o.period,
          ...(o.review
            ? {
                "Download check": o.review.link + " · " + o.review.checked,
                "Public originals": String(o.review.public),
                "Rights review": o.review.rights,
                Scope: o.review.scope,
              }
            : {}),
          Includes: o.info,
          Retention: o.keep,
          Method: o.method,
          Category: o.category,
          System: o.system,
          Language: o.language,
          Genre: o.genre,
          Version: o.version,
        }) +
        (admin ? await decisionEditor(o) : ""),
    );
  },
});
async function ranked(payload) {
  modal("Image index", "<p>Searching the local index…</p>");
  const r = await req("semantic", payload);
  leave({
    page: "Library",
    ids: r.ids.join(","),
    label: payload.text || "Similar images",
  });
}
Object.assign(act, {
  nearest: () => ranked({ id: active.id }),
  semantic: () =>
    modal(
      "Semantic search",
      '<p>Search indexed images in English or Ukrainian. Results grow as the NAS processes your library.</p><input class=wide id=phrase placeholder="A ruined castle or старий замок" value="' +
        E(q.value) +
        '">' +
        btn("phrase", "Search images"),
    ),
  phrase: () => ranked({ text: $("#phrase").value }),
  similar: () =>
    modal(
      "Image search",
      '<p>Choose a reference image up to 2.8 MB. Atlas processes it in memory on the NAS.</p><input id=ref type=file accept="image/png,image/jpeg,image/webp">' +
        btn("reference", "Find similar"),
    ),
  reference: () => {
    const file = $("#ref").files[0];
    if (!file || file.size > 2850000)
      throw Error("Select an image up to 2.8 MB");
    let r = new FileReader();
    r.onload = () => ranked({ image: String(r.result).split(",")[1] });
    r.readAsDataURL(file);
  },
});
