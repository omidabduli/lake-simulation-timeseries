import { daysBelow, hill, oxygen } from "./model.js";

const demo = await fetch("demo.json").then((response) => response.json());
const DAYS = demo.forecast.length;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const STARTS = MONTHS.map((_, m) => (Date.UTC(demo.year, m, 1) - Date.UTC(demo.year, 0, 1)) / 864e5);
const LIMITS = { Water_Temperature_C: [0, 30], Chlorophyll_a_ug_L: [0, 40], Wind_Speed_m_s: [0, 9] };
const REACH = { Water_Temperature_C: 5, Chlorophyll_a_ug_L: 10, Wind_Speed_m_s: 2 }; // of the "whole year" slider
const NAMES = { Water_Temperature_C: "Water temperature", Chlorophyll_a_ug_L: "Algae", Wind_Speed_m_s: "Wind" };
const $ = (id) => document.getElementById(id);
const smooth = (values) => values.map((_, i) => {
  const part = values.slice(Math.max(0, i - 3), i + 4);
  return part.reduce((a, b) => a + b) / part.length;
});

const zero = () => Object.fromEntries(Object.keys(demo.drivers).map((name) => [name, new Array(DAYS).fill(0)]));
let changes = zero();
let whole = Object.fromEntries(Object.keys(demo.drivers).map((name) => [name, 0]));
let active = "Water_Temperature_C";
let touched = false;
let animation = 0;

/** What is really added each day: the pulled shape plus the slider, kept within possible values. */
function actual(name) {
  const [low, high] = LIMITS[name];
  return demo.drivers[name].values.map((value, day) =>
    Math.min(high, Math.max(low, value + changes[name][day] + whole[name])) - value);
}

// ---- drawing ----------------------------------------------------------------
function frame(svg, height, low, high, ticks) {
  const width = svg.clientWidth, left = 30;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.style.height = `${height}px`;
  const x = (day) => left + (day / (DAYS - 1)) * (width - left - 4);
  const y = (value) => height - 24 - ((value - low) / (high - low)) * (height - 38);
  const grid = ticks.map((t) => `<line class="grid" x1="${left}" x2="${width}" y1="${y(t)}" y2="${y(t)}"/><text x="0" y="${y(t) + 4}">${t}</text>`).join("");
  const months = STARTS.map((day, m) => (width > 560 || m % 2 === 0 ? `<text x="${x(day)}" y="${height - 4}">${MONTHS[m]}</text>` : "")).join("");
  return { x, y, width, low, high, base: grid + months };
}
const path = (values, { x, y }) => values.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");

let upper; // scales of the driver panel, needed while pulling
const held = { on: false };

function drawDriver() {
  const { values, unit, highest, lowest } = demo.drivers[active];
  const change = actual(active), now = values.map((v, i) => v + change[i]);
  const [low, high] = LIMITS[active], step = high / (active === "Wind_Speed_m_s" ? 3 : active === "Water_Temperature_C" ? 3 : 4);
  const small = innerWidth < 600;
  upper = frame($("driver"), small ? 190 : 230, low, high, Array.from({ length: Math.round(high / step) + 1 }, (_, k) => k * step));
  const line = smooth(now), grip = held.on ? held.day : 205;
  const pulled = change.some((c) => Math.abs(c) > 0.01);
  $("driver").innerHTML = `${upper.base}
    <line class="edge" x1="30" x2="${upper.width}" y1="${upper.y(highest)}" y2="${upper.y(highest)}"/>
    <text x="34" y="${upper.y(highest) - 7}">highest ever measured</text>
    <path class="line" d="${path(smooth(values), upper)}" stroke="#191919" stroke-width="1.5"/>
    <path class="line" d="${path(line, upper)}" stroke="#c4481c" stroke-width="3"/>
    <circle class="grip" cx="${upper.x(grip)}" cy="${upper.y(line[grip])}" r="8"/>
    ${touched ? "" : `<text class="hint" x="${upper.x(grip)}" y="${upper.y(line[grip]) - 20}" text-anchor="middle">Pull me</text>`}
    <path class="pull${held.on ? " held" : ""}" d="${path(line, upper)}"/>`;
  $("driver-name").textContent = demo.drivers[active].label;
  $("driver-note").textContent = `${unit}${pulled ? "" : `, as measured in ${demo.year}`}`;
  return { lowest, highest };
}

