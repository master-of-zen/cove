const $ = (s: string, el = document) => el.querySelector(s) as any,
  $$ = (s: string, el = document) =>
    Array.from(el.querySelectorAll(s)) as any[];
const E = (v: any) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
const fmt = (v: number) => Number(v).toLocaleString("en-US");
const bytes = (v: number) =>
  v < 1024
    ? v + " B"
    : v < 1048576
      ? (v / 1024).toFixed(1) + " KB"
      : v < 1073741824
        ? (v / 1048576).toFixed(1) + " MB"
        : (v / 1073741824).toFixed(2) + " GB";
const btn = (a, label, val = "", css = "link") =>
  '<button class="' +
  css +
  '" data-a="' +
  a +
  '" data-v="' +
  E(val) +
  '">' +
  E(label) +
  "</button>";
const heading = (s, rest = "", h = 1) =>
  '<div class="title"><h' + h + ">" + E(s) + "</h" + h + ">" + rest + "</div>";
const select = (k, values, chosen = "") =>
  '<select aria-label="' +
  E(k) +
  '" data-filter="' +
  E(k) +
  '">' +
  Object.entries(values)
    .map(
      ([v, n]) =>
        '<option value="' +
        E(v) +
        '" ' +
        (v == chosen ? "selected" : "") +
        ">" +
        E(n) +
        "</option>",
    )
    .join("") +
  "</select>";
const main = $("main"),
  nav = $("nav"),
  pop = $("#pop"),
  dialog = $("#settings"),
  q = $("#q");
let token = sessionStorage.getItem("cove") || "",
  admin = false,
  meta: any = {},
  prefs: any = {},
  generation = 0,
  rows = [],
  state: any = { page: "Home" },
  back = [],
  timer,
  toastTimer,
  active,
  scopeOpen = false;
const defaults = {
  stars: [],
  recent: [],
  hide: [],
  pins: [],
  order: [],
  saved: [],
  bookmarks: {},
  fold: [],
};
function toast(s) {
  const t = $("#toast");
  t.textContent = s;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 4400);
}
function fail(e) {
  const d = dialog.open ? dialog : pop.open ? pop : null;
  if (!d) return toast(e.message || String(e));
  let o = $("output", d) || d.appendChild(document.createElement("output"));
  o.textContent = e.message || String(e);
}
window.addEventListener("unhandledrejection", (e) => fail(e.reason));
function exit() {
  sessionStorage.removeItem("cove");
  location.reload();
}
async function req(path: string, data?: any, raw = false) {
  const headers: any = token ? { Authorization: "Bearer " + token } : {};
  let body = data;
  if (
    data !== undefined &&
    !(data instanceof Blob) &&
    !(data instanceof FormData)
  ) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  const r = await fetch(
    (token || path === "login" ? "/api/" : "/open/") + path,
    {
      headers,
      method: data === undefined ? "GET" : "POST",
      body,
      cache: "no-store",
    },
  );
  if (r.status === 401 && token && path !== "login") {
    exit();
    throw Error("Sign in again");
  }
  if (!token && path.startsWith("read/item") && r.status === 404)
    throw Error(
      "This item is unavailable in the public library. Sign in for the full library.",
    );
  if (!r.ok) throw Error((await r.text()).slice(0, 150) || "Not available");
  return raw ? r : r.json();
}
const read = (name, params = {}) =>
  req(
    "read/" +
      name +
      "?" +
      new URLSearchParams(
        Object.entries(params).filter(([k, v]) => v != null) as any,
      ),
  );
const save = () =>
  admin
    ? req("admin/save", { key: "preferences", value: prefs })
    : localStorage.setItem(
        token ? "atlas-viewer" : "atlas-public",
        JSON.stringify(prefs),
      );
const blob = async (path) =>
  URL.createObjectURL(await (await req(path, undefined, true)).blob());
const lazy = new IntersectionObserver(
  (entries) => {
    for (let e of entries)
      if (e.isIntersecting) {
        let im = e.target as HTMLImageElement;
        lazy.unobserve(im);
        queue.push(im);
      }
    pump();
  },
  { rootMargin: "100px" },
);
let queue: HTMLImageElement[] = [],
  loading = 0;
function pump() {
  while (loading < 4 && queue.length) {
    let im = queue.shift()!;
    if (!im.isConnected) continue;
    loading++;
    blob(im.dataset.src)
      .then((u) => {
        if (im.isConnected) {
          im.src = u;
          im.hidden = false;
        } else URL.revokeObjectURL(u);
      })
      .catch(() => im.remove())
      .finally(() => {
        loading--;
        pump();
      });
  }
}
function clear(el) {
  for (const i of $$('[src^="blob:"]', el)) URL.revokeObjectURL(i.src);
  for (const i of $$("img[data-src]", el)) lazy.unobserve(i);
}
function replace(el, s) {
  clear(el);
  el.innerHTML = s;
  for (const im of $$("img[data-src]", el)) lazy.observe(im);
}
function setBadge(count) {
  if (!count || count < 2) return "";
  return (
    '<span class="set-badge"><svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5"/></svg>Variations <b>' +
    fmt(count) +
    "</b></span>"
  );
}
// Black line art needs a light surface in all four views, including the strip.
const lightPreview = (i) =>
  i.who === "Game-icons.net" &&
  (i.label === "Black on Transparent" ||
    i.name?.startsWith("icons/000000/transparent/"));
