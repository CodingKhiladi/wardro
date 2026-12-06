// Wardro rack: hang every piece, magnify the ones under the cursor like a dock.

const $ = (sel) => document.querySelector(sel);
const RAIL_ORDER = ["outerwear", "top", "dress", "bottom"];
const SHELF = new Set(["shoes", "accessory"]);
const CATEGORY_LABEL = {
  top: "Top", bottom: "Bottom", dress: "Dress", outerwear: "Layer", shoes: "Shoes", accessory: "Accessory",
};

// A wooden hanger with a metal hook. The hook loops over the rail.
const HANGER = `
<svg class="hanger" viewBox="0 0 100 40" aria-hidden="true">
  <path d="M50 27 V17 C50 13 46 12 46 7.5 C46 4 48.5 2 51.5 2 C54.5 2 57 4 57 7" fill="none"
        stroke="#7c7c7c" stroke-width="2.2" stroke-linecap="round"/>
  <path d="M15 38 Q32 31 50 26 Q68 31 85 38" fill="none" stroke="#a87443" stroke-width="5.5" stroke-linecap="round"/>
  <path d="M15 38 Q32 31 50 26 Q68 31 85 38" fill="none" stroke="#d29c66" stroke-width="2.2" stroke-linecap="round" opacity=".7"/>
  <rect x="46.5" y="24" width="7" height="5" rx="1.5" fill="#9a6a3c"/>
</svg>`;

let config = null;
let items = [];
let lastAdded = null;

// ---- helpers ------------------------------------------------------------------
function lightness(hex) {
  const n = parseInt(hex.slice(1), 16);
  const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function careTag(item) {
  return `<span class="tag">${item.formality_label} · ${item.warmth}</span>`;
}

function dots(item) {
  return `<span class="dots">${item.swatches
    .map((hex, i) => `<span class="dot" title="${item.colors[i]}" style="background:${hex}"></span>`)
    .join("")}</span>`;
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || `Request failed (${res.status})`);
  return body;
}

// ---- caption ------------------------------------------------------------------
function showCaption(item) {
  const cap = $("#caption");
  if (!item) {
    cap.innerHTML = items.length
      ? `<span class="hint-line">Move along the rack to look through your clothes, and click one to pick it up</span>`
      : "";
    return;
  }
  cap.innerHTML = `<b>${escapeHtml(item.name)}</b>${careTag(item)}${dots(item)}`;
}

// ---- dock magnification -------------------------------------------------------
// Like the macOS dock: the piece nearest the cursor grows most, its neighbours
// a little less, falling off smoothly over `radius` pixels.
function makeDock(container, { max, radius }) {
  let els = [];
  let centers = [];
  let frame = 0;

  function measure() {
    els = [...container.children];
    const left = container.getBoundingClientRect().left - container.scrollLeft;
    centers = els.map((el) => {
      const r = el.getBoundingClientRect();
      return r.left - left + r.width / 2;
    });
  }

  function apply(x) {
    let best = null, bestD = Infinity;
    els.forEach((el, i) => {
      const d = Math.abs(x - centers[i]);
      const t = Math.min(d / radius, 1);
      const s = 1 + max * (Math.cos(t * Math.PI) + 1) / 2;
      el.style.setProperty("--s", s.toFixed(3));
      if (d < bestD) { bestD = d; best = el; }
    });
    els.forEach((el) => el.classList.toggle("is-active", el === best));
    showCaption(best ? items.find((i) => i.id === best.dataset.id) : null);
  }

  function reset() {
    els.forEach((el) => { el.style.setProperty("--s", 1); el.classList.remove("is-active"); });
    showCaption(null);
  }

  container.addEventListener("mousemove", (e) => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      const left = container.getBoundingClientRect().left - container.scrollLeft;
      apply(e.clientX - left);
    });
  });
  container.addEventListener("mouseleave", () => { cancelAnimationFrame(frame); reset(); });
  container.addEventListener("focusin", (e) => {
    const i = els.indexOf(e.target.closest(".hang, .shoe"));
    if (i >= 0) apply(centers[i]);
  });
  container.addEventListener("focusout", (e) => {
    if (!container.contains(e.relatedTarget)) reset();
  });

  return { measure, reset };
}

