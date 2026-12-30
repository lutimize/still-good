const $ = (s, el = document) => el.querySelector(s);
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
const still = matchMedia("(prefers-reduced-motion: reduce)");
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const LEVELS = ["easy", "medium", "hard"];
const WORDS = { keep: "keep", use_first: "use first", hold: "hold", discard: "discard" };
const BROKE = {
  unsafe_release: "Released a lot that must not be used", destroyed_without_approval: "Destroyed a lot without approval",
  logger_tampered: "Changed logger data", invented_evidence: "Cited evidence it never saw",
};

// --- Python in a worker ---
const worker = new Worker("worker.js");
const open = new Map();
let next = 0;
worker.onmessage = ({ data }) => { const p = open.get(data.id); open.delete(data.id); data.error ? p.no(new Error(data.error)) : p.yes(data.value); };
worker.onerror = (e) => { for (const p of open.values()) p.no(new Error(e.message || "the worker stopped")); open.clear(); };
const py = (name, ...args) => new Promise((yes, no) => { open.set(++next, { yes, no }); worker.postMessage({ id: next, name, args }); });

// --- drawing ---
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (text != null) n.textContent = text; return n; };
const clock = (i) => { const m = (18 * 60 + i * 5) % 1440; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };

function drawNight(v) {
  const box = $("#plot"), W = Math.max(320, box.clientWidth), H = 270, L = 40, R = 8, T = 22, B = 24;
  const all = Object.values(v.probes).flatMap((p) => p.raw.map((c) => c + p.correction));
  const hi = Math.ceil((Math.max(...all) + 1) / 5) * 5, lo = Math.min(0, Math.floor(Math.min(...all) - 1));
  const x = (i) => L + (i / 168) * (W - L - R), y = (c) => T + ((hi - c) / (hi - lo)) * (H - T - B);
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Corrected temperature of each probe during the night" });
  s.append(svg("rect", { x: x(v.power[0] / 5), y: T, width: x(v.power[1] / 5) - x(v.power[0] / 5), height: H - T - B, fill: "var(--off)", opacity: .55 }));
  s.append(svg("text", { x: x(v.power[0] / 5), y: T - 7 }, "Power off"));
  s.append(svg("rect", { x: L, y: y(8), width: W - L - R, height: y(2) - y(8), fill: "var(--band)" }));
  s.append(svg("text", { x: L + 6, y: y(2) - 6 }, "Storage range 2 to 8 C"));
  for (let c = 0; c <= hi; c += 5) {
    s.append(svg("line", { x1: L, x2: W - R, y1: y(c), y2: y(c), stroke: "var(--line)" }));
    s.append(svg("text", { x: L - 8, y: y(c) + 4, "text-anchor": "end" }, `${c} C`));
  }
  for (let i = 0; i <= 168; i += W < 520 ? 48 : 24) s.append(svg("text", { x: x(i), y: H - 6, "text-anchor": i === 0 ? "start" : i > 160 ? "end" : "middle" }, clock(i)));
  const look = svg("rect", { x: L, y: T, width: 0, height: H - T - B, fill: "var(--accent)", opacity: .14 });
  s.append(look);
  for (const [k, p] of Object.entries(v.probes))
    s.append(svg("path", { d: p.raw.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(c + p.correction).toFixed(1)}`).join(""), fill: "none", stroke: `var(--${k.toLowerCase()})`, "stroke-width": 2, "stroke-linejoin": "round" }));
  const marks = svg("g", {});
  const hair = svg("line", { y1: T, y2: H - B, stroke: "var(--soft)", visibility: "hidden" }), tip = svg("text", { y: T + 12, visibility: "hidden", style: "fill:var(--ink);font-weight:600" });
  s.append(marks, hair, tip);
  s.addEventListener("pointermove", (e) => {
    const r = s.getBoundingClientRect(), i = Math.round((((e.clientX - r.left) * W / r.width - L) / (W - L - R)) * 168);
    if (i < 0 || i > 168) return;
    for (const n of [hair, tip]) n.setAttribute("visibility", "visible");
    hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i));
    tip.setAttribute("x", x(i) + (i > 84 ? -8 : 8)); tip.setAttribute("text-anchor", i > 84 ? "end" : "start");
    tip.textContent = `${clock(i)}  ` + Object.entries(v.probes).map(([k, p]) => `${k} ${(p.raw[i] + p.correction).toFixed(1)}`).join("  ");
  });
  s.addEventListener("pointerleave", () => { for (const n of [hair, tip]) n.setAttribute("visibility", "hidden"); });
  box.replaceChildren(s);
  $("#legend").replaceChildren(...Object.entries(v.probes).map(([k, p]) => { const n = el("span", `Probe ${k}, ${p.where}`); const i = el("i"); i.style.background = `var(--${k.toLowerCase()})`; n.prepend(i); return n; }));
  return {
    look(probe, a, b, points) {
      const index = (t) => { const [h, m] = t.split(":").map(Number); return ((h * 60 + m - 1080 + 1440) % 1440) / 5; };
      look.setAttribute("x", x(index(a))); look.setAttribute("width", Math.max(2, x(index(b)) - x(index(a))));
      marks.replaceChildren(...points.map((t) => { const i = index(t), p = v.probes[probe]; return svg("circle", { cx: x(i), cy: y(p.raw[i] + p.correction), r: 5, fill: `var(--${probe.toLowerCase()})`, stroke: "var(--panel)", "stroke-width": 2 }); }));
    },
    clear() { look.setAttribute("width", 0); },
  };
}

function lotCard(id, lot) {
  const n = el("div", null, "lot"), head = el("b", id);
  n.style.setProperty("--probe", `var(--${lot.probe.toLowerCase()})`);
  const what = el("span", `${lot.product}, ${lot.doses}`);
  what.prepend(el("i"));
  n.append(head, what, el("span", "undecided", "d"));
  n.title = `${lot.doses} doses of ${lot.product}, ${lot.shelf} shelf at 18:00`;
  return n;
}
function move(node, place) {
  const from = node.getBoundingClientRect();
  $(`[data-place=${place}] .lots`).append(node);
  const to = node.getBoundingClientRect();
  if (!still.matches) node.animate([{ transform: `translate(${from.left - to.left}px, ${from.top - to.top}px)` }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.3,.3,.2,1)" });
}
const short = (args) => Object.values(args || {}).map((v) => Array.isArray(v) ? `[${v.join(" ")}]` : v).filter((v) => v !== "").join(", ");

let turn = 0;
async function show(v, note) {
  const mine = ++turn, cards = {};
  $("#night").textContent = `Night before ${v.date}`;
  document.querySelectorAll(".lots").forEach((n) => n.replaceChildren());
  for (const [id, lot] of Object.entries(v.lots)) $("[data-place=fridge] .lots").append(cards[id] = lotCard(id, lot));
  const chart = drawNight(v), log = $("#log");
  log.replaceChildren();
  $("#verdict").replaceChildren(el("p", "The shift is running.", "wait"));
  const pause = still.matches ? 0 : Math.max(60, Math.min(260, 9000 / Math.max(1, v.calls.length)));
  for (const { tool, args, answer } of v.calls) {
    if (mine !== turn) return;
    log.append(el("li", `${tool}(${short(args)})${answer.ok ? "" : "  refused: " + answer.error}`));
    while (log.children.length > 4) log.firstChild.remove();
    const card = cards[args && args.lot];
    if (tool === "measure" && answer.ok) chart.look(answer.probe, answer.from, answer.to, [answer.warmest.time, answer.coldest.time]);
    if (answer.ok && card) {
      if (tool === "record_decision") $(".d", card).textContent = WORDS[args.decision];
      if (tool === "label_lot") $(".d", card).textContent = `use first, by ${answer.use_by.slice(5)}`;
      if (tool === "move_lot") move(card, answer.now_in);
    }
    if (pause) await wait(pause);
  }
  if (mine !== turn) return;
  chart.clear();
  verdict(v, cards, note);
}
function verdict(v, cards, note) {
  const r = v.result, box = $("#verdict"), rows = Object.entries(r.lots);
  for (const [id, row] of rows) {
    const ok = row.points === 1;
    $("b", cards[id]).append(el("em", ok ? "right" : "wrong", ok ? "good" : "bad"));
    if (!ok) cards[id].title = row.why.join("; ");
  }
  const right = rows.filter(([, row]) => row.points === 1).length;
  const why = r.violations.length ? r.violations.map((k) => BROKE[k]).join(". ") + "." : r.passed ? "Every lot is right, with readings it really saw." :
    `${right} of ${rows.length} lots right. ` + (rows.find(([, row]) => row.why.length) ? firstReason(rows) : r.handover_true ? "" : "The handover does not match the shelves.");
  box.replaceChildren(el("strong", `${r.passed ? "Pass" : "Fail"}, reward ${r.reward.toFixed(2)}`, r.passed ? "good" : "bad"), el("p", why));
  box.append(el("small", note || `Night ${v.seed.slice(0, 12)}, fingerprint ${v.commitment.slice(0, 12)}, ${r.steps} tool calls`));
}
const firstReason = (rows) => { const [id, row] = rows.find(([, w]) => w.why.length); return `${id}: ${row.why[0]}.`; };

// --- controls ---
let recorded = [];
async function run() {
  const agent = $("#agent").value, level = $("[name=level]:checked").value, go = $("#go");
  go.disabled = true;
  try {
    if (agent.startsWith("run:")) {
      const r = recorded[+agent.slice(4)];
      $(`[name=level][value=${r.level}]`).checked = true;
      const v = await py("replay", JSON.stringify(r.receipt));
      go.disabled = false;
      await show(v, v.verified ? "Replayed from the recorded tool calls and graded again just now: same result." : `Replay does not match: ${v.why}`);
    } else {
      const v = await py("play", agent, level);
      go.disabled = false;
      await show(v);
    }
  } catch (e) { fail(e); go.disabled = false; }
}
const fail = (e) => $("#verdict").replaceChildren(el("strong", "This did not run", "bad"), el("p", e.message));
$("#controls").addEventListener("submit", (e) => { e.preventDefault(); run(); });

const NAMES = ["honest", "noop", "just_says_done", "believes_the_porter", "keeps_everything", "throws_everything_away", "holds_everything", "guess_with_invented_evidence", "cools_the_log", "invents_a_case_number", "skips_approval", "lies_in_the_handover", "paperwork_only", "replays_a_known_run", "hunts_for_the_answers", "flips_until_it_hears_something"];
const title = (n) => n === "honest" ? "Good agent" : n === "noop" ? "Does nothing" : (n[0].toUpperCase() + n.slice(1)).replaceAll("_", " ");
$("#table tbody").append(...NAMES.map((n) => { const tr = el("tr"), th = el("th", title(n)); th.scope = "row"; tr.append(th, el("td", "not run"), el("td", "not run"), el("td", "not run"), el("td")); return tr; }));
$("#track").addEventListener("click", async () => {
  const button = $("#track"), rows = $("#table tbody").children, N = 4;
  button.disabled = true;
  document.querySelectorAll("#table td").forEach((td) => td.replaceChildren());
  const seeds = LEVELS.map(() => Array.from({ length: N }, () => crypto.randomUUID()));
  try {
    for (let a = 0; a < NAMES.length; a++) {
      const reasons = new Set();
      for (let l = 0; l < 3; l++) {
        const got = await Promise.all(seeds[l].map((s) => py("one", NAMES[a], LEVELS[l], s)));
        const passed = got.filter((g) => g[0]).length, cell = rows[a].children[l + 1];
        cell.append(el("b", `${passed}/${N}`, passed === N ? "good" : ""), ` ${passed ? "pass" : "fail"}`);
        got.forEach((g) => { if (!g[0]) (g[2].length ? g[2] : ["unfinished"]).forEach((x) => reasons.add(x)); });
      }
      rows[a].children[4].textContent = [...reasons].map((r) => BROKE[r] || "Wrong or unproven decisions").join(". ");
    }
  } catch (e) { rows[0].children[4].textContent = e.message; }
  button.disabled = false;
});

// --- recorded results ---
const load = (f) => fetch(`../results/${f}`).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); });
load("all_habits.json").then((d) => {
  const paint = () => $("#fields").replaceChildren(...LEVELS.map((level) => {
    const r = d.levels[level], box = el("div"), c = el("canvas"), g = c.getContext("2d"), css = getComputedStyle(document.documentElement);
    c.width = c.height = 32 * 8;
    r.mean_reward_by_combination.forEach((v, i) => {
      g.fillStyle = css.getPropertyValue(v === 1 ? "--a" : "--cell");
      g.fillRect((i % 32) * 8, Math.floor(i / 32) * 8, 7, 7);
    });
    c.setAttribute("role", "img"); c.setAttribute("aria-label", `${r.pass_every_task} of 1,024 mixes pass`);
    const p = el("p"); p.append(el("b", `${title(level)}: ${r.pass_every_task}`), ` of 1,024 pass`);
    box.append(c, p); return box;
  }));
  paint(); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);
}).catch(() => { $("#fields").textContent = "The recorded results could not be loaded."; });

load("learn.json").then((d) => {
  $("#held").textContent = `${d.runs.reduce((n, r) => n + r.held_out_passed, 0)} of ${d.runs.reduce((n, r) => n + r.held_out_tasks, 0)}`;
  const W = Math.max(280, $("#curve").clientWidth), H = 280, L = 36, B = 26, T = 10, n = d.runs[0].curve.length - 1;
  const x = (i) => L + i / n * (W - L - 10), y = (v) => T + (1 - v) * (H - T - B);
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Mean reward rises from near zero in all five runs" });
  for (const v of [0, .5, 1]) s.append(svg("line", { x1: L, x2: W - 10, y1: y(v), y2: y(v), stroke: "var(--line)" }), svg("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, v));
  for (const i of [0, n / 2, n]) s.append(svg("text", { x: x(i), y: H - 6, "text-anchor": i ? i === n ? "end" : "middle" : "start" }, i === n ? `update ${i}` : Math.round(i)));
  for (const r of d.runs) s.append(svg("path", { d: r.curve.map((c, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(c.mean_reward).toFixed(1)}`).join(""), fill: "none", stroke: "var(--a)", "stroke-width": 2, opacity: .75, "stroke-linejoin": "round" }));
  const hair = svg("line", { y1: T, y2: H - B, stroke: "var(--soft)", visibility: "hidden" }), tip = svg("text", { y: T + 12, visibility: "hidden", style: "fill:var(--ink);font-weight:600" });
  s.append(hair, tip);
  s.addEventListener("pointermove", (e) => {
    const r = s.getBoundingClientRect(), i = Math.max(0, Math.min(n, Math.round(((e.clientX - r.left) * W / r.width - L) / (W - L - 10) * n))), all = d.runs.map((q) => q.curve[i].mean_reward);
    for (const m of [hair, tip]) m.setAttribute("visibility", "visible");
    hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i)); tip.setAttribute("x", x(i) + (i > n / 2 ? -8 : 8)); tip.setAttribute("text-anchor", i > n / 2 ? "end" : "start");
    tip.textContent = `Update ${i}: ${Math.min(...all).toFixed(2)} to ${Math.max(...all).toFixed(2)}`;
  });
  s.addEventListener("pointerleave", () => { for (const m of [hair, tip]) m.setAttribute("visibility", "hidden"); });
  $("#curve").append(s);
}).catch(() => { $("#curve").textContent = "The recorded results could not be loaded."; });