function pic(i) {
  const src = i.info
    ? i.info.cover
      ? "asset/thumb/" + i.info.cover
      : i.info.picture?.replace("previews/", "picture/")
    : "asset/thumb/" + i.id;
  return (
    '<span class="pic' +
    (lightPreview(i) ? " light-preview" : "") +
    ((i.info?.creator || i.who) === "Tom Cartos" ? " whole-map" : "") +
    '"><b>' +
    E(i.ext?.toUpperCase() || i.info?.channel) +
    "</b>" +
    (src ? '<img alt="" hidden data-src="' + E(src) + '">' : "") +
    "</span>"
  );
}
// Public references only. Never include attachment links or private file metadata.
const czepekuSources = [
  [
    "Welcome pack",
    "Email signup",
    "https://www.czepeku.com/",
    "Morgue · Academy Monorail · Abyssal (Ship) · Crystal Mire Research Station · Cyberpunk Streets · Starship Graveyard · Magical Tannery · Frozen Tombs · Cathedral of the Eight Interior · Tomb of Sand · Swamp Graveyard · Coral Throne",
  ],
  [
    "Free RPG Day 2026",
    "Email signup",
    "https://discover.czepeku.com/free-rpg-day-2026/",
    "The Battlehammer (Ship) · Cyberpunk Electronics Shop · Junker Port · Academy Plaza · Marble Quarry · Viking Longhouse · Jungle Treasure Trove · Execution Square · Dragonlands Fort · Bismuth Labyrinth",
  ],
  [
    "Holiday Crawl 2026",
    "Play to unlock",
    "https://www.czepeku.com/holiday-crawl-2026",
    "Shimmering Port · Apocalyptic Fuel Station · Haunted Hollow · Crystal Mire Research Station · Ancient City · Hyperdrive Fleet · Drow Manor · Fighter Bay · Sacred Ballcourt · The Battlehammer · Mellow Marshland Mill · Candy Castle & Academy",
  ],
  [
    "Free map pack",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/free-taster-58691012",
    "Abandoned Mine Entrance · Blue Dragon Lair · City Rooftop Chase · Colossus Port · Crossroads · Deep Sea Organ · Harpy Cove · Magic Forest · Ogre Queen Feast · Winter Fortress",
  ],
  [
    "Remains of Advanced Society",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/free-sci-fi-maps-133098357",
    "Gridded sci-fi battlemaps",
  ],
  [
    "Zahuatil Ruins",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/jungle-temple-78756630",
    "Ruins 01 and 04 with Borough Bound",
  ],
  [
    "Antlion Canyon",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/antlion-canyon-28484291",
    "Desert canyon by day and night",
  ],
  [
    "Behold the Tarrasque",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/behold-tarrasque-32598921",
    "Full organ map and individual rooms",
  ],
  [
    "Cavern of the Venom Queen",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/cavern-of-venom-29457617",
    "Spider Dungeon in digital and print sizes",
  ],
  [
    "Burrow of the Albino Werecrocodiles",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/tsh-adventure-of-37295575",
    "Spider Dungeon • Bloody Cave",
  ],
  [
    "Drakescale Peak",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/drakescale-peak-30357365",
    "Red Claw Brewery",
  ],
  [
    "Griffon Nest",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/team-superhydra-55572725",
    "Cliff Village",
  ],
  [
    "Lost City of Hearth",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/discover-and-of-31868622",
    "Couatl Temple · The Venerable Swordsman",
  ],
  [
    "Rise of the Factions",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/rise-of-factions-57651002",
    "Clockwork Dragon Lair",
  ],
  [
    "Shards of the Storm",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/shards-of-storm-41668533",
    "Dragon Battle",
  ],
  [
    "The Skeleton Key",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/team-superhydra-34163330",
    "Forest · Islands · Mine · Monastery",
  ],
  [
    "Tether",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/tether-mystery-31007867",
    "Skirvin Manor",
  ],
  [
    "Titan’s Heir",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/team-superhydra-36496947",
    "Temple of Grihoo",
  ],
  [
    "Secret Sailor Lair",
    "Patreon",
    "https://www.patreon.com/czepeku/posts/secret-sailor-83843357",
    "Empty Sky • Day and night",
  ],
];
function publisherGuide(term = "") {
  const query = term.trim().toLowerCase().replace(/\bczepeku\b/g, "").trim();
  const entries = czepekuSources.filter(([name, , , maps]) =>
    (name + " " + maps).toLowerCase().includes(query),
  );
  if (!entries.length) return "";
  return (
    '<section class="source-guide" aria-label="Czepeku publisher links">' +
    heading("Free maps from Czepeku", "", 2) +
    '<p>Open the creator’s page to get the files. Some packs require an email signup or Patreon access. ' +
    '<a href="https://www.czepeku.com/blog/commercial-use-licence" target="_blank" rel="noopener noreferrer">Czepeku’s licence</a> does not grant Atlas permission to host standalone copies.</p>' +
    '<div class="source-links">' +
    entries.map(([name, access, href, maps]) =>
      '<a target="_blank" rel="noopener noreferrer" href="' + E(href) +
      '"><small>' + E(access) + ' ↗</small><strong>' + E(name) +
      '</strong><span>' + E(maps) + '</span></a>',
    ).join("") + "</div></section>"
  );
}