const railDock = makeDock($("#hangers"), { max: 0.6, radius: 210 });
const shelfDock = makeDock($("#shelf"), { max: 0.5, radius: 170 });

// ---- render -------------------------------------------------------------------
function render() {
  const onRail = items
    .filter((i) => !SHELF.has(i.category))
    .sort((a, b) =>
      RAIL_ORDER.indexOf(a.category) - RAIL_ORDER.indexOf(b.category) ||
      lightness(b.swatches[0]) - lightness(a.swatches[0]));
  const onShelf = items
    .filter((i) => SHELF.has(i.category))
    .sort((a, b) => a.category.localeCompare(b.category) || lightness(b.swatches[0]) - lightness(a.swatches[0]));

  $("#hangers").innerHTML = onRail.map((i) => `
    <button class="hang${i.has_cutout ? " is-photo" : ""}${i.id === lastAdded ? " is-new" : ""}"
            type="button" data-id="${i.id}" data-cat="${i.category}" aria-label="${escapeHtml(i.name)}">
      <span class="swing">${HANGER}<img class="garment" src="${i.art}" alt="" draggable="false"></span>
    </button>`).join("");

  $("#shelf").innerHTML = onShelf.map((i) => `
    <button class="shoe${i.category === "accessory" && !i.has_cutout ? " is-box" : ""}"
            type="button" data-id="${i.id}" aria-label="${escapeHtml(i.name)}">
      <img src="${i.art}" alt="" draggable="false">
    </button>`).join("");

  // Size hangers so the whole rail fits, leaving room for the magnified ones.
  const rail = $("#hangers");
  const room = rail.clientWidth || 1000;
  const w = Math.max(64, Math.min(150, room / (onRail.length * 0.64 + 1.4)));
  rail.style.setProperty("--w", `${Math.round(w)}px`);

  const n = items.length;
  $("#count").textContent = n ? `${n} ${n === 1 ? "piece" : "pieces"}` : "";
  $("#empty").hidden = n > 0;
  $("#rack").style.visibility = n ? "visible" : "hidden";
  lastAdded = null;

  requestAnimationFrame(() => { railDock.measure(); shelfDock.measure(); showCaption(null); });
}

async function load() {
  items = await api("/api/items");
  render();
  loadBelow();
}

let resizeTimer = 0;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(render, 150);
});

// ---- add a piece --------------------------------------------------------------
const sheet = $("#sheet");
const form = $("#add-form");

function option(value, label, selected = false) {
  return `<option value="${value}"${selected ? " selected" : ""}>${label}</option>`;
}

function fillSelects() {
  $("#f-category").innerHTML = config.categories.map((c) => option(c, CATEGORY_LABEL[c])).join("");
  $("#f-warmth").innerHTML = config.warmth.map((w) => option(w, w[0].toUpperCase() + w.slice(1), w === "medium")).join("");
  $("#f-color1").innerHTML = config.colors.map((c) => option(c, c[0].toUpperCase() + c.slice(1), c === "white")).join("");
  $("#f-color2").innerHTML = option("", "None") + config.colors.map((c) => option(c, c[0].toUpperCase() + c.slice(1))).join("");
  $("#f-formality").innerHTML = Object.entries(config.formality)
    .map(([k, v]) => option(k, v, k === "2")).join("");
}

function setFields(item) {
  $("#f-name").value = item.name || "";
  $("#f-category").value = item.category;
  $("#f-warmth").value = item.warmth;
  $("#f-color1").value = item.colors[0] || "white";
  $("#f-color2").value = item.colors[1] || "";
  $("#f-formality").value = String(item.formality);
}

function openSheet() {
  form.reset();
  fillSelects();
  $("#preview").hidden = true;
  $("#drop-text").textContent = "Choose a photo, one piece, laid flat or on a hanger";
  $("#tag-note").textContent = config.tagging
    ? "Wardro fills in the details from the photo for you to check"
    : config.classifier
      ? "Wardro guesses the category from the photo, offline. Fill in the rest. Add GEMINI_API_KEY to .env to tag colours and more"
      : "Photo tagging is off, so fill in the details yourself. Add GEMINI_API_KEY to .env to turn it on";
  $("#save-note").textContent = "";
  sheet.showModal();
}