function drawOxygen() {
  const all = Object.fromEntries(Object.keys(demo.drivers).map((name) => [name, actual(name)]));
  const now = oxygen(demo, all), before = demo.forecast;
  const beyond = now.map((_, day) => Object.entries(all).some(([name, change]) => {
    const { values, highest, lowest } = demo.drivers[name], v = values[day] + change[day];
    return v > highest || v < lowest;
  }));
  const plot = frame($("oxygen"), innerWidth < 600 ? 260 : 330, 5, 14, [6, 8, 10, 12, 14]);
  const a = smooth(before), b = smooth(now), limit = Number($("limit").value) || 8;
  const past = Object.values(demo.past).map((v) => `<path class="line" d="${path(v.slice(0, DAYS), plot)}" stroke="#cbc6b8" stroke-width="1"/>`).join("");
  const area = `${path(a, plot)}${b.map((_, i) => { const d = DAYS - 1 - i; return `L${plot.x(d).toFixed(1)} ${plot.y(b[d]).toFixed(1)}`; }).join("")}Z`;
  // Solid where the drivers stay within the measured range, dotted beyond it.
  let solid = "", dotted = "", last = null;
  b.forEach((v, i) => {
    const point = `${plot.x(i).toFixed(1)} ${plot.y(v).toFixed(1)}`, out = beyond[i];
    const start = out !== last && i ? `M${plot.x(i - 1).toFixed(1)} ${plot.y(b[i - 1]).toFixed(1)}L${point}` : `${i ? "L" : "M"}${point}`;
    if (out) dotted += start; else solid += start;
    last = out;
  });
  $("oxygen").innerHTML = `${plot.base}${past}
    <path d="${area}" fill="#1648d8" fill-opacity="0.16"/>
    <line class="edge" x1="30" x2="${plot.width}" y1="${plot.y(limit)}" y2="${plot.y(limit)}"/>
    <path class="line" d="${path(a, plot)}" stroke="#191919" stroke-width="1.5"/>
    <path class="line" d="${solid}" stroke="#1648d8" stroke-width="3"/>
    <path class="line" d="${dotted}" stroke="#1648d8" stroke-width="3" stroke-dasharray="0.1 6"/>`;
  $("k-beyond").hidden = !beyond.includes(true);

  const mean = (v) => v.reduce((s, t) => s + t) / v.length, error = demo.test.rmse;
  const days = (v) => Math.round(daysBelow(v, limit, error));
  $("n-low").textContent = Math.min(...b).toFixed(1);
  $("n-low-old").textContent = `mg/L. ${Math.min(...a).toFixed(1)} without your change`;
  $("n-mean").textContent = mean(now).toFixed(1);
  $("n-mean-old").textContent = `mg/L. ${mean(before).toFixed(1)} without your change`;
  $("n-days").textContent = days(now);
  $("n-days-old").textContent = `${days(before)} without your change`;
}

function draw() {
  drawDriver();
  drawOxygen();
  const { unit } = demo.drivers[active], reach = REACH[active], slider = $("whole");
  slider.min = -reach; slider.max = reach; slider.value = whole[active];
  $("whole-value").textContent = `${whole[active] >= 0 ? "+" : "−"}${Math.abs(whole[active]).toFixed(1)} ${unit}`;
  for (const button of $("drivers").children) button.setAttribute("aria-pressed", String(button.dataset.driver === active));
}

// ---- controls ---------------------------------------------------------------
for (const name of Object.keys(demo.drivers)) {
  const button = Object.assign(document.createElement("button"), { type: "button", textContent: NAMES[name] });
  button.dataset.driver = name;
  button.addEventListener("click", () => { active = name; draw(); });
  $("drivers").append(button);
}

