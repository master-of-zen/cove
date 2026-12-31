function saveUrl(url, name = "") {
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  if (url.startsWith("blob:"))
    setTimeout(() => URL.revokeObjectURL(url), 60000);
}
async function downloadZip(ids, filename = "Cove.zip") {
  if (!ids.length || ids.length > 200) throw Error("Select up to 200 files");
  toast("Preparing ZIP on the NAS…");
  saveUrl(
    URL.createObjectURL(await (await req("bundle", ids, true)).blob()),
    filename,
  );
}
Object.assign(act, {
  download: async (id) =>
    saveUrl(
      token ? (await req("ticket/" + id, {})).url : "/open/asset/file/" + id,
    ),
  allVariations: async (id, el) => {
    const map = active;
    if (map?.id !== Number(id) || !map.variations) return;
    el.disabled = true;
    const text = el.textContent;
    try {
      const files = map.variations;
      const parts = [[]];
      let size = 0;
      for (const file of files) {
        if (file.size > 2 ** 30)
          throw Error(
            "This file exceeds the 1 GiB ZIP limit. Download it individually.",
          );
        if (size + file.size > 2 ** 30 || parts.at(-1).length >= 120) {
          size = 0;
          parts.push([]);
        }
        parts.at(-1).push(file.id);
        size += file.size;
      }
      const name = (map.post || "Atlas")
        .replace(/[^\p{L}\p{N} _-]/gu, "")
        .slice(0, 90);
      for (const [index, part] of parts.entries()) {
        const n =
          parts.length > 1 ? " " + (index + 1) + " of " + parts.length : "";
        el.textContent = "Preparing ZIP" + n + "…";
        await downloadZip(part, name + " - Variations" + n + ".zip");
      }
    } finally {
      el.disabled = false;
      el.textContent = text;
    }
  },
  bundle: async () => {
    if (rows.reduce((a, i) => a + i.size, 0) > 1073741824)
      throw Error(
        "ZIP limit is 1 GiB. Download larger originals individually.",
      );
    await downloadZip(rows.map((i) => i.id));
  },
  packZip: async () => {
    const z = await read("find", {
      creator: active.who,
      pack: active.pack,
      originals: 1,
      limit: 120,
    });
    if (z.total > 120 || z.items.reduce((a, i) => a + i.size, 0) > 1073741824)
      throw Error(
        "Use individual downloads for collections over 120 files or 1 GiB",
      );
    await downloadZip(z.items.map((i) => i.id));
  },
});
async function preview(i, el, t) {
  const path = (k) => "asset/" + k + "/" + i.id;
  const e = i.ext;
  if (e === "pdf") {
    const info = await req(path("document"));
    let n = +prefs.bookmarks[i.id] || 1;
    el.innerHTML =
      '<div class="row"><button id=prev>‹</button><input id=pn type=number min=1 max="' +
      info.pages +
      '" aria-label="Page"> / ' +
      info.pages +
      '<button id=next>›</button><button id=mark>Bookmark</button><button id=zoom>Zoom</button></div><div id=strip></div><div id=paper><img class=wide></div><div class="row"><input id=within placeholder="Find in book"><button id=lookup>Find</button><span id=hits></span></div><details><summary>Page text</summary><pre id=pageText></pre></details><details><summary>Document properties</summary><pre>' +
      E(info.description) +
      "</pre></details>";
    async function page(v) {
      n = Math.max(1, Math.min(info.pages, v || 1));
      $("#pn", el).value = n;
      let a = Math.max(1, n - 2),
        page = n;
      $("#mark", el).textContent =
        prefs.bookmarks[i.id] === n ? "★ Bookmarked" : "☆ Bookmark";
      replace(
        $("#strip", el),
        Array.from(
          { length: Math.min(5, info.pages - a + 1) },
          (_, j) =>
            '<button data-p="' +
            (a + j) +
            '"><img alt="Page ' +
            (a + j) +
            '" data-src="' +
            path("thumb") +
            "?page=" +
            (a + j) +
            '"></button>',
        ).join(""),
      );
      read("pages", { id: i.id, page: n }).then((r) => {
        if (page === n)
          $("#pageText", el).textContent =
            r.text?.body || "Text extraction is pending or unavailable.";
      });
      let u = await blob(path("page") + "?page=" + n);
      if (n !== page || t !== serial) return URL.revokeObjectURL(u);
      const paper = $("#paper", el);
      clear(paper);
      $("img", paper).src = u;
      paper.scrollTop = 0;
    }
    el.onclick = (e) => {
      let p = e.target.closest("[data-p]");
      if (p) page(+p.dataset.p);
    };
    $("#prev", el).onclick = () => page(n - 1);
    $("#next", el).onclick = () => page(n + 1);
    $("#pn", el).onchange = (e) => page(+e.target.value);
    $("#zoom", el).onclick = () => $("#paper img", el).classList.toggle("big");
    $("#mark", el).onclick = () => {
      prefs.bookmarks[i.id] = prefs.bookmarks[i.id] === n ? 0 : n;
      save();
      page(n);
    };
    $("#lookup", el).onclick = async () => {
      const r = await read("pages", { id: i.id, q: $("#within", el).value });
      $("#hits", el).innerHTML =
        r.hits
          .map(
            (h) =>
              '<button data-p="' +
              Number(h.page) +
              '">' +
              Number(h.page) +
              "</button>",
          )
          .join(" ") || "No indexed matches";
    };
    return page(n);
  }
  if (["zip", "rar", "7z"].includes(e)) {
    const r = await read("find", { fid: i.fid, limit: 6 });
    replace(
      el,
      heading(
        fmt(r.total) + " indexed members",
        btn("contents", "Browse all"),
        2,
      ) + grid(r.items, "contain"),
    );
    return;
  }
  if (["json", "dungeondraft_map"].includes(e)) {
    el.innerHTML =
      "<small>Static scene and package data. Scripts disabled.</small><pre>" +
      E(JSON.stringify(await req(path("scene")), null, 2).slice(0, 18000)) +
      "</pre>";
    return;
  }
  if ("txt md rtf csv docx epub odt xlsx".split(" ").includes(e)) {
    el.innerHTML =
      "<pre>" + E((await req(path("document"))).description) + "</pre>";
    return;
  }
  if (["obj", "glb", "ply", "stl", "gltf", "3mf"].includes(e))
    return modelPreview(i, el, t);
  const video = ["webm", "mov", "mp4", "mkv"].includes(e);
  if (video || ["mp3", "flac", "wav", "m4a", "ogg", "opus"].includes(e)) {
    const tag = video ? "video" : "audio";
    if (i.size > 512 * 1024 ** 2) throw Error();
    el.innerHTML =
      "<div id=wave></div><" +
      tag +
      ' class="fit wide" controls playsinline></' +
      tag +
      "><label><input type=checkbox> Loop</label><small> Playback depends on browser codec support.</small>";
    const m = $(tag, el);
    const media = await blob(path("media"));
    if (t !== serial) return URL.revokeObjectURL(media);
    m.src = media;
    $("input", el).onchange = (e) => (m.loop = e.target.checked);
    if (!video) {
      const vals = await req(path("wave"));
      $("#wave", el).innerHTML = vals
        .map((x) => '<i style="height:' + Math.round(x * 100) + '%"></i>')
        .join("");
      $("#wave", el).onclick = (e) => {
        const box = e.currentTarget.getBoundingClientRect();
        m.currentTime = (m.duration * (e.clientX - box.left)) / box.width;
      };
    }
    return;
  }
  const tiled =
    i.size >= 12 * 1024 ** 2 && ["jpg", "jpeg", "webp", "png"].includes(e);
  const src = await blob(
    path(
      !tiled &&
        ["gif", "webp", "jpg", "jpeg", "png"].includes(e) &&
        i.size < 40 * 1024 ** 2
        ? "media"
        : "preview",
    ),
  );
  if (t !== serial) return URL.revokeObjectURL(src);
  el.innerHTML =
    '<div class="row"><label>Zoom <input id=z type=range min=25 max=700 value=100></label><button id=reset>Fit</button><button id=bg>Background</button><label><input id=lines type=checkbox> Grid</label><label>Columns <input id=cols type=number value=30 min=1 max=300></label><button id=measure>Measure</button><span id=dist></span></div><div id=viewport><div id=art><img draggable=false alt=""><div id=tiles></div><div id=overlay></div></div></div><div class="row"><small id=dims></small><button id=compare>Compare variants</button></div><div id=pairs></div>';
  const view = $("#viewport", el),
    art = $("#art", el),
    image = $("img", art),
    z = $("#z", el),
    cols = $("#cols", el),
    ol = $("#overlay", el);
  $("#compare", el).hidden = !!i.mapLabels || !i.variations;
  image.classList.add("decoding");
  image.src = src;
  await image.decode();
  image.classList.remove("decoding");
  if (t !== serial) return;
  $("#dims", el).textContent =
    image.naturalWidth +
    " × " +
    image.naturalHeight +
    " px · " +
    (i.ext === "pdf" ? "page" : "display source");
  let measure = false,
    start,
    drag,
    bg = lightPreview(i) ? 3 : 0;
  if (bg === 3) view.style.background = "#fff";
  let building = false;
  async function tiles() {
    if (!tiled || building) return;
    building = true;
    const out = $("#dims", el);
    out.textContent = "Preparing high-resolution tiles…";
    try {
      const [w, h] = await req(path("tile"));
      if (t !== serial) return;
      let html = "";
      for (let y = 0; y * 512 < h; y++)
        for (let x = 0; x * 512 < w; x++) {
          html +=
            '<img draggable=false alt="" data-src="' +
            path("tile") +
            "?page=" +
            (2 + y * 128 + x) +
            '" style="position:absolute;left:' +
            (51200 * x) / w +
            "%;top:" +
            (51200 * y) / h +
            "%;width:" +
            (100 * Math.min(512, w - x * 512)) / w +
            "%;height:" +
            (100 * Math.min(512, h - y * 512)) / h +
            '%">';
        }
      replace($("#tiles", el), html);
      out.textContent = w + " × " + h + " px · original scale tiles";
    } catch {
      out.textContent = "Reduced preview · high-resolution tiles unavailable";
    }
  }
  const update = () => {
    let w =
      (Math.min(
        view.clientWidth,
        (view.clientHeight * image.naturalWidth) / image.naturalHeight,
      ) *
        z.value) /
      100;
    art.style.width = w + "px";
    art.style.top =
      Math.max(
        0,
        (view.clientHeight - (w * image.naturalHeight) / image.naturalWidth) /
          2,
      ) + "px";
    if (+z.value > 130) tiles();
    ol.style.backgroundSize =
      w / Math.max(1, +cols.value) +
      "px " +
      w / Math.max(1, +cols.value) +
      "px";
    ol.classList.toggle("lines", $("#lines", el).checked);
  };
  z.oninput = cols.oninput = $("#lines", el).onchange = update;
  $("#reset", el).onclick = () => {
    z.value = 100;
    update();
  };
  $("#bg", el).onclick = () =>
    (view.style.background = ["#081115", "#cbc1ab", "#58736e", "#fff"][
      ++bg % 4
    ]);
  $("#measure", el).onclick = (e) => {
    measure = !measure;
    start = null;
    e.target.textContent = measure ? "Pick two points" : "Measure";
    ol.replaceChildren();
  };
  view.onwheel = (e) => {
    e.preventDefault();
    z.value = +z.value * Math.exp(-e.deltaY / 600);
    update();
  };
  view.onpointerdown = (e) => {
    if (measure) {
      const r = art.getBoundingClientRect(),
        x = (e.clientX - r.left) / r.width,
        y = (e.clientY - r.top) / r.height;
      if (!start) ol.replaceChildren();
      ol.insertAdjacentHTML(
        "beforeend",
        '<b style="left:' + 100 * x + "%;top:" + 100 * y + '%"></b>',
      );
      if (start) {
        $("#dist", el).textContent =
          (
            Math.hypot(x - start.x, ((y - start.y) * r.height) / r.width) *
            +cols.value
          ).toFixed(1) + " squares";
        start = null;
      } else start = { x, y };
    } else {
      view.setPointerCapture(e.pointerId);
      drag = [e.clientX + view.scrollLeft, e.clientY + view.scrollTop];
    }
  };
  view.onpointermove = (e) => {
    if (drag) {
      view.scrollLeft = drag[0] - e.clientX;
      view.scrollTop = drag[1] - e.clientY;
    }
  };
  view.onpointerup = view.onpointercancel = () => (drag = null);
  const observer = new ResizeObserver(update);
  observer.observe(view);
  cleanup = () => observer.disconnect();
  update();
  if (tiled)
    $("#dims", el).textContent += " · zoom past 130% to load full detail";
  $("#compare", el).onclick = async () => {
    const files = await read("find", {
      ids: i.variations.map((v) => v.id).join(","),
      mode: "files",
      limit: 120,
    });
    if (t !== serial) return;
    replace($("#pairs", el), grid(files.items, "contain"));
  };
  if (["dd2vtt", "uvtt"].includes(e)) {
    const scene = await req(path("scene"));
    el.insertAdjacentHTML(
      "beforeend",
      "<details><summary>Scene data</summary><pre>" +
        E(JSON.stringify(scene, null, 2)) +
        "</pre></details>",
    );
  }
}
async function modelPreview(i, el, t) {
  if (i.size > 90000000) throw Error();
  const T = await import("three"),
    { OrbitControls } = await import("three/addons/controls/OrbitControls.js");
  const manager = new T.LoadingManager();
  manager.setURLModifier((u) => {
    if (!/^(data|blob):/.test(u)) throw Error("External reference");
    return u;
  });
  const buf = await (
    await req("asset/media/" + i.id, undefined, true)
  ).arrayBuffer();
  let obj;
  if (i.ext === "obj")
    obj = new (await import("three/addons/loaders/OBJLoader.js")).OBJLoader(
      manager,
    ).parse(new TextDecoder().decode(buf));
  else if (i.ext === "3mf")
    obj = new (await import("three/addons/loaders/3MFLoader.js")).ThreeMFLoader(
      manager,
    ).parse(buf);
  else if (["glb", "gltf"].includes(i.ext))
    obj = (
      await new (await import("three/addons/loaders/GLTFLoader.js")).GLTFLoader(
        manager,
      ).parseAsync(buf, "")
    ).scene;
  else {
    const L =
      i.ext === "ply"
        ? (await import("three/addons/loaders/PLYLoader.js")).PLYLoader
        : (await import("three/addons/loaders/STLLoader.js")).STLLoader;
    const geo = new L().parse(buf);
    geo.computeVertexNormals();
    obj = new T.Mesh(geo, new T.MeshStandardMaterial({ color: 0xc6c5ae }));
  }
  if (t !== serial) return;
  const renderer = new T.WebGLRenderer({ antialias: true }),
    s = new T.Scene(),
    box = new T.Box3().setFromObject(obj),
    dim = box.getSize(new T.Vector3()),
    radius = dim.length();
  obj.position.sub(box.getCenter(new T.Vector3()));
  const camera = new T.PerspectiveCamera(50, 1, radius / 500, radius * 100);
  camera.position.set(radius * 0.85, radius * 0.55, radius);
  const sun = new T.DirectionalLight(0xfff6dd, 3);
  sun.position.set(2, 4, 3);
  s.add(obj, sun, new T.HemisphereLight(0xcceeff, 0x776655, 1.2));
  el.innerHTML =
    "<label>Light <input type=range min=0 max=8 step=.1 value=3></label> " +
    dim
      .toArray()
      .map((v) => v.toFixed(2))
      .join(" × ") +
    " model units";
  renderer.setSize(
    Math.min(el.clientWidth, innerHeight * 0.64),
    Math.min(el.clientWidth, innerHeight * 0.64),
  );
  el.append(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement),
    draw = () => renderer.render(s, camera);
  controls.addEventListener("change", draw);
  $("input", el).oninput = (e) => {
    sun.intensity = +e.target.value;
    draw();
  };
  draw();
  cleanup = () => {
    controls.dispose();
    s.traverse((x) => {
      x.geometry?.dispose();
      x.material?.dispose?.();
    });
    renderer.dispose();
    renderer.forceContextLoss();
  };
}