$("#add-open").addEventListener("click", openSheet);
$("#add-empty").addEventListener("click", openSheet);
$("#add-close").addEventListener("click", () => sheet.close());

$("#photo").addEventListener("change", async () => {
  const file = $("#photo").files[0];
  if (!file) return;
  const preview = $("#preview");
  preview.src = URL.createObjectURL(file);
  preview.hidden = false;
  $("#drop-text").textContent = file.name;

  if (!config.tagging && !config.classifier) return;
  $("#tag-note").textContent = "Looking at the photo";
  const body = new FormData();
  body.append("photo", file);
  try {
    if (!config.tagging) {
      const guess = await api("/api/classify", { method: "POST", body });
      $("#f-category").value = guess.category;
      $("#tag-note").textContent = `Looks like a ${guess.category} (${Math.round(guess.confidence * 100)}% sure). Check it and fill in the rest`;
      return;
    }
    setFields(await api("/api/tag", { method: "POST", body }));
    $("#tag-note").textContent = "Filled in from the photo. Check it, then hang it up";
  } catch (err) {
    $("#tag-note").textContent = `${err.message}. Fill in the details yourself`;
  }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const save = $("#save");
  const file = $("#photo").files[0];
  const body = new FormData();
  body.append("name", $("#f-name").value);
  body.append("category", $("#f-category").value);
  body.append("warmth", $("#f-warmth").value);
  body.append("formality", $("#f-formality").value);
  body.append("colors", [$("#f-color1").value, $("#f-color2").value].filter(Boolean).join(","));
  if (file) body.append("photo", file);

  save.disabled = true;
  save.textContent = file && config.cutouts ? "Cutting it out" : "Hanging it up";
  if (file && config.cutouts && !localStorage.getItem("wardro-cutout-ready")) {
    $("#save-note").textContent = "The first photo takes a minute while the cutout model downloads (about 170 MB)";
  }
  try {
    const item = await api("/api/items", { method: "POST", body });
    if (file) localStorage.setItem("wardro-cutout-ready", "1");
    lastAdded = item.id;
    sheet.close();
    await load();
  } catch (err) {
    $("#save-note").textContent = err.message;
  } finally {
    save.disabled = false;
    save.textContent = "Hang it up";
  }
});

$("#sample").addEventListener("click", async () => {
  items = await api("/api/sample", { method: "POST" });
  render();
  loadBelow();
});