function route() {
  if (location.hash === "#tomcartos")
    return { page: "Maps", creator: "Tom Cartos" };
  if (location.hash === "#czepeku")
    return { page: "Maps", q: "Czepeku" };
  if (/^#item\/\d+$/.test(location.hash))
    return { page: "Details", id: location.hash.slice(6) };
  if (/^#collection\/\d+$/.test(location.hash))
    return { page: "Library", collectionId: location.hash.slice(12) };
  const link = /^#(maps|discover-maps)(?:\/([a-z]+))?$/.exec(location.hash);
  if (link && (!link[2] || Object.hasOwn(mapTypes, link[2])))
    return {
      page: link[1] === "maps" ? "Maps" : "Discover",
      maps: 1,
      maptype: link[2] || "",
    };
}
window.onhashchange = () => {
  const next = route();
  if (next) go(next);
};
let offers = new Map();
function tile(i, line = false) {
  const o = i.info;
  if (o) offers.set(o.id, i);
  return (
    '<button class="' +
    (line ? "line" : "tile") +
    '" data-a="' +
    (o && !i.mapId ? "offer" : "item") +
    '" data-v="' +
    E(i.mapId || o?.id || i.id) +
    '">' +
    '<span class="tile-image">' +
    pic(i) +
    setBadge(i.variationCount) +
    "</span>" +
    "<span><strong>" +
    E(i.post || o?.title || i.title) +
    "</strong><small>" +
    E(
      o
        ? o.creator +
            " · " +
            (o.price === 0
              ? o.review?.badge || "Free"
              : o.price == null
                ? "Price unknown"
                : o.currency + " " + o.price) +
            (i.saved ? " · " + i.saved + " saved" : "")
        : i.who +
            " · " +
            i.ext.toUpperCase() +
            (!token ? " · " + i.attr.licence : "") +
            (i.copies > 1 ? " · " + i.copies + " variants" : ""),
    ) +
    "</small></span></button>"
  );
}
const grid = (arr, cl = "") =>
  '<div class="grid ' + cl + '">' + arr.map((v) => tile(v)).join("") + "</div>";
const kindNames = [
  "Maps",
  "Adventures",
  "Books",
  "Tokens",
  "Assets",
  "Audio",
  "3D models",
  "Foundry",
  "Packs",
];
const sections = [
  "Home",
  "Library",
  "Discover",
  "Categories",
  "Favourites",
  "Recent",
  "Folders",
  "Collections",
];
function names() {
  return [
    ...new Set([
      ...prefs.order,
      ...sections,
      ...(token ? kindNames : []),
      ...meta.kinds.map((k) => k.kind),
      ...(meta.taxonomy?.types || []),
    ]),
  ];
}
function renderNav() {
  const links = (label, key, count = "") =>
    '<button data-a="go" data-v="' +
    E(key) +
    '" ' +
    (state.page === key ? 'aria-current="page" class="active"' : "") +
    ">" +
    icon(key) +
    "<span>" +
    E(label) +
    "</span><small>" +
    count +
    "</small></button>";
  const group = (s, html) =>
    '<h3><button data-a="fold" data-v="' +
    s +
    '">' +
    (prefs.fold.includes(s) ? "▸ " : "▾ ") +
    s +
    "</button></h3>" +
    (prefs.fold.includes(s) ? "" : html);
  let ordered = names().filter((k) => !prefs.hide.includes(k));
  const shortcuts = (a, k) => a.map((v, j) => btn(k, v.label, j, "")).join("");
  nav.innerHTML =
    ordered
      .filter((x) => sections.includes(x))
      .map((k) => links(k, k))
      .join("") +
    (prefs.pins.length
      ? group("Pinned", shortcuts(prefs.pins, "pinned"))
      : "") +
    group(
      "Categories",
      ordered
        .filter((k) => !sections.includes(k))
        .map((k) =>
          links(k, k, fmt(meta.kinds.find((m) => m.kind === k)?.n || 0)),
        )
        .join(""),
    ) +
    (prefs.saved.length
      ? group("Saved searches", shortcuts(prefs.saved, "saved"))
      : "") +
    (admin ? group("Administration", links("Manage Atlas", "Admin")) : "") +
    btn("custom", "Customize sidebar", "", "edit");
}
function go(next, remember = true) {
  if (remember) {
    back.push({ state, y: scrollY });
    if (back.length > 40) back.shift();
  }
  state = typeof next === "string" ? { page: next } : next;
  if (innerWidth <= 780) document.body.classList.remove("fold");
  q.value = state.q || "";
  window.scrollTo(0, 0);
  render();
}
async function previous() {
  let last = back.pop();
  state = last?.state || { page: "Home" };
  q.value = state.q || "";
  await render();
  scrollTo(0, last?.y || 0);
}
const filters = () =>
  '<div class="fields">' +
  [
    "any",
    "exclude",
    "creator",
    "ext",
    "pack",
    "system",
    "language",
    "genre",
    ...(token ? ["tags"] : []),
    "minMB",
    "maxMB",
    ...(meta.taxonomy?.fields || []),
  ]
    .map(
      (k) =>
        "<label>" +
        E(
          {
            any: "Any words",
            exclude: "Exclude",
            ext: "File format",
            tags: "Required tags",
            minMB: "Min. MB",
            maxMB: "Max. MB",
          }[k] || k,
        ) +
        '<input data-param="' +
        E(k) +
        '" value="' +
        E(state[k]) +
        '"></label>',
    )
    .join("") +
  '</div><div class="row">' +
  btn("apply", "Apply filters", "", "gold") +
  btn("clear", "Reset") +
  btn("save", "Save search") +
  "</div>";
const mapTypes = {
  battle: "Battle maps",
  city: "Cities & towns",
  region: "World & region",
  dungeon: "Dungeons",
  building: "Buildings",
  tiles: "Tiles & props",
  scenery: "Backdrops",
  other: "Other maps",
};
const terrainNames = {
  forest: "Forest & jungle",
  wild: "Open wilderness",
  water: "Water & ships",
  cave: "Caves",
  ice: "Snow & ice",
  sand: "Desert",
  ruins: "Ruins",
  space: "Sci-fi & space",
};
const grids = { grid: "Gridded", gridless: "Gridless", hex: "Hex grid" };
function mapBar(facets) {
  const disc = state.page === "Discover";
  if (!facets)
    return disc || state.page === "Library"
      ? btn(
          "mapScope",
          disc ? "Discover maps" : "Browse maps",
          disc ? "Discover" : "Maps",
          "map-start",
        )
      : "";
  const count = Object.fromEntries(facets.map((x) => [x.tag, x.n]));
  const pill = (key, label) =>
    '<button data-a="mapType" data-v="' +
    E(key) +
    '" aria-pressed="' +
    ((state.maptype || "") === key) +
    '">' +
    E(label) +
    (key ? " <span>" + fmt(count[key] || 0) + "</span>" : "") +
    "</button>";
  const options = (names, field, label) =>
    select(
      field,
      {
        "": label,
        ...Object.fromEntries(
          Object.entries(names).filter(
            ([k]) => count[k] || state[field] === k || state[field],
          ),
        ),
      },
      state[field],
    );
  return (
    '<section class="map-bar" aria-label="Map filters">' +
    '<div class="map-kinds" role="group" aria-label="Map type">' +
    pill("", "All maps") +
    Object.entries(mapTypes)
      .filter(([k]) => count[k] || state.maptype === k)
      .map(([k, v]) => pill(k, v))
      .join("") +
    '</div><div class="map-options">' +
    options(terrainNames, "terrain", "All environments") +
    options(grids, "grid", "Any grid") +
    (state.maptype || state.terrain || state.grid
      ? btn("mapReset", "Reset map filters")
      : "") +
    btn(
      "mapScope",
      disc ? "Library maps" : "Discover maps",
      disc ? "Maps" : "Discover",
    ) +
    (disc ? btn("allOffers", "All listings") : "") +
    "</div></section>"
  );
}
function browseBar(mapMode = false) {
  const disc = state.page === "Discover";
  return (
    (mapMode
      ? '<div class="row map-tools"><button class="map-more" aria-expanded="false" data-a="mapMore">More options</button>'
      : '<div class="row">') +
    (!token
      ? select(
          "licence",
          {
            "": "All licences",
            "Tom’s Open Map License": "Tom’s Open Map License",
            "Public domain": "Public domain",
            "CC0 1.0": "CC0 1.0",
            "CC BY 3.0": "CC BY 3.0",
            "CC BY 4.0": "CC BY 4.0",
            "CC BY-ND 4.0": "CC BY-ND 4.0",
            "CC BY-SA 4.0": "CC BY-SA 4.0",
            "CC BY-NC-SA 4.0": "CC BY-NC-SA 4.0",
            "CC BY-NC 4.0": "CC BY-NC 4.0",
            "CC BY-NC-ND 4.0": "CC BY-NC-ND 4.0",
            "CC BY-NC 3.0": "CC BY-NC 3.0",
            "CC BY-SA 3.0": "CC BY-SA 3.0",
          },
          state.licence,
        )
      : "") +
    (disc
      ? !token
        ? btn("filter", "Filters")
        : select(
            "cost",
            {
              "": "Any price",
              free: "Free",
              paid: "Paid",
              unknown: "Unverified",
            },
            state.cost,
          ) +
          select(
            "owned",
            {
              "": "Any availability",
              saved: "Saved files",
              missing: "Missing",
            },
            state.owned,
          ) +
          btn("filter", "Filters")
      : select(
          "view",
          {
            "": "Automatic",
            grid: "Gallery",
            books: "Bookshelf",
            table: "Table",
            maps: "Map viewer",
            folders: "Folders",
            collections: "Collections",
          },
          state.view,
        ) +
        select(
          "originals",
          { "": "All entries", 1: "Originals only" },
          state.originals,
        ) +
        select(
          "mode",
          {
            mapsets: "Group variations",
            files: "All files",
            equivalent: "Formats together",
          },
          state.mode || "mapsets",
        ) +
        select(
          "sort",
          { "": "Newest", name: "Name", size: "Largest" },
          state.sort,
        ) +
        btn("filter", "Filters")) +
    btn("pin", "Pin") +
    btn("save", "Save search") +
    (token
      ? btn("similar", "Image search") + btn("semantic", "Semantic search")
      : btn("rights", "Licence guide")) +
    "</div>" +
    (scopeOpen
      ? '<div class="panel">' +
        (disc
          ? '<div class="fields">' +
            [
              "creator",
              "category",
              "system",
              "language",
              "genre",
              ...(token ? ["channel", "maxPrice"] : []),
            ]
              .map(
                (k) =>
                  "<label>" +
                  E(k === "maxPrice" ? "Maximum listed price" : k) +
                  '<input data-param="' +
                  k +
                  '" value="' +
                  E(state[k]) +
                  '"></label>',
              )
              .join("") +
            '</div><div class="row">' +
            btn("apply", "Apply filters") +
            btn("clear", "Reset") +
            "</div>"
          : filters()) +
        "</div>"
      : "")
  );
}
const to = (name, text = name) => btn("go", text, name);
async function home() {
  const [newest, suggest, opened] = await Promise.all([
    read(
      "find",
      token
        ? { originals: 1, mode: "mapsets", limit: 3 }
        : { kind: "Adventures", mode: "mapsets", limit: 3 },
    ),
    read("find", {
      scope: "discover",
      owned: token ? "missing" : "saved",
      cost: "free",
      q: prefs.interest || (token ? "fantasy" : "D&D"),
      limit: 3,
    }),
    read("find", {
      mode: "mapsets",
      ...(prefs.recent.length
        ? { ids: prefs.recent.slice(0, 3).join(",") }
        : token
          ? { kind: "Maps", originals: 1, limit: 3, sort: "name" }
          : { kind: "Maps", limit: 3, ids: "301487,301098,301495" }),
    }),
  ]);
  const col = (name, list, page) =>
    "<section>" +
    heading(name, to(page, "See all ›"), 2) +
    list.map((i) => tile(i, true)).join("") +
    "</section>";
  return (
    (!token
      ? '<div class="welcome"><span>Free downloads for private games</span><small>Each file has a sharing licence. Keep the credits and check the terms before sharing.</small>' +
        btn("rights", "Licence guide") +
        "</div>"
      : "") +
    heading(
      prefs.recent.length ? "Recently opened" : "Explore maps",
      to("Library", "All library items ›"),
    ) +
    grid(opened.items, "recent") +
    '<div class="columns">' +
    col(
      token ? "New in the library" : "Adventures",
      newest.items,
      token ? "Library" : "Adventures",
    ) +
    col("From Discover", suggest.items, "Discover") +
    "</div>" +
    (prefs.stars.length
      ? "<br>" +
        heading("Favourites", to("Favourites", "See all ›"), 2) +
        grid(
          (
            await read("find", {
              mode: "mapsets",
              ids: prefs.stars.slice(0, 3).join(","),
            })
          ).items,
          "recent",
        )
      : "")
  );
}
function table(arr) {
  return (
    '<div class="table"><table><tr><th>Title</th><th>Creator</th><th>Type</th><th>Size</th><th>Location</th></tr>' +
    arr
      .map(
        (i) =>
          "<tr><td>" +
          setBadge(i.variationCount) +
          btn("item", i.post || i.title, i.id) +
          "</td><td>" +
          E(i.who) +
          "</td><td>" +
          E(i.ext) +
          "</td><td>" +
          bytes(i.size) +
          "</td><td>" +
          E(i.path) +
          "</td></tr>",
      )
      .join("") +
    "</table></div>"
  );
}
let folderPaths = [],
  packs = [];
const pageSizes = [20, 50, 100, 200];
function pagination(count, offset, size, location) {
  const edge = (label, target, disabled) =>
    '<button class="link" data-a="offset" data-v="' +
    target +
    '" ' +
    (disabled ? "disabled" : "") +
    ">" +
    label +
    "</button>";
  return (
    '<div role="group" aria-label="' +
    location +
    ' pagination" class="page-nav">' +
    edge("‹ Previous", Math.max(0, offset - size), offset === 0) +
    "<small>" +
    fmt(count ? offset + 1 : 0) +
    "–" +
    fmt(Math.min(count, offset + size)) +
    " of " +
    fmt(count) +
    "</small>" +
    edge("Next ›", offset + size, offset + size >= count) +
    '<label>Per page <select data-page-size aria-label="Items per page">' +
    pageSizes
      .map(
        (n) =>
          "<option " + (size === n ? "selected" : "") + ">" + n + "</option>",
      )
      .join("") +
    "</select></label></div>"
  );
}
async function render() {
  const tick = ++generation,
    s = state,
    page = s.page,
    term = s.q || "";
  renderNav();
  const paint = (html) => {
    if (tick === generation) replace(main, html);
  };
  paint('<p class="note" role="status">Loading…</p>');
  try {
    if (s.collectionId) {
      const anchor = await read("item", { id: s.collectionId });
      if (tick !== generation) return;
      if (!anchor?.pack) throw Error("Collection unavailable");
      return go(
        {
          page: "Library",
          creator: anchor.who,
          pack: anchor.pack,
          label: anchor.pack + " · " + anchor.who,
          maps: anchor.mapLabels ? 1 : undefined,
        },
        false,
      );
    }
    if (page === "Admin" && admin && !term) return paint(await dashboard());
    if (page === "Home" && !term) return paint(await home());
    if (page === "Details" && !term) {
      const content = await details(s.id);
      if (tick !== generation) return;
      paint(content);
      const selected = $('.rendition[aria-pressed="true"]', main);
      if (selected)
        selected.parentElement.scrollLeft =
          selected.offsetLeft -
          selected.parentElement.clientWidth / 2 +
          selected.offsetWidth / 2;
      return;
    }
    if (page === "Categories" && !term)
      return paint(
        heading("Categories") +
          meta.kinds
            .map(
              (k) =>
                '<div class="line">' +
                to(k.kind) +
                "<small>" +
                fmt(k.n) +
                "</small></div>",
            )
            .join(""),
      );
    if ((page === "Folders" || s.view === "folders") && !term && !s.folder) {
      const files = await read("folders");
      folderPaths = [
        ...new Set(
          files.map((f) => f.path.slice(0, f.path.lastIndexOf("/") + 1)),
        ),
      ];
      return paint(
        heading("Folders") +
          folderPaths
            .map((f, j) => "<div>" + btn("folder", f || "Cove", j) + "</div>")
            .join(""),
      );
    }
    if (
      (page === "Collections" || s.view === "collections") &&
      !term &&
      !s.pack
    ) {
      packs = await read("collections");
      return paint(
        heading("Collections") +
          packs
            .map(
              (p, j) =>
                '<div class="line">' +
                btn("pack", p.pack, j) +
                "<small>" +
                E(p.who) +
                " · " +
                fmt(p.n) +
                "</small></div>",
            )
            .join(""),
      );
    }
    const disc = page === "Discover",
      kind = names().includes(page) && !sections.includes(page) ? page : "";
    if (
      !disc &&
      s.mode === undefined &&
      !s.group &&
      !s.variant &&
      !s.ids &&
      page !== "Favourites" &&
      page !== "Recent"
    )
      s.mode = prefs.mode || "mapsets";
    if (s.mode === "variants") s.mode = "mapsets";
    const size = pageSizes.includes(prefs.pageSize) ? prefs.pageSize : 50;
    const params: any = {
      ...s,
      scope: disc ? "discover" : "local",
      maps: page === "Maps" || s.maps || s.view === "maps" ? 1 : undefined,
      kind,
      limit: size,
    };
    if (page === "Recent" || page === "Favourites")
      params.ids = (page === "Recent" ? prefs.recent : prefs.stars).join(",");
    if (s.ids) params.ids = s.ids;
    if (s.originals) params.originals = 1;
    if (s.group || s.variant) params.mode = "files";
    else if (!disc && !params.mode) params.mode = "mapsets";
    if (
      (disc || page === "Library" || page === "Maps") &&
      /^(?:maps?|мапи|карти)$/i.test(term.trim())
    ) {
      params.maps = 1;
      params.q = "";
    }
    if (disc) params.mode = token ? "files" : "mapsets";
    const title = s.label || (disc && params.maps ? "Discover maps" : page);
    const alt = disc ? "Library" : "Discover";
    const other = term
      ? read("find", {
          q: term,
          scope: disc ? "local" : "discover",
          maps: params.maps,
          mode: !disc && token ? "files" : "mapsets",
          limit: 3,
        })
      : null;
    const global =
      term && (kind || s.folder || s.pack || s.fid)
        ? read("find", { q: term, mode: params.mode, limit: 1 })
        : null;
    let result = await read("find", params);
    if (tick !== generation) return;
    rows = result.items;
    const count = result.total,
      offset = +s.offset || 0;
    if (offset && offset >= count)
      return go(
        { ...s, offset: Math.max(0, Math.floor((count - 1) / size) * size) },
        false,
      );
    const pager = pagination(count, offset, size, "Top");
    const mode =
      s.view || (kind === "Books" || kind === "Adventures" ? "books" : "grid");
    let html =
      heading(title, btn("back", "‹ Back")) +
      mapBar(result.facets) +
      browseBar(!!result.facets) +
      (s.ids ? "<small>Ranked matches</small>" : "") +
      pager;
    const context = global ? await global : null;
    if (context)
      html +=
        '<div class="row">' +
        btn(
          "widen",
          "Show all " + fmt(context.total) + " library results",
          "Library",
        ) +
        "</div>";
    const altResult = other ? await other : null;
    if (other)
      html +=
        '<div class="row"><small>Elsewhere in Atlas</small>' +
        btn("widen", alt + " (" + fmt(altResult.total) + ")", alt) +
        "</div>";
    if (admin && !disc && count)
      html +=
        '<div class="row">' +
        btn("bulk", "Edit this page (" + rows.length + ")") +
        btn("bundle", "Download page as ZIP") +
        "</div>";
    else if (count && !disc) html += btn("bundle", "Download page as ZIP");
    const guide =
      !token && !offset && (disc || page === "Library" || page === "Maps")
        ? /\bczepeku\b/i.test(term) || (!count && term.trim().length >= 4)
          ? publisherGuide(term)
          : !term && (disc || page === "Maps") && !s.maptype && !s.terrain && !s.grid
            ? '<p class="publisher"><a href="#tomcartos">Tom Cartos · Free battle maps →</a> · <a href="#czepeku">Czepeku · Free downloads from the creator →</a></p>'
            : ""
        : "";
    if (!offset && (s.creator === "Tom Cartos" || /\btom cartos\b/i.test(term)))
      html += '<p class="publisher">Cartography by <a target="_blank" rel="noreferrer" href="https://www.tomcartos.com/">Tom Cartos</a> · ' +
        '<a target="_blank" rel="noreferrer" href="https://www.tomcartos.com/toms-open-map-license">Licence for eligible watermarked maps ↗</a> · ' +
        '<a target="_blank" rel="noreferrer" href="https://mab.to/Br3eU06a9J9Gi/eu1">Fantasy ↗</a> · ' +
        '<a target="_blank" rel="noreferrer" href="https://mab.to/xqvGbT2oCJusP/eu1">TC Modern ↗</a></p>';
    html += guide;
    html += count
      ? mode === "table"
        ? table(rows)
        : grid(
            rows,
            mode === "books"
              ? "books"
              : kind === "Tokens" || kind === "Assets"
                ? "contain"
                : "",
          )
      : guide && term
        ? ""
        : '<p class="note">No matches here. ' +
          btn("clear", "Clear filters") +
          "</p>";
    if (count) html += pagination(count, offset, size, "Bottom");
    if (altResult?.total)
      html +=
        "<br>" +
        heading(alt, to(alt, "Browse"), 2) +
        grid(altResult.items, "recent");
    paint(html);
    if (mode === "maps" && rows.length) openItem(rows[0].id, true);
  } catch (e) {
    paint(
      '<p class="note">' +
        E(e.message) +
        " " +
        btn("refresh", "Retry") +
        "</p>",
    );
  }
}
function modal(name, html) {
  replace(dialog, heading(name, btn("dismiss", "Close")) + html);
  if (!dialog.open) dialog.showModal();
}
const act: any = {
  mapMore: (_, button) => {
    const open = button.parentElement.classList.toggle("show");
    button.setAttribute("aria-expanded", String(open));
    button.textContent = open ? "Fewer options" : "More options";
  },
  mapType: (v) => go({ ...state, maptype: v, offset: 0 }),
  mapReset: () =>
    go({ ...state, maptype: "", terrain: "", grid: "", offset: 0 }),
  mapScope: (page) =>
    go({
      page,
      maps: 1,
      q: state.q,
      terrain: state.terrain,
      grid: state.grid,
      maptype: state.maptype,
      licence: state.licence,
    }),
  allOffers: () => go({ page: "Discover", q: state.q }),
  rights: () =>
    modal(
      "Using public downloads",
      "<p>These downloads are free for private games. The licence on each work controls any further use.</p><br>" +
        facts({
          CC0: "Public domain dedication. Credit is appreciated.",
          BY: "Credit the creator, keep the notices, link the licence and indicate changes.",
          NC: "Use and share only for noncommercial purposes.",
          ND: "Share the original unchanged. Do not distribute adaptations.",
          SA: "Share adaptations under the same or a compatible licence.",
        }) +
        "<p>Originals are unmodified. Atlas generates previews for display. Open an item to see its source, credits and full licence.</p>",
    ),
  pref: () => {
    prefs.interest = $("#interest").value.trim();
    prefs.mode = $("#prefMode").value;
    save();
    dialog.close();
    go("Home");
  },
  go: (v) => go(v),
  back: previous,
  dismiss: () => dialog.close(),
  refresh: () => init(),
  filter: () => {
    scopeOpen = !scopeOpen;
    render();
  },
  clear: () => {
    scopeOpen = false;
    go(state.page);
  },
  offset: (v) => go({ ...state, offset: v }),
  widen: (v) =>
    go({
      page: v,
      q: q.value,
      maps:
        v === "Discover" && (state.page === "Maps" || state.maps)
          ? 1
          : undefined,
    }),
  folder: (v) =>
    go({ page: "Library", folder: folderPaths[v], label: folderPaths[v] }),
  pack: (v) =>
    go({
      page: "Library",
      pack: packs[v].pack,
      creator: packs[v].who,
      label: packs[v].pack,
    }),
  apply: () => {
    const n = { ...state, offset: 0 };
    for (let i of $$("[data-param]")) n[i.dataset.param] = i.value.trim();
    if (n.page === "Discover" && /^maps?$/i.test(n.category || "")) {
      n.maps = 1;
      n.category = "";
    }
    scopeOpen = false;
    go(n);
  },
  save: () => bookmark("saved"),
  pin: () => bookmark("pins"),
  saved: (j) => go({ ...prefs.saved[j].state }),
  pinned: (j) => go({ ...prefs.pins[j].state }),
  fold: (k) => {
    toggle(prefs.fold, k);
    save();
    renderNav();
  },
  custom: custom,
  change: (v) => {
    const [k, j] = v.split(":");
    if (k === "hide") toggle(prefs.hide, names()[+j]);
    else if (k === "up" || k === "down") {
      let arr = names(),
        y = +j + (k === "up" ? -1 : 1);
      if (y >= 0 && y < arr.length) {
        arr.splice(y, 0, ...arr.splice(+j, 1));
        prefs.order = arr;
      }
    } else prefs[k].splice(+j, 1);
    save();
    renderNav();
    custom();
  },
  resetNav: () => {
    prefs.hide = [];
    prefs.order = [];
    prefs.fold = [];
    save();
    renderNav();
    custom();
  },
};
function custom() {
  modal(
    "Customize sidebar",
    '<label>Home recommendations<input id=interest value="' +
      E(prefs.interest || "fantasy") +
      '"></label><label>Default grouping<select id=prefMode>' +
      [
        ["mapsets", "Group variations"],
        ["files", "All entries"],
        ["equivalent", "Equivalent formats"],
      ]
        .map(
          ([v, l]) =>
            '<option value="' +
            v +
            '" ' +
            ((prefs.mode || "mapsets") === v ? "selected" : "") +
            ">" +
            l +
            "</option>",
        )
        .join("") +
      "</select></label>" +
      btn("pref", "Apply preferences") +
      "<hr>" +
      names()
        .map(
          (k, j) =>
            '<div class="row"><strong>' +
            E(k) +
            "</strong>" +
            btn(
              "change",
              prefs.hide.includes(k) ? "Show" : "Hide",
              "hide:" + j,
            ) +
            btn("change", "↑", "up:" + j) +
            btn("change", "↓", "down:" + j) +
            "</div>",
        )
        .join("") +
      ["pins", "saved"]
        .map((k) =>
          prefs[k]
            .map(
              (v, j) =>
                "<div>" +
                E(v.label) +
                " " +
                btn("change", "Remove", k + ":" + j) +
                "</div>",
            )
            .join(""),
        )
        .join("") +
      btn("resetNav", "Reset navigation"),
  );
}
function toggle(a, k) {
  let i = a.indexOf(k);
  if (i < 0) a.unshift(k);
  else a.splice(i, 1);
}
function bookmark(k) {
  let label = prompt("Shortcut name", state.q || state.label || state.page);
  if (label) {
    prefs[k].push({ label, state: { ...state, offset: 0 } });
    save();
    renderNav();
  }
}
async function init() {
  meta = await read("catalog");
  admin = meta.admin;
  $("#access").textContent = admin
    ? "Administrator"
    : token
      ? "Privileged viewer"
      : "Public library";
  $("#logout").textContent = token ? "Sign out" : "Sign in";
  prefs = {
    ...structuredClone(defaults),
    ...(admin
      ? meta.preferences
      : JSON.parse(
          localStorage.getItem(token ? "atlas-viewer" : "atlas-public") ||
            "null",
        )),
  };
  if (prefs.mode === "variants") prefs.mode = "mapsets";
  if ($("#app").hidden) {
    state = route() || state;
    q.value = state.q || "";
  }
  $("#login").hidden = true;
  $("#app").hidden = false;
  render();
}
$("#login").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  try {
    const r = await req("login", Object.fromEntries(new FormData(f)));
    token = r.token;
    sessionStorage.setItem("cove", token);
    f.reset();
    location.reload();
  } catch (e) {
    $("output", f).textContent = e.message;
  }
};
$("#guest").onclick = () => {
  $("#login").reset();
  $("#login").hidden = true;
  $("#app").hidden = false;
  $("#logout").focus();
};
$("#logout").onclick = async () => {
  if (!token) {
    $("#app").hidden = true;
    $("#login").hidden = false;
    $("#login input").focus();
    return;
  }
  try {
    await req("logout", {});
  } finally {
    exit();
  }
};
$("#menu").onclick = () => document.body.classList.toggle("fold");
function searchNow() {
  clearTimeout(timer);
  let page = state.page;
  if (
    [
      "Home",
      "Admin",
      "Categories",
      "Details",
      "Folders",
      "Collections",
    ].includes(page)
  )
    page = "Library";
  go({
    page,
    ...(page === state.page ? state : {}),
    q: q.value.trim(),
    offset: 0,
    ids: undefined,
  });
}
$("#search").onsubmit = (e) => {
  e.preventDefault();
  searchNow();
};
q.oninput = () => {
  clearTimeout(timer);
  timer = setTimeout(searchNow, 340);
};
document.onchange = (e) => {
  let i = e.target as HTMLInputElement;
  if (i.hasAttribute("data-page-size") && pageSizes.includes(Number(i.value))) {
    prefs.pageSize = Number(i.value);
    Promise.resolve(save()).catch(fail);
    return go({ ...state, offset: 0 }, false);
  }
  if (i.dataset.filter)
    go({ ...state, [i.dataset.filter]: i.value, offset: 0 });
};
document.onclick = async (e) => {
  if (["#czepeku", "#tomcartos"].includes(location.hash) &&
      (e.target as Element).closest('a[href="' + location.hash + '"]') && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
    e.preventDefault();
    return go(route());
  }
  const el = (e.target as Element).closest("[data-a]") as HTMLElement;
  if (!el) return;
  let a = el.dataset.a;
  try {
    await act[a]?.(el.dataset.v, el, e);
  } catch (e) {
    fail(e);
  }
};
document.onkeydown = (e) => {
  if (
    e.target instanceof HTMLInputElement ||
    e.target instanceof HTMLTextAreaElement
  )
    return;
  if (pop.open && !dialog.open) {
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      const delta = e.key === "ArrowLeft" ? -1 : 1;
      if (e.target.closest(".variation-strip")) moveVariation(delta);
      else act.step(delta);
    }
    return;
  }
  if (e.key === "/" && !dialog.open && !$("#app").hidden) {
    e.preventDefault();
    q.focus();
    q.select();
  }
};
