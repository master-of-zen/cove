let management: any = {},
  decisions: any,
  editing = [],
  offerPerson = "";
const adminSave = (key, value) => req("admin/save", { key, value });
const field = (k, label, value = "", type = "text") =>
  "<label>" +
  E(label) +
  '<input id="' +
  E(k) +
  '" type="' +
  type +
  '" value="' +
  E(value) +
  '"></label>';
const textArea = (id, label, v) =>
  "<label>" +
  E(label) +
  '<textarea id="' +
  id +
  '">' +
  E(v) +
  "</textarea></label>";
const val = (id) => $("#" + id).value.trim();
const control = (label, content) =>
  "<details class=panel><summary>" +
  E(label) +
  "</summary>" +
  content +
  "</details>";
const unpack = (s) =>
  s
    .split(/\n|,/)
    .map((w) => w.trim())
    .filter(Boolean);
async function decisionEditor(o) {
  decisions = (await read("manage")).decisions || {
    v: 1,
    people: {},
    offers: {},
  };
  const d = decisions.offers[o.id] || {},
    p = decisions.people[o.cid] || {};
  offerPerson = o.cid;
  return (
    '<hr><h2>My decision</h2><div class="fields"><label>Status<select id=choice>' +
    [
      "Undecided",
      "Interested",
      "Planned",
      "Purchased",
      "Downloaded",
      "Verified",
      "Skip",
    ]
      .map(
        (s) =>
          "<option " +
          (s === d.status ? "selected" : "") +
          ">" +
          s +
          "</option>",
      )
      .join("") +
    "</select></label>" +
    field("paid", "Amount paid", d.paid, "number") +
    field("cur", "Currency", d.cur || o.currency) +
    field("rating", "Creator rating 1–5", p.rating, "number") +
    "</div>" +
    textArea("personal", "Creator notes", p.notes) +
    textArea("reason", "Offer notes", d.notes) +
    btn("decide", "Save decision", "", "gold")
  );
}
async function dashboard() {
  management = await read("manage");
  decisions = management.decisions || { v: 1, people: {}, offers: {} };
  const m = management,
    t = meta.taxonomy || {},
    j = m.jobs,
    cfg = m.config || {};
  const jobs = j
    .map(
      (x) =>
        '<div class="row"><strong>' +
        E(x.k) +
        "</strong><small>" +
        E(x.state) +
        " · " +
        E(x.note) +
        "</small></div>",
    )
    .join("");
  const toggles = ["index", "text", "vision", "pairs", "fetch"]
    .map((k) =>
      btn("pause", ((cfg[k] ?? k !== "fetch") ? "Pause " : "Resume ") + k, k),
    )
    .join("");
  const tax =
    textArea(
      "types",
      "Categories, one per line. Use / for nesting.",
      (t.types || []).join("\n"),
    ) +
    textArea("fields", "Custom metadata fields", (t.fields || []).join("\n")) +
    textArea(
      "aliases",
      "Search aliases, one group per line",
      Object.entries(t.aliases || {})
        .map(([k, v]) => k + " = " + v)
        .join("\n"),
    ) +
    btn("taxonomy", "Save taxonomy");
  return (
    heading("Manage Atlas", btn("refresh", "Refresh")) +
    '<div class="columns"><section><h2>NAS activity</h2>' +
    jobs +
    '<div class="row">' +
    toggles +
    "</div><small>Changes apply between items. Fetch retries public free listings only. It stops on access errors.</small></section><section><h2>Library</h2>" +
    facts({
      Files: meta.files[0].n,
      Size: bytes(meta.files[0].bytes),
      Creators: fmt(meta.offers[0].people),
      Offers: fmt(meta.offers[0].n),
    }) +
    btn("scan", "Reconcile now") +
    field("upload", "Import a file (up to 1 GiB)", "", "file") +
    btn("upload", "Upload to Cove / Imports", "", "gold") +
    control(
      "Acquisition and review",
      m.attempts.map((x) => "<p>" + E(x.id + " · " + x.why) + "</p>").join("") +
        m.issues
          .map((x) => "<p>" + E(x.path + " · " + (x.issue || x.state)) + "</p>")
          .join("") +
        btn("export", "All review rows", "Queue.csv"),
    ) +
    "</section></div>" +
    control("Categories, tags and aliases", tax) +
    control(
      "AI and privacy",
      "<p>Local image search uses EmbeddingGemma 2. Approve or reject suggestions in Edit item. Your tags have priority. Pause vision to stop new image analysis.</p>" +
        field("provider", "Preferred subscription provider", cfg.provider) +
        "<p>Cloud transfers disabled. No subscription connector has verified included inference. No metered fallback.</p>" +
        btn("provider", "Save preference"),
    ) +
    control(
      "Exports and Wayfinder import",
      '<div class="row">' +
        [
          "FreeReview.csv",
          "Offers.csv",
          "Downloads.csv",
          "Queue.csv",
          "History.jsonl",
          "SHA256SUMS",
          "Audit.txt",
        ]
          .map((n) => btn("export", n, n))
          .join("") +
        btn("decisions", "Decisions.json") +
        "</div><p>Exports refresh after indexing. Import a Wayfinder v1 JSON backup to merge decisions by stable ID.</p>" +
        field("backup", "Wayfinder backup", "", "file") +
        btn("import", "Preview merge"),
    ) +
    control(
      "Trash (" + m.trash.length + ")",
      m.trash
        .map(
          (x) =>
            "<div>" +
            E(x.path) +
            " " +
            btn("restore", "Restore", x.id) +
            btn("purge", "Delete permanently", x.id, "danger") +
            "</div>",
        )
        .join("") || "Trash is empty",
    ) +
    control(
      "Activity",
      m.journal
        .map(
          (x) =>
            "<p>" +
            E(new Date(x.ts * 1000).toLocaleString() + " · " + x.op) +
            "</p>",
        )
        .join("") || "No user changes yet",
    ) +
    control(
      "Access",
      "<label>Account<select id=role><option>viewer</option><option>admin</option></select></label>" +
        field("pw", "New password (16+ characters)", "", "password") +
        field("repeat", "Repeat password", "", "password") +
        btn("rotate", "Change password and revoke sessions", "", "danger"),
    )
  );
}
async function command(data, upload = false) {
  const r = await req(upload ? "admin/upload" : "admin/command", data);
  if (r.error) throw Error(r.error);
  dialog.close();
  if (pop.open) pop.close();
  await init();
  toast("Saved on the NAS");
}
const editable = () =>
  Array.from(
    new Set([
      "tags",
      "system",
      "genre",
      "language",
      "licence",
      "summary",
      "levels",
      "duration",
      "rating",
      ...(meta.taxonomy?.fields || []),
    ]),
  );