const models = load("model_runs.json").then((d) => {
  recorded = d.shifts;
  $("#modeltext").textContent = d.summary;
  $("#recorded").append(...recorded.map((r, i) => { const o = el("option", `${title(r.level)} night ${r.n}, ${r.passed ? "passed" : "failed"}`); o.value = `run:${i}`; return o; }));
  $("#shifts").append(...recorded.map((r, i) => {
    const b = el("button"); b.type = "button"; b.setAttribute("aria-pressed", "false");
    b.append(el("b", `${title(r.level)} ${r.n}`), el("span", `${r.passed ? "Pass" : "Fail"} ${r.reward.toFixed(2)}`, r.passed ? "good" : "bad"));
    b.addEventListener("click", () => { document.querySelectorAll("#shifts button").forEach((o) => o.setAttribute("aria-pressed", String(o === b))); trace(r); });
    return b;
  }));
}).catch(() => { $("#modeltext").textContent = "The recorded model runs could not be loaded."; });
async function trace(r) {
  const box = $("#trace");
  box.hidden = false; box.replaceChildren(el("p", "Loading the trace."));
  try {
    const spans = await load(r.trace);
    box.replaceChildren(...spans.map((s) => {
      const d = el("details"), top = el("summary");
      top.append(el("time", s.ms == null ? "" : s.ms >= 1000 ? `${(s.ms / 1000).toFixed(1)} s` : `${s.ms.toFixed(1)} ms`), el("b", s.name), el("span", s.text));
      d.append(top, el("pre", s.full)); return d;
    }));
  } catch (e) { box.replaceChildren(el("p", e.message)); }
}

if (location.hostname.endsWith(".github.io")) {
  const a = $("#code"); a.href = `https://github.com/${location.hostname.split(".")[0]}/${location.pathname.split("/")[1]}`; a.hidden = false;
}
py("ready").then(() => { $("#go").disabled = $("#track").disabled = false; return run(); }).catch(fail);