/** Glide to a new state, or jump there when the visitor prefers less motion. */
function glide(nextChanges, nextWhole) {
  cancelAnimationFrame(animation);
  const fromChanges = changes, fromWhole = whole, begin = performance.now();
  const length = matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : 900;
  const tick = (time) => {
    const t = Math.min(1, Math.max(0, (time - begin) / length)), e = 1 - (1 - t) ** 3;
    const mix = (a, b) => a + (b - a) * e;
    changes = Object.fromEntries(Object.keys(fromChanges).map((n) => [n, fromChanges[n].map((v, i) => mix(v, nextChanges[n][i]))]));
    whole = Object.fromEntries(Object.keys(fromWhole).map((n) => [n, mix(fromWhole[n], nextWhole[n])]));
    draw();
    if (t < 1) animation = requestAnimationFrame(tick);
  };
  animation = requestAnimationFrame(tick);
}

function preset(kind) {
  const next = zero(), level = Object.fromEntries(Object.keys(whole).map((n) => [n, 0]));
  if (kind === "summer") { active = "Water_Temperature_C"; next[active] = hill(DAYS, 205, 45).map((v) => 5 * v); }
  if (kind === "year") { active = "Water_Temperature_C"; level[active] = 3; }
  if (kind === "bloom") { active = "Chlorophyll_a_ug_L"; next[active] = hill(DAYS, 225, 30).map((v) => 15 * v); }
  glide(next, level);
}
document.querySelectorAll("[data-preset]").forEach((button) =>
  button.addEventListener("click", () => { touched = true; preset(button.dataset.preset); }));

$("whole").addEventListener("input", (event) => {
  cancelAnimationFrame(animation);
  touched = true;
  whole[active] = Number(event.target.value);
  draw();
});
$("limit").addEventListener("input", drawOxygen);

const svg = $("driver");
const point = (event) => {
  const box = svg.getBoundingClientRect();
  return { day: Math.round(((event.clientX - box.left - 30) / (box.width - 34)) * (DAYS - 1)), y: event.clientY };
};
svg.addEventListener("pointerdown", (event) => {
  if (!event.target.classList.contains("pull")) return;
  event.preventDefault();
  cancelAnimationFrame(animation);
  svg.setPointerCapture(event.pointerId);
  const { day, y } = point(event);
  Object.assign(held, { on: true, day: Math.min(DAYS - 1, Math.max(0, day)), y, start: changes[active].slice(), shape: hill(DAYS, day, 24) });
  touched = true;
  draw();
});
svg.addEventListener("pointermove", (event) => {
  if (!held.on) return;
  const perPixel = 1 / (upper.y(0) - upper.y(1)), amount = (held.y - event.clientY) * perPixel;
  changes[active] = held.start.map((v, i) => v + amount * held.shape[i]);
  draw();
});
for (const type of ["pointerup", "pointercancel"]) svg.addEventListener(type, () => { if (held.on) { held.on = false; draw(); } });

// ---- the rest of the page ---------------------------------------------------
const worst = Math.max(...Object.values(demo.race)), best = Math.min(...Object.values(demo.race));
$("race").innerHTML = Object.entries(demo.race).map(([name, error]) =>
  `<div class="bar${error === best ? " won" : ""}"><span>${name}</span><i style="width:${(error / worst) * 100}%"></i><span>${error.toFixed(3)}</span></div>`).join("");
const { test } = demo;
$("trust").textContent = `The last ${test.days} days were hidden from the model until the end. Its forecast was off by ${test.mae.toFixed(2)} mg/L on an average day, ` +
  `an error ${Math.round(test.skill * 100)}% smaller than knowing only the season. The range built to hold ${test.level * 100}% of the days held ${Math.round(test.inside * 100)}%.`;

draw();
new ResizeObserver(draw).observe(document.querySelector(".lab"));
setTimeout(() => { if (!touched) preset("summer"); }, 700);