function editor(items) {
  editing = items;
  const i = items.length === 1 ? items[0] : null;
  const label = i?.prediction?.label;
  modal(
    i ? "Edit item" : "Edit " + items.length + " items",
    (i
      ? "<p>" + E(i.title) + "</p>"
      : control(
          "Affected items",
          items.map((x) => "<p>" + E(x.title) + "</p>").join(""),
        ) +
        "<small>Blank fields stay unchanged. A value replaces that field on every listed item.</small>") +
      (i?.kind === "Maps"
        ? "<details><summary>Correct map filters</summary><small>Add comma-separated entries to Tags. For example, map:city, map:battle, map:gridless. Each entry overrides automatic labels in its group after indexing. Remove it to restore automatic labels.</small>" +
          facts({
            "Map type": Object.keys(mapTypes).join(", "),
            Environment: Object.keys(terrainNames).join(", "),
            Grid: Object.keys(grids).join(", "),
          }) +
          "</details>"
        : "") +
      (label
        ? '<div class="row">Suggested tag · ' +
          E(label) +
          " " +
          btn("feedback", "Accept", "accept") +
          btn("feedback", "Reject", "reject") +
          E(i.attr?.accept ? "Accepted" : i.attr?.reject ? "Rejected" : "") +
          "</div>"
        : "") +
      '<div class="fields">' +
      field("kind", "Category", i?.kind) +
      field("pack", "Collection", i?.pack) +
      editable()
        .map((k, j) => field("meta" + j, k, i?.edited?.[k]))
        .join("") +
      "</div>" +
      btn("applyEdit", "Save metadata", "", "gold") +
      (i && i.member < 0
        ? "<hr>" +
          field("destination", "Path relative to Cove", i.path) +
          btn("move", "Move or rename") +
          " " +
          btn("trash", "Move to trash", "", "danger")
        : i
          ? "<p>Update the collection to move this virtual asset. Its original archive stays intact.</p>"
          : ""),
  );
}
async function configure(patch) {
  await adminSave("config", { ...management.config, ...patch });
  render();
}
Object.assign(act, {
  decide: async () => {
    if (
      (val("rating") && !["1", "2", "3", "4", "5"].includes(val("rating"))) ||
      +val("paid") < 0
    )
      throw Error("Check rating and price");
    decisions.offers[offerId] = {
      ...decisions.offers[offerId],
      status: val("choice"),
      paid: val("paid"),
      cur: val("cur"),
      notes: val("reason"),
    };
    decisions.people[offerPerson] = {
      ...decisions.people[offerPerson],
      rating: val("rating"),
      notes: val("personal"),
    };
    await adminSave("decisions", decisions);
    dialog.close();
    toast("Decision saved");
  },
  decisions: () =>
    saveUrl(
      URL.createObjectURL(new Blob([JSON.stringify(decisions, null, 2)])),
      "Decisions.json",
    ),
  export: async (n) => saveUrl(await blob("admin/export/" + n), n),
  import: async () => {
    const d = JSON.parse(await $("#backup").files[0].text());
    if (d.v !== 1) throw Error("Expected a Wayfinder v1 backup");
    let count = 0,
      clashes = 0;
    for (let k of ["people", "offers"]) {
      if (!d[k] || Array.isArray(d[k]) || typeof d[k] !== "object")
        throw Error("Invalid backup");
      for (const [id, v] of Object.entries(d[k])) {
        if (
          id in Object.prototype ||
          !v ||
          typeof v !== "object" ||
          Array.isArray(v) ||
          Object.values(v).some(
            (x) => !["number", "boolean", "string"].includes(typeof x),
          )
        )
          throw Error("Invalid entry");
        count++;
        if (Object.hasOwn(decisions[k], id)) clashes++;
      }
    }
    if (
      confirm(
        "Merge " +
          count +
          " entries? Imported values replace " +
          clashes +
          " overlapping entries. The previous version stays in the NAS journal.",
      )
    ) {
      await adminSave("decisions", {
        v: 1,
        people: { ...decisions.people, ...d.people },
        offers: { ...decisions.offers, ...d.offers },
      });
      render();
    }
  },
  provider: () => configure({ provider: val("provider") }),
  pause: (k) => configure({ [k]: !(management.config?.[k] ?? k !== "fetch") }),
  taxonomy: async () => {
    const aliases = Object.fromEntries(
      val("aliases")
        .split("\n")
        .filter((x) => x.includes("="))
        .map((x) => x.split("=").map((w) => w.trim())),
    );
    const types = [
      ...new Set(
        unpack(val("types")).flatMap((x) =>
          x.split("/").map((_, j) =>
            x
              .split("/")
              .slice(0, j + 1)
              .join("/"),
          ),
        ),
      ),
    ];
    const fields = unpack(val("fields"));
    if (
      fields.some((x) =>
        [
          "q",
          "ids",
          "page",
          "offset",
          "kind",
          "ext",
          "pack",
          "creator",
          "__proto__",
          "scope",
          "limit",
        ].includes(x),
      )
    )
      throw Error("Reserved field name");
    await adminSave("taxonomy", { types, fields, aliases });
    await init();
    toast("Taxonomy saved");
  },
  rotate: async () => {
    const role = val("role");
    if (val("pw").length < 16 || val("pw") !== val("repeat"))
      throw Error("Check length and matching passwords");
    if (
      !confirm(
        "Revoke all " +
          role +
          " sessions and invalidate the initial password file?",
      )
    )
      return;
    await req("admin/password", { role, password: val("pw") });
    if (role === "admin") exit();
    else {
      render();
      toast("Viewer sessions revoked");
    }
  },
  scan: () => command({ op: "scan" }),
  upload: () => {
    const f = $("#upload").files[0];
    if (!f) throw Error("Choose a file");
    let d = new FormData();
    d.append("file", f);
    return command(d, true);
  },
  manage: () => editor([active]),
  bulk: () => editor(rows),
  feedback: (k) => {
    const l = active.prediction.label,
      tags = unpack(val("meta0")).filter((t) => t !== l);
    if (k === "accept") tags.push(l);
    return command({
      op: "edit",
      ids: [active.id],
      fields: { tags: tags.join(", ") },
      feedback: k,
      label: l,
    });
  },
  applyEdit: () => {
    if (
      editing.length > 1 &&
      !confirm("Update " + editing.length + " listed items?")
    )
      return;
    return command({
      op: "edit",
      ids: editing.map((i) => i.id),
      kind: val("kind"),
      pack: val("pack"),
      fields: Object.fromEntries(
        editable()
          .map((k, j) => [k, val("meta" + j)])
          .filter((x) => editing.length === 1 || x[1]),
      ),
    });
  },
  move: () => {
    if (confirm("Move " + active.path + " to " + val("destination") + "?"))
      return command({ op: "move", fid: active.fid, path: val("destination") });
  },
  trash: () => {
    if (
      confirm(
        "Move " +
          active.path +
          " and any contained items to recoverable trash?",
      )
    )
      return command({ op: "trash", fid: active.fid });
  },
  restore: (fid) => command({ op: "restore", fid }),
  purge: (fid) => {
    const path = management.trash.find((x) => x.id == fid).path;
    if (
      prompt(
        "Permanently remove this file? Type its full path to confirm.\n" + path,
      ) === path
    )
      return command({ op: "purge", fid, confirm: path });
  },
});

