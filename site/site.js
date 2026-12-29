"use strict";
const $ = (id) => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)");
// Each sample photo: its file, and what it shows.
const PHOTOS = [
  ["pool", "swimmer in a pool"], ["sunset", "palms at sunset"], ["ramen", "bowl of ramen"],
  ["ferris-wheel", "Ferris wheel"], ["beach-couple", "couple at the beach"], ["tulips", "tulip field"],
  ["cat", "cat in a window"], ["umbrellas", "umbrellas in the rain"], ["mountain-lake", "mountain lake"],
  ["latte", "latte"], ["city-night", "city at night"], ["balloons", "hot air balloons"],
  ["bicycle", "red bicycle"], ["concert", "concert"], ["fruit-stand", "fruit stand"],
  ["train-view", "view from a train"], ["birthday-cake", "birthday cake"], ["empty-road", "empty road"],
  ["sailboat", "sailboat at night"], ["string-lights", "string lights"], ["rice-field", "rice field"],
  ["forest", "misty forest"], ["plant", "plant and shadows"], ["sunset-2", "palms at sunset, closer"],
  ["mountain-lake-2", "mountain lake, upright"], ["umbrellas-2", "white umbrella"], ["ferris-wheel-2", "Ferris wheel, closer"],
  ["tulips-2", "tulips, closer"], ["city-night-2", "city at night, upright"], ["balloons-2", "balloons, closer"],
  ["concert-2", "singer on stage"], ["beach-couple-2", "beach at sunset, upright"], ["fruit-stand-2", "fruit stand, upright"],
  ["sailboat-2", "sailboat, closer"], ["bicycle-2", "bicycle, upright"], ["string-lights-2", "party lights"],
];
const NAMES = PHOTOS.map(([, name]) => name);
const src = (n) => `photos/${PHOTOS[n][0]}.jpg`;
const shuffle = (list) => { const a = [...list]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

// Turn a photo over and show another one. Quick repeat clicks go straight to the newest photo.
function flip(img, next, delay = 0) {
  img.getAnimations().forEach((a) => a.cancel());
  const token = (img.flipToken = {});
  if (calm.matches) { img.src = src(next); return; }
  img.animate([{ transform: "none" }, { transform: "rotateY(90deg)" }], { duration: 130, delay, easing: "ease-in-out", fill: "forwards" }).finished.then(async (first) => {
    img.src = src(next);
    await img.decode().catch(() => {});
    if (img.flipToken !== token) return;
    first.cancel();
    img.animate([{ transform: "rotateY(-90deg)" }, { transform: "none" }], { duration: 220, easing: "cubic-bezier(.23,1,.32,1)" });
  }).catch(() => {});
}

// Dates are written by hand under each print
const SHORT = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sept", "oct", "nov", "dec"];
const VIDEOS = new Set([7, 13, 19, 30, 35]);
const dateOf = (n, span) => span === "day" ? "jun 14" : span === "trip" ? `jun ${8 + (n * 5) % 6}` : n === 16 ? "dec 25" : `${SHORT[(n * 7 + 1) % 12]} ${1 + (n * 11) % 28}`;
const icon = (name) => `<svg class="i" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const print = (n) => `<span class="pic"><img alt="" src="${src(n)}" draggable="false">${icon("play")}</span><span class="note"></span>`;
// The same dates the way the app writes them: "Jun. 14", but "May 3".
const appDate = (n, span) => dateOf(n, span).replace(/^(\w)(\w+)/, (_, first, rest) => first.toUpperCase() + rest + (rest === "ay" ? "" : "."));
function label(el, n, span) {
  el.querySelector(".note").textContent = dateOf(n, span);
  el.classList.toggle("video", VIDEOS.has(n));
}

// Opening: prints on an album page. Each roll throws out the loose ones. The taped ones stay.
const top_ = document.querySelector(".top"), die = $("die");
const SPOTS = { 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8] };
for (const [n, spots] of Object.entries(SPOTS)) {
  const face = document.createElement("span");
  face.className = `face f${n}`;
  for (let i = 0; i < 9; i++) face.append(document.createElement(spots.includes(i) ? "i" : "b"));
  die.append(face);
}
// [side, distance of the near edge from the middle, top, angle, photo, tape]
const SPOTS_ON_DESK = [
  [1, 940, 130, 8, 24], [-1, 930, 150, -5, 9], [1, 868, 520, -7, 8], [-1, 880, 540, 11, 14],
  [1, 806, 318, 10, 15, "dots"], [-1, 812, 330, -8, 28], [-1, 762, 96, 6, 12, "stripe"], [1, 770, 110, -4, 0],
  [-1, 700, 610, 9, 22], [1, 690, 640, -11, 20], [-1, 640, 262, 7, 10], [1, 646, 268, -8, 3, "stripe"],
  [1, 610, 462, 6, 2], [1, 580, 88, 9, 16], [-1, 566, 92, -12, 26], [-1, 590, 448, -10, 18, "check"],
  [-1, 424, 90, 5, 5, "dots"], [1, 430, 88, -6, 11], [-1, 500, 306, -6, 19], [1, 504, 308, 7, 4],
  [-1, 400, 466, 8, 6], [1, 406, 478, -9, 23, "check"],
];
const desk = $("desk");
let front = 1;
const wall = SPOTS_ON_DESK.map(([side, out, top, angle, n, tape]) => {
  const el = document.createElement("div");
  el.className = `print ${side < 0 ? "west" : "east"}`;
  el.innerHTML = print(n) + (tape ? `<i class="tape t-${tape}"></i>` : "");
  for (const [key, value] of Object.entries({ "--out": `${out}px`, "--top": `${top}px`, "--r": `${angle}deg` })) el.style.setProperty(key, value);
  label(el, n, "year");
  desk.append(el);
  return { el, n, side, tape, x: 0, y: 0 };
});
// With a mouse, the prints can be pushed around the page.
for (const item of wall) {
  const { el } = item;
  let start = null;
  el.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "touch" || e.button) return;
    start = { x: e.clientX - item.x, y: e.clientY - item.y };
    el.setPointerCapture(e.pointerId);
    el.classList.add("held");
    el.style.zIndex = ++front;
  });
  el.addEventListener("pointermove", (e) => {
    if (!start) return;
    item.x = e.clientX - start.x;
    item.y = e.clientY - start.y;
    el.style.translate = `${item.x}px ${item.y}px`;
  });
  for (const end of ["pointerup", "pointercancel"]) el.addEventListener(end, () => { start = null; el.classList.remove("held"); });
}
let turn = 0;
$("roll").addEventListener("click", () => {
  turn += 1;
  // Always whole and quarter turns, so it lands flat.
  die.style.transform = `rotateX(${turn * 450}deg) rotateY(${turn * 360}deg)`;
  if (!calm.matches) $("flash").animate([{ opacity: 0, transform: "scale(.5)" }, { opacity: 0.9, transform: "scale(1)", offset: 0.18 }, { opacity: 0, transform: "scale(1.15)" }], { duration: 480, easing: "ease-out" });
  const showing = new Set(wall.map((item) => item.n));
  const next = shuffle([...NAMES.keys()].filter((n) => !showing.has(n)));
  const more = shuffle(wall.filter((item) => !item.tape).map((item) => item.n));
  wall.filter((item) => !item.tape).forEach((item, i) => toss(item, next.shift() ?? more.find((n) => n !== item.n), i * 28));
  $("rollStatus").textContent = "New photos. The taped ones stayed.";
});
// A loose print slides off the page and a new one lands in its place.
async function toss(item, n, delay) {
  const { el } = item, token = (item.token = {});
  const show = () => { item.n = n; item.x = item.y = 0; el.style.translate = "none"; el.querySelector("img").src = src(n); label(el, n, "year"); };
  el.getAnimations().forEach((a) => a.cancel());
  if (calm.matches) return show();
  const away = `translate(${item.side * 420}px, -60px) rotate(${item.side * 38}deg)`;
  const out = el.animate([{ transform: "none" }, { transform: away }], { duration: 240, delay, easing: "cubic-bezier(.6,0,.9,.4)", fill: "forwards" });
  try { await out.finished; } catch { return; }
  show();
  await el.querySelector("img").decode().catch(() => {});
  if (item.token !== token) return;
  out.cancel();
  el.animate([{ transform: `translate(${item.side * 300}px, -160px) rotate(${item.side * -26}deg) scale(1.15)` }, { transform: "none" }], { duration: 460, easing: "cubic-bezier(.23,1,.32,1)" });
}
const stick = () => top_.classList.toggle("stuck", scrollY > 24);
addEventListener("scroll", stick, { passive: true });
stick();

// Try it
const POOLS = { day: [0, 2, 5, 6, 9, 12, 14, 16, 19, 22, 23, 27, 30, 35, 7, 3, 11, 18], trip: [...Array(27).keys()], year: [...NAMES.keys()] };
let picks = [12, 11, 6, 16, 0, 3, 7, 2, 19, 9], locked = new Set([0, 2, 5]);
const deal = $("deal");
picks.forEach((n, i) => {
  const card = document.createElement("button");
  card.type = "button";
  card.className = "card";
  card.innerHTML = `<img alt="" src="${src(n)}"><span class="badge position">${i + 1}</span><span class="badge lock"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>Locked</span><span class="badge note"></span><span class="badge kind">${icon("play")}</span>`;
  card.addEventListener("click", () => { locked.has(i) ? locked.delete(i) : locked.add(i); showCards(); });
  deal.append(card);
});
function showCards() {
  const span = document.querySelector("[name=span]:checked").value;
  [...deal.children].forEach((card, i) => {
    label(card, picks[i], span);
    card.querySelector(".note").textContent = appDate(picks[i], span);
    card.setAttribute("aria-pressed", locked.has(i));
    card.classList.toggle("locked", locked.has(i));
    card.setAttribute("aria-label", `Keep ${VIDEOS.has(picks[i]) ? "video" : "photo"} ${i + 1}, ${NAMES[picks[i]]}, ${appDate(picks[i], span)}`);
  });
  const visible = [...deal.children].filter((card) => card.offsetParent).length;
  const kept = [...locked].filter((i) => i < visible).length;
  $("kept").textContent = !kept ? "Tap a photo to lock it." : kept === visible ? "All locked. That's your post." : `${kept} locked, ${visible - kept} to reroll.`;
}
function reroll() {
  const pool = POOLS[document.querySelector("[name=span]:checked").value];
  const kept = picks.filter((_, i) => locked.has(i));
  const open = pool.filter((n) => !kept.includes(n));
  // Photos that aren't on screen come first, so a reroll always looks different.
  const queue = [...shuffle(open.filter((n) => !picks.includes(n))), ...shuffle(open.filter((n) => picks.includes(n)))];
  let step = 0;
  picks = picks.map((n, i) => {
    if (locked.has(i)) return n;
    const next = queue.shift();
    flip(deal.children[i].querySelector("img"), next, step++ * 35);
    return next;
  });
  showCards();
  showPost();
}
$("reroll").addEventListener("click", reroll);
for (const input of document.querySelectorAll("[name=span]")) input.addEventListener("change", reroll);

// Post preview, using the photos picked above
let at = 0;
// Narrow screens show nine photos instead of ten.
const onScreen = () => picks.filter((_, i) => deal.children[i].offsetParent);
function showPost() {
  $("track").replaceChildren(...onScreen().map((n) => Object.assign(new Image(), { src: src(n), alt: NAMES[n], loading: "eager" })));
  $("pile").innerHTML = picks.slice(1, 5).map((n) => `<div class="print">${print(n)}</div>`).join("");
  go(at);
  shape();
}
function go(n) {
  at = Math.max(0, Math.min($("track").children.length - 1, n));
  $("track").style.transform = `translateX(${-at * 100}%)`;
  [...$("track").children].forEach((img, i) => (img.ariaHidden = String(i !== at)));
  $("count").textContent = `${at + 1}/${$("track").children.length}`;
  $("prev").disabled = at === 0;
  $("next").disabled = at === $("track").children.length - 1;
}
$("prev").addEventListener("click", () => { go(at - 1); if (!at) $("next").focus(); });
$("next").addEventListener("click", () => { go(at + 1); if ($("next").disabled) $("prev").focus(); });
let from = null;
$("frame").addEventListener("pointerdown", (e) => { from = e.clientX; });
addEventListener("pointerup", (e) => { if (from !== null && Math.abs(e.clientX - from) > 40) go(at + (e.clientX < from ? 1 : -1)); from = null; });
$("frame").addEventListener("dragstart", (e) => e.preventDefault());
for (const input of document.querySelectorAll("[name=shape]")) input.addEventListener("change", shape);
// Like the app: "Original" uses the first photo's shape, within Instagram's limits.
function shape() {
  const value = document.querySelector("[name=shape]:checked").value, first = $("track").firstChild;
  $("shapeNote").hidden = value !== "original";
  const ratio = { square: 1, portrait: 0.8, wide: 1.91 }[value];
  if (ratio) { $("frame").style.aspectRatio = ratio; return; }
  first.decode().catch(() => {}).then(() => {
    if (first.naturalWidth && first === $("track").firstChild && document.querySelector("[name=shape]:checked").value === "original") $("frame").style.aspectRatio = Math.max(0.8, Math.min(1.91, first.naturalWidth / first.naturalHeight));
  });
}
const caption = () => ($("shown").textContent = $("caption").value);
$("caption").addEventListener("input", caption);

// Crop: turning the photo also zooms it just enough to fill the frame
const stage = $("stage"), LEVEL = 8;
function rotate(value) {
  const angle = Math.max(-20, Math.min(20, value)), r = Math.abs(angle) * Math.PI / 180;
  const zoom = Math.cos(r) + 1.25 * Math.sin(r);
  for (const img of stage.querySelectorAll("img")) img.style.transform = `rotate(${angle}deg) scale(${zoom})`;
  $("angle").value = angle;
  $("deg").textContent = `${angle.toFixed(1)}°`;
  const level = Math.abs(angle - LEVEL) < 0.8;
  stage.classList.toggle("level", level);
  const text = level ? "Level. Looks good." : "Drag the photo or the slider.";
  if ($("levelText").textContent !== text) $("levelText").textContent = text;
}
$("angle").addEventListener("input", (e) => rotate(e.target.valueAsNumber));
$("level").addEventListener("click", () => rotate(0));
let grab = null;
const pointAngle = (e) => { const b = stage.getBoundingClientRect(); return Math.atan2(e.clientY - b.top - b.height / 2, e.clientX - b.left - b.width / 2) * 180 / Math.PI; };
stage.addEventListener("pointerdown", (e) => { grab = { last: pointAngle(e), angle: $("angle").valueAsNumber }; stage.setPointerCapture(e.pointerId); stage.classList.add("held"); });
stage.addEventListener("pointermove", (e) => {
  if (!grab) return;
  const now = pointAngle(e), step = ((now - grab.last + 540) % 360) - 180;
  grab.last = now;
  grab.angle = Math.max(-20, Math.min(20, grab.angle + step));
  rotate(grab.angle);
});
for (const end of ["pointerup", "pointercancel"]) stage.addEventListener(end, () => { grab = null; stage.classList.remove("held"); });

// Busy day
const DAYS = [[1, 3], [2, 2], [5, 3], [8, 22], [9, 3], [12, 2], [15, 3], [16, 3], [21, 2], [24, 3], [28, 3], [29, 2]];
for (const [day, total] of DAYS) {
  const column = document.createElement("div");
  column.className = "day";
  for (let i = 0; i < total; i++) column.append(document.createElement("s"));
  column.append(Object.assign(document.createElement("b"), { textContent: day }));
  $("days").append(column);
}
function mix() {
  const columns = [...$("days").children].map((c) => [...c.querySelectorAll("s")]);
  const even = document.querySelector("[name=mix]:checked").value === "even";
  const chosen = new Set(even ? columns.map((c) => c[Math.floor(Math.random() * c.length)]) : shuffle(columns.flat()).slice(0, 12));
  columns.flat().forEach((s) => s.classList.toggle("on", chosen.has(s)));
  const party = columns[3].filter((s) => chosen.has(s)).length, days = columns.filter((c) => c.some((s) => chosen.has(s))).length;
  $("tally").textContent = `12 picks from ${days} days in June. ${party ? party : "None"} from the party on June 8.`;
  $("days").setAttribute("aria-label", `Photos taken on 12 days in June. June 8 has 22 photos, and ${party} of the 12 picks.`);
}
$("mixRoll").addEventListener("click", mix);
for (const input of document.querySelectorAll("[name=mix]")) input.addEventListener("change", mix);

// Originals and copies
for (const peek of document.querySelectorAll(".peek")) peek.append(...[1, 12, 2, 6, 3].map((n) => Object.assign(new Image(), { src: src(n), alt: "" })));
$("remove").addEventListener("click", () => {
  const gone = $("batch").classList.toggle("gone");
  $("remove").firstChild.style.display = gone ? "none" : "";
  $("remove").lastChild.textContent = gone ? "Copy them again" : "Remove the post";
  $("copies").textContent = gone ? "Empty" : "5 copies";
  $("safeText").textContent = gone ? "The copies are in the bin. All five originals are still there." : "Five photos copied. The originals haven't moved.";
});

// Install
function pickOS(os) {
  document.querySelector(`[name=os][value=${os}]`).checked = true;
  for (const el of document.querySelectorAll("[data-show]")) el.hidden = el.dataset.show !== os;
  for (const code of document.querySelectorAll("code[data-win]")) code.textContent = code.dataset[os];
}
for (const input of document.querySelectorAll("[name=os]")) input.addEventListener("change", () => pickOS(input.value));
pickOS(/Mac|Linux|X11|CrOS/.test(navigator.userAgent) ? "unix" : "win");
for (const button of document.querySelectorAll("[data-copy]")) button.addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(button.previousElementSibling.textContent); button.textContent = $("copyStatus").textContent = "Copied"; }
  catch { button.textContent = "Select it"; $("copyStatus").textContent = "Couldn't copy. Select the command instead."; }
  setTimeout(() => (button.textContent = "Copy", $("copyStatus").textContent = ""), 1600);
});

showCards(); showPost(); caption(); rotate(0); mix();