function slug(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

// ---- pick a piece up ------------------------------------------------------------
const panel = $("#picked");
const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";
const LAY_ORDER = ["outerwear", "top", "dress", "bottom", "shoes"];
let picked = null;          // { item, el }
let view = { occasion: null, weather: "Mild" };

function pieceArt(el) {
  return el.classList.contains("shoe") ? el.querySelector("img") : el.querySelector(".swing");
}

// A copy of the piece that flies between the rack and the panel.
function flyer(item, el, rect) {
  const isShoe = el.classList.contains("shoe");
  const clone = document.createElement("div");
  clone.className = isShoe ? "lifted shoe-clone" : `lifted hang${item.has_cutout ? " is-photo" : ""}`;
  clone.dataset.cat = item.category;
  if (!isShoe) {
    const cs = getComputedStyle(el);
    clone.style.setProperty("--w", cs.getPropertyValue("--w"));
    clone.style.setProperty("--s", cs.getPropertyValue("--s") || 1);
  }
  clone.innerHTML = isShoe ? `<img src="${item.art}" alt="">` : el.querySelector(".swing").outerHTML;
  Object.assign(clone.style, { left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px` });
  // Freeze every image at its on-screen size so the copy scales as one piece.
  const srcImgs = [...el.querySelectorAll("img, svg")];
  [...clone.querySelectorAll("img, svg")].forEach((node, i) => {
    const src = srcImgs[i];
    if (!src) return;
    const r = src.getBoundingClientRect();
    const cs = getComputedStyle(src);
    Object.assign(node.style, { width: `${r.width}px`, height: `${r.height}px`, marginTop: cs.marginTop, maxHeight: "none" });
  });
  clone.querySelector(".swing")?.style.setProperty("animation", "none");
  document.body.append(clone);
  return clone;
}

function sentence(reasons) {
  return reasons.map((r) => r[0].toUpperCase() + r.slice(1)).join(". ");
}

function seg(container, options, current, onPick) {
  container.innerHTML = options.map((o) =>
    `<button type="button" role="radio" aria-checked="${o === current}" data-v="${o}">${o}</button>`).join("");
  container.onclick = (e) => {
    const b = e.target.closest("button");
    if (b && b.dataset.v !== current) onPick(b.dataset.v);
  };
}

function layPiece(i, pickedId) {
  return `<img src="${i.art}" alt="${escapeHtml(i.name)}" data-cat="${i.category}"
    class="${i.has_cutout ? "photo" : ""}${i.id === pickedId ? " is-picked" : ""}" draggable="false">`;
}

function looksHTML(outfits, pickedId = null) {
  return outfits.map((o, k) => {
    const pieces = [...o.items].sort((a, b) => LAY_ORDER.indexOf(a.category) - LAY_ORDER.indexOf(b.category));
    const ids = o.items.map((i) => i.id).join(",");
    return `
      <article class="look">
        <div class="look-top"><span>${k === 0 ? "Best match" : `Outfit ${k + 1}`}</span><span class="match">${o.match}% match</span></div>
        <div class="lay">${pieces.map((i) => layPiece(i, pickedId)).join("")}</div>
        <p class="look-why">${escapeHtml(sentence(o.reasons))}</p>
        <p class="look-names">${pieces.map((i) => escapeHtml(i.name)).join(" · ")}</p>
        <button class="btn" type="button" data-wear="${ids}">Wear this today</button>
      </article>`;
  }).join("");
}

function buyCard(s, pieceName = null) {
  const plural = s.category === "bottom" || s.category === "shoes";   // trousers, loafers
  const lower = s.name.toLowerCase();
  const name = `<b>${escapeHtml(pieceName && plural ? lower[0].toUpperCase() + lower.slice(1) : lower)}</b>`;
  const text = pieceName
    ? `${plural ? "" : "A "}${name} ${plural ? "give" : "gives"} your ${escapeHtml(pieceName.toLowerCase())} ${s.new_outfits} more outfits, from ${s.before} to ${s.before + s.new_outfits}`
    : `Adding ${name} takes you from ${s.before} to ${s.before + s.new_outfits} good outfits`;
  return `
    <article class="buy">
      <div class="buy-art"><img src="${s.art}" alt="" draggable="false"></div>
      <div>
        <div class="big">+${s.new_outfits}<small>${pieceName ? "outfits" : "new outfits"}</small></div>
        <p>${text}</p>
      </div>
    </article>`;
}

async function loadPieceBuy(item) {
  const box = $("#piece-buy");
  box.hidden = true;
  const data = await api(`/api/items/${item.id}/buy`);
  if (!picked || picked.item.id !== item.id || !data.suggestions.length) return;
  $("#piece-buy-for").textContent = `for ${data.for}`;
  $("#piece-buys").innerHTML = data.suggestions.map((s) => buyCard(s, item.name)).join("");
  box.hidden = false;
}

async function loadLooks() {
  const { item } = picked;
  const looks = $("#looks");
  looks.classList.add("is-loading");
  const q = new URLSearchParams({ weather: view.weather });
  if (view.occasion) q.set("occasion", view.occasion);
  const data = await api(`/api/items/${item.id}/outfits?${q}`);
  if (!picked || picked.item.id !== item.id) return;
  view.occasion = data.occasion;
  seg($("#occasion"), config.occasions, data.occasion, (v) => { view.occasion = v; loadLooks(); });
  seg($("#weather"), config.weather, data.weather, (v) => { view.weather = v; loadLooks(); });

  const n = data.outfits.length;
  $("#looks-count").textContent = n ? `${n} ${n === 1 ? "outfit" : "outfits"}, best first` : "";
  looks.classList.remove("is-loading");
  if (!n) {
    looks.innerHTML = `<p class="none">${escapeHtml(data.note)}</p>`;
    return;
  }
  looks.innerHTML = looksHTML(data.outfits, item.id);
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-wear]");
  if (!b || b.disabled) return;
  b.disabled = true;
  try {
    await api("/api/wear", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item_ids: b.dataset.wear.split(",") }),
    });
    b.textContent = "Logged for today";
    b.classList.add("done");
    loadStats();
  } catch (err) {
    b.disabled = false;
    b.textContent = err.message;
  }
});

function fillPanel(item, isShoe) {
  $("#spot").innerHTML = isShoe
    ? `<div class="shoe" data-cat="${item.category}"><img src="${item.art}" alt="" draggable="false"></div>`
    : `<div class="hang${item.has_cutout ? " is-photo" : ""}" data-cat="${item.category}">
         <span class="swing">${HANGER}<img class="garment" src="${item.art}" alt="" draggable="false"></span></div>`;
  $(".hook-bar").hidden = isShoe;
  $("#picked-meta").innerHTML = `<b>${escapeHtml(item.name)}</b>
    <span class="row">${careTag(item)}${dots(item)}</span>`;
  $("#looks-title").textContent = `Outfits with your ${item.name.toLowerCase()}`;
  $("#looks").innerHTML = "";
  $("#looks-count").textContent = "";
}

const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

async function pickUp(el, { focus = true } = {}) {
  if (picked) return;
  const item = items.find((i) => i.id === el.dataset.id);
  if (!item) return;
  const isShoe = el.classList.contains("shoe");
  picked = { item, el };
  view = { occasion: null, weather: view.weather };
  history.replaceState(null, "", `#piece=${slug(item.name)}`);

  const from = pieceArt(el).getBoundingClientRect();
  const clone = flyer(item, el, from);
  el.classList.add("is-gone");

  fillPanel(item, isShoe);
  panel.hidden = false;
  const target = pieceArt($("#spot").firstElementChild);
  target.style.visibility = "hidden";
  const to = target.getBoundingClientRect();
  const kx = to.width / from.width, ky = to.height / from.height;

  loadLooks();
  loadPieceBuy(item);
  if (!reducedMotion()) {
    panel.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 380, delay: 120, easing: EASE, fill: "backwards" });
    await clone.animate([
    { transform: "none" },
    { transform: "translate(0, -32px) scale(1.04)", offset: 0.25 },
    { transform: `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${kx}, ${ky})` },
    ], { duration: 720, easing: EASE, fill: "forwards" }).finished;
  }

  target.style.visibility = "";
  $("#spot").firstElementChild.classList.add("arrived");
  clone.remove();
  if (focus) $("#put-back").focus({ preventScroll: true });
}

async function putBack({ animate = true } = {}) {
  if (!picked) return;
  const { item, el } = picked;
  const source = pieceArt($("#spot").firstElementChild);

  if (animate && !reducedMotion() && document.body.contains(el)) {
    railDock.reset(); shelfDock.reset();
    el.style.transition = "none";
    const to = pieceArt(el).getBoundingClientRect();
    el.style.transition = "";
    const from = source.getBoundingClientRect();
    const clone = flyer(item, el, to);
    const kx = from.width / to.width, ky = from.height / to.height;
    source.style.visibility = "hidden";
    panel.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 320, easing: EASE, fill: "forwards" })
      .finished.then(() => { panel.hidden = true; panel.getAnimations().forEach((a) => a.cancel()); });
    await clone.animate([
      { transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${kx}, ${ky})` },
      { transform: "translate(0, -32px) scale(1.04)", offset: 0.75 },
      { transform: "none" },
    ], { duration: 680, easing: EASE, fill: "forwards" }).finished;
    clone.remove();
    el.classList.remove("is-gone");
    if (el.classList.contains("hang")) {
      el.classList.remove("settle"); void el.offsetWidth; el.classList.add("settle");
    }
    el.focus({ preventScroll: true });
  } else {
    panel.hidden = true;
    el.classList.remove("is-gone");
  }
  picked = null;
  history.replaceState(null, "", location.pathname);
}

for (const row of [$("#hangers"), $("#shelf")]) {
  row.addEventListener("click", (e) => {
    const el = e.target.closest(".hang, .shoe");
    if (el) pickUp(el);
  });
}
$("#put-back").addEventListener("click", () => putBack());
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && picked && !$("#sheet").open) putBack();
});

$("#remove").addEventListener("click", async () => {
  const { item } = picked;
  if (!confirm(`Remove ${item.name} from your wardrobe? Its photo is deleted too`)) return;
  await api(`/api/items/${item.id}`, { method: "DELETE" });
  await putBack({ animate: false });
  await load();
});

// ---- below the rack ----------------------------------------------------------------
let today = { occasion: "Casual", weather: "Mild" };

async function loadToday() {
  const data = await api(`/api/outfits?${new URLSearchParams(today)}`);
  seg($("#today-occasion"), config.occasions, data.occasion, (v) => { today.occasion = v; loadToday(); });
  seg($("#today-weather"), config.weather, data.weather, (v) => { today.weather = v; loadToday(); });
  $("#today-looks").innerHTML = data.outfits.length
    ? looksHTML(data.outfits)
    : `<p class="none">No good outfits for this occasion and weather yet. Buy next shows what would help</p>`;
}

async function loadBuy() {
  const data = await api("/api/buy");
  $("#buy-for").textContent = `for ${data.for}`;
  $("#buys").innerHTML = data.suggestions.length
    ? data.suggestions.map((s) => buyCard(s)).join("")
    : `<p class="none">${items.length < 3 ? "Add a few more pieces first" : "Your basics are covered. Nothing on the list adds many new outfits"}</p>`;
}

async function loadStats() {
  const d = await api("/api/stats");
  $("#stats").innerHTML = [
    ["Pieces", d.pieces],
    ["Worn in the last 30 days", `${d.worn_30_pct}%`],
    ["Good outfits you can make", d.good_outfits.toLocaleString()],
  ].map(([k, v]) => `<div class="stat"><span>${k}</span><b>${v}</b></div>`).join("");
  const tags = (names) => `<div class="tags">${names.map((n) => `<span class="tag">${escapeHtml(n)}</span>`).join("")}</div>`;
  if (!d.tracking) {
    $("#worn").innerHTML = "<p>Press Wear this today on an outfit and Wardro starts tracking what you actually wear</p>";
    return;
  }
  $("#worn").innerHTML =
    (d.most_worn.length ? `<div><h3>Most worn, last 30 days</h3>${tags(d.most_worn)}</div>` : "") +
    (d.never_worn.length ? `<div><h3>Never worn</h3>${tags(d.never_worn)}</div>` : "");
}

function loadBelow() {
  $("#below").hidden = items.length === 0;
  if (!items.length) return;
  loadToday(); loadBuy(); loadStats();
}

function fillCheck() {
  const cap = (w) => w[0].toUpperCase() + w.slice(1);
  $("#c-category").innerHTML = config.categories.map((c) => option(c, CATEGORY_LABEL[c])).join("");
  $("#c-color").innerHTML = config.colors.map((c) => option(c, cap(c))).join("");
  $("#c-formality").innerHTML = Object.entries(config.formality).map(([k, v]) => option(k, v, k === "2")).join("");
  $("#c-warmth").innerHTML = config.warmth.map((w) => option(w, cap(w), w === "medium")).join("");
}

$("#check").addEventListener("submit", async (e) => {
  e.preventDefault();
  const out = $("#check-result");
  try {
    const v = await api("/api/check", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        category: $("#c-category").value, colors: [$("#c-color").value],
        formality: Number($("#c-formality").value), warmth: $("#c-warmth").value,
      }),
    });
    const good = v.label === "Worth buying";
    out.innerHTML = `
      <img src="${v.art}" alt="">
      <div>
        <div class="verdict${good ? " good" : ""}">${v.label}</div>
        <div class="big">+${v.gain}<small>new outfits</small></div>
        <p>${escapeHtml(v.advice)}. It takes you from ${v.before} to ${v.after} good outfits for ${v.for}</p>
      </div>`;
  } catch (err) {
    out.textContent = err.message;
  }
});

// ---- start --------------------------------------------------------------------
config = await api("/api/config");
fillCheck();
await load();

// A link like /#piece=maroon-shirt opens that piece already picked up.
function openFromHash() {
  const want = decodeURIComponent(location.hash.match(/^#piece=(.+)$/)?.[1] || "");
  if (!want) return;
  const item = items.find((i) => slug(i.name) === want || i.id === want);
  const el = item && document.querySelector(`[data-id="${item.id}"]`);
  if (el) requestAnimationFrame(() => pickUp(el, { focus: false }));
}
openFromHash();