// Work on a draft until Save. Search always returns individual files, including
// members of other groups, even when the gallery is in grouped mode.
async function editVariations(id) {
  if (!admin) return;
  const item = await read("item", { id });
  const original = item.variations || [item];
  const initialTitle = (item.post || item.title).slice(0, 240);
  const draft = new Map();
  let cover,
    ticket = 0,
    debounce,
    hits = [],
    saving = false;
  modal(
    "Manage variations",
    '<div id="variation-editor"><label>Post title<input id="post-name" maxlength="240" value="' +
      E(initialTitle) +
      '"></label>' +
      '<div class="row"><strong id="set-size"></strong><span class="spacer"></span>' +
      (original.length > 1 ? btn("splitSet", "Separate all") : "") +
      btn("resetSet", "Reset changes") +
      "</div>" +
      '<div class="set-list" id="set-members"></div><small id="set-note" aria-live="polite"></small>' +
      '<label>Add files from the library<input type="search" id="set-query" placeholder="Search by name or #item number"></label>' +
      '<div class="set-list" id="set-hits"></div><div id="set-pager" class="row"></div>' +
      "<small>Names you enter and group changes are visible on eligible public posts. Private files stay private. Originals stay unchanged.</small>" +
      '<div class="row"><button class="gold" id="set-save" data-a="saveSet">Save changes</button>' +
      btn("dismiss", "Cancel") +
      '</div><output role="status"></output></div>',
  );
  const editor = $("#variation-editor"),
    list = $("#set-members"),
    query = $("#set-query"),
    title = $("#post-name");
  const valid = () => dialog.open && editor.isConnected;
  const add = (file) => {
    if (draft.has(file.id)) return;
    if (draft.size >= 120) throw Error("A post can have up to 120 variations");
    const label = (file.label || file.title || file.ext.toUpperCase()).slice(
      0,
      180,
    );
    draft.set(file.id, { ...file, label, initial: label });
    if (!draft.has(cover)) cover = file.id;
  };
  function showHits() {
    replace(
      $("#set-hits"),
      hits
        .map(
          (file) =>
            '<div class="set-result">' +
            pic(file) +
            "<div><strong>" +
            E(file.title) +
            "</strong><small>" +
            E(
              [file.who, file.pack, file.ext.toUpperCase(), "#" + file.id].join(
                " · ",
              ),
            ) +
            "</small></div>" +
            (draft.has(file.id)
              ? "<small>In post</small>"
              : file.variationCount > 1
                ? '<div class="add-actions">' +
                  btn("addOne", "Move here", file.id) +
                  btn("addSet", "Add all " + file.variationCount, file.id) +
                  "</div>"
                : btn("addOne", "Add", file.id)) +
            "</div>",
        )
        .join("") || "<small>No matching files</small>",
    );
  }
  function draw() {
    const arr = Array.from(draft.values());
    const split = arr.length < 2,
      removed = original.filter((f) => !draft.has(f.id));
    $("#set-size").textContent = split
      ? "Single files"
      : arr.length + " variations";
    $("#set-save").disabled =
      saving ||
      (split ? original.length < 2 : removed.length === original.length);
    $("#set-note").textContent = split
      ? original.length > 1
        ? "Saving separates the original group into individual files."
        : "Add another file to start a group."
      : removed.length === original.length
        ? "Keep at least one file from this post."
        : "Choose Main to set the cover." +
          (removed.length
            ? " " + removed.length + " removed from this post."
            : "") +
          (arr.some(
            (f) => f.variationCount > 1 && !original.some((o) => o.id === f.id),
          )
            ? " Added members will leave their old posts."
            : "");
    replace(
      list,
      arr
        .map(
          (file) =>
            '<div class="set-member">' +
            pic(file) +
            '<div><input maxlength="180" aria-label="Variation name for ' +
            E(file.title) +
            '" data-label="' +
            file.id +
            '" value="' +
            E(file.label) +
            '"><small>' +
            E(file.title + " · " + file.ext.toUpperCase() + " · #" + file.id) +
            "</small></div>" +
            '<label><input type="radio" name="set-cover" value="' +
            file.id +
            '" ' +
            (file.id === cover ? "checked" : "") +
            "> Main</label>" +
            btn(
              "detach",
              original.some((o) => o.id === file.id) ? "Separate" : "Remove",
              file.id,
            ) +
            "</div>",
        )
        .join(""),
    );
    showHits();
  }
  function reset() {
    draft.clear();
    original.forEach(add);
    cover = original[0].id;
    title.value = initialTitle;
    draw();
  }
  list.oninput = (e) => {
    const field = e.target;
    if (field.dataset.label)
      draft.get(+field.dataset.label).label = field.value;
    if (field.name === "set-cover") cover = +field.value;
  };
  async function search(offset = 0) {
    const n = ++ticket,
      term = query.value.trim(),
      same = !term;
    const params = same
      ? { pack: item.pack, creator: item.who }
      : /^#\d+$/.test(term)
        ? { ids: term.slice(1) }
        : { q: term };
    if (!hits.length)
      $("#set-hits").innerHTML = "<small>Looking up files…</small>";
    const result = await read("pick", { ...params, limit: 12, offset });
    if (n !== ticket || !valid()) return;
    hits = result.items;
    showHits();
    $("#set-hits").scrollTop = 0;
    $("#set-pager").innerHTML =
      (offset ? btn("setPage", "‹ Previous", offset - 12) : "") +
      "<small>" +
      (same ? "Same collection · " : "") +
      fmt(result.total) +
      (result.total === 1 ? " file" : " files") +
      "</small>" +
      (offset + 12 < result.total ? btn("setPage", "Next ›", offset + 12) : "");
  }
  query.oninput = () => {
    ticket++;
    clearTimeout(debounce);
    debounce = setTimeout(() => {
      if (valid()) search().catch(fail);
    }, 300);
  };
  Object.assign(act, {
    setPage: (v) => search(+v),
    resetSet: reset,
    splitSet: () => {
      draft.clear();
      draw();
    },
    detach: (v) => {
      draft.delete(+v);
      if (cover === +v) cover = draft.keys().next().value;
      draw();
    },
    addOne: (v) => {
      add(hits.find((f) => f.id === +v));
      draw();
      list.scrollTop = list.scrollHeight;
    },
    addSet: async (v) => {
      const other = await read("item", { id: v });
      if (!valid()) return;
      const members = other.variations || [other];
      if (draft.size + members.filter((f) => !draft.has(f.id)).length > 120)
        throw Error("A post can have up to 120 variations");
      members.forEach((f) => add({ ...f, variationCount: members.length }));
      draw();
      list.scrollTop = list.scrollHeight;
    },
    saveSet: async () => {
      if (saving || !valid()) return;
      const members =
        draft.size < 2
          ? []
          : Array.from(draft.values(), (f) => ({
              id: f.id,
              family: f.family,
              label: f.label.trim(),
              renamed: f.label.trim() !== f.initial,
            }));
      if (
        members.length &&
        (!title.value.trim() || members.some((f) => !f.label))
      )
        throw Error("Enter a post title and a name for every variation.");
      const data = {
        op: "variations",
        original: original.map((f) => ({ id: f.id, family: f.family })),
        members,
        main: members.length ? cover : null,
        title: title.value.trim(),
        renamePost: title.value.trim() !== initialTitle,
      };
      saving = true;
      editor.inert = true;
      try {
        const r = await req("admin/command", data);
        if (r.error) throw Error(r.error);
        if (!valid()) return;
        dialog.close();
        const wasOpen = pop.open,
          full = pop.classList.contains("full");
        const focus = members.length ? data.main : item.id;
        if (state.page === "Details" && !wasOpen)
          state = { ...state, id: focus };
        await render();
        if (wasOpen && pop.open) await openItem(focus, full);
        toast(members.length ? "Variations saved" : "Files separated");
      } finally {
        editor.inert = false;
        saving = false;
      }
    },
  });
  reset();
  await search();
}
act.editVariations = editVariations;
