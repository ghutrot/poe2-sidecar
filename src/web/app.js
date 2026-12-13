// Polls /state and renders the panel. Clicks post to /action.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function act(body) {
  await fetch("/action", { method: "POST", body: JSON.stringify(body) });
  refresh();
}

function list(el, items, fn) {
  el.innerHTML = items.map(fn).join("");
}

function render(s) {
  const c = s.character;
  $("who").textContent = c ? `${c.name} · ${c.class} · level ${c.level}` : (s.log_found ? "Level up once so I can see your character" : "Game log not found");
  const actLabel = s.zone_info ? `Act ${s.zone_info.act} · ` : "";
  $("where").textContent = s.zone ? actLabel + s.zone : "";

  const p = s.points;
  const total = p.from_level + p.from_books + p.adjust;
  $("points").innerHTML =
    `<span title="level − 1, plus ticked books, plus your correction">Passive points: <b>${total}</b>${p.weapon_set ? ` · weapon-set: <b>${p.weapon_set}</b>` : ""}</span>` +
    `<button data-d="-1">−</button><button data-d="1">+</button>`;
  $("points").querySelectorAll("button").forEach((b) => (b.onclick = () => act({ type: "adjust_points", delta: +b.dataset.d })));

  const ready = s.steps.filter((x) => x.status === "ready");
  const nx = ready[0];  // earliest open step, in guide order
  $("next-step").textContent = nx ? "Next: " + nx.text : "All caught up for now";
  $("next-done").hidden = !nx;
  $("next-done").onclick = nx ? () => act({ type: "toggle_step", key: nx.id }) : null;

  if (s.zone_info) {
    $("zone-title").textContent = s.zone;
    list($("zone-do"), s.zone_info.do || [], (d) => `<li>${esc(d)}</li>`);
    $("zone-src").innerHTML = s.zone_info.verified_1_0 ? `source: ${esc(s.zone_info.src)}` :
      `<span class="unverified">not yet checked against 1.0 (source: ${esc(s.zone_info.src)})</span>`;
  } else {
    $("zone-title").textContent = s.zone || "";
    $("zone-do").innerHTML = s.zone ? `<li class="muted">No notes for this zone yet. It's being recorded so we can add them.</li>` : "";
    $("zone-src").textContent = "";
  }

  list($("steps"), s.steps, (x) =>
    `<li class="tick ${x.status}" data-k="${esc(x.id)}" title="click to mark done">${esc(x.text)}${x.when ? `<span class="when">${esc(x.when)}</span>` : ""}</li>`);
  $("steps").querySelectorAll("li").forEach((li) => (li.onclick = () => act({ type: "toggle_step", key: li.dataset.k })));

  Tree.update(total);
  renderItem(s);
  list($("passives"), s.passives.milestones || [], (m) => `<li>${esc(m.notable)}<span class="when">${esc(m.by)}</span></li>`);

  list($("books"), s.books, (b) =>
    `<li class="tick ${b.taken ? "done" : b.here ? "here" : ""}" data-k="${esc(b.key)}" title="click when you've used it">Act ${b.act} · ${esc(b.zone)}: ${esc(b.what)}${b.here && !b.taken ? " ← this zone" : ""}</li>`);
  $("books").querySelectorAll("li").forEach((li) => (li.onclick = () => act({ type: "toggle_reward", key: li.dataset.k })));

  list($("gear"), s.gear, (g) => `<li><b>${esc(g.slot)}:</b> ${esc(g.want)}</li>`);
  list($("events"), s.events, (e) => `<li><span class="when">${esc(e.t.slice(11, 16))}</span> ${esc(e.text)}</li>`);
}

function renderItem(s) {
  const it = s.last_item;
  if (!it) {
    $("item").innerHTML = `<span class="muted">No item copied yet.</span>`;
  } else {
    const v = it.verdict;
    $("item").innerHTML =
      `<div><span class="verdict ${esc(v.verdict.split(" ")[0])}">${esc(v.verdict)}</span>` +
      `<b>${esc(it.name)}</b> <span class="muted">${esc(it.rarity)} ${esc(it.class)}${it.slot ? " · " + esc(it.slot) : ""} · copied ${esc(it.t)}</span></div>` +
      (v.warnings || []).map((w) => `<div class="warn">${esc(w)}</div>`).join("") +
      (v.summary ? `<div class="summary"><div class="advice">${esc(v.summary.advice)}</div>` +
        ["now", "endgame", "best_gain", "biggest_loss", "still_missing"].filter((k) => v.summary[k]).map((k) => `<div>${esc(v.summary[k])}</div>`).join("") + `</div>` : "") +
      `<div class="cmp"><div><h3 class="gain">You gain</h3><ul>${(v.gains || []).map((r) => `<li>${esc(r)}</li>`).join("") || "<li class='muted'>nothing</li>"}</ul></div>` +
      `<div><h3 class="loss">You lose</h3><ul>${(v.losses || []).map((r) => `<li>${esc(r)}</li>`).join("") || "<li class='muted'>nothing</li>"}</ul></div></div>` +
      ((v.neutral || []).length ? `<div class="muted">No effect: ${v.neutral.map(esc).join(" · ")}</div>` : "") +
      ((v.unused || []).length ? `<div class="muted">Changes that don't help this build: ${v.unused.map(esc).join(" · ")}</div>` : "") +
      ((v.unscored_new || []).length ? `<div class="unk">Not recognised yet (this item): ${v.unscored_new.map(esc).join(" · ")}</div>` : "") +
      ((v.unscored_worn || []).length ? `<div class="unk">Not recognised yet (worn): ${v.unscored_worn.map(esc).join(" · ")}</div>` : "") +
      ((v.targets || []).length ? `<h3>Endgame target for ${esc(it.slot)}</h3><table class="tgt"><tr><th></th><th>this item</th><th>worn</th></tr>` +
        v.targets.map((t) => `<tr><td>${esc(t.want)}</td><td>${t.new ? "✓" : "–"}</td><td>${t.worn ? "✓" : "–"}</td></tr>`).join("") + `</table>` : "") +
      ((v.fit && v.fit.notes) || []).map((n) => `<div class="muted">${esc(n)}</div>`).join("") +
      (v.current_score !== undefined ? `<div class="muted">score ${v.score} vs worn ${v.current_score}</div>` : "") +
      (it.slot ? `<button id="wear">I'm wearing this</button> <button id="empty">My ${esc(it.slot.toLowerCase())} slot is empty</button>` : "");
    if (it.slot) {
      $("wear").onclick = () => act({ type: "wear_item" });
      $("empty").onclick = () => act({ type: "mark_empty" });
    }
  }
  const r = s.resists || { values: {}, source: "estimated" };
  const names = { fire_res: "Fire", cold_res: "Cold", lightning_res: "Lightning", chaos_res: "Chaos" };
  if (document.activeElement?.closest?.("#res") == null) {
    $("res").innerHTML = `Your resistances (${r.source === "entered" ? "from you" : "estimated from saved gear + quests"}): ` +
      Object.entries(names).map(([k, n]) => `<label>${n} <input data-k="${k}" type="number" value="${r.values[k] ?? 0}"></label>`).join("") +
      ` <button id="res-save">Save</button>` + (r.source === "entered" ? ` <button id="res-clear">Use estimate</button>` : "") +
      ` <span class="muted">Copy them from the Character screen for exact verdicts.</span>`;
    $("res-save").onclick = () => {
      const values = {}; $("res").querySelectorAll("input").forEach((i) => (values[i.dataset.k] = +i.value || 0));
      act({ type: "set_resists", values });
    };
    if ($("res-clear")) $("res-clear").onclick = () => act({ type: "set_resists", values: null });
  }
  const eq = Object.entries(s.equipped || {});
  $("worn").innerHTML = eq.length
    ? "Worn: " + eq.map(([k, n]) => `<span>${esc(k)}: ${esc(n)} <a data-k="${esc(k)}" title="forget">✕</a></span>`).join("")
    : "Worn: nothing saved yet. Copy each equipped item once and click “I'm wearing this”.";
  $("worn").querySelectorAll("a").forEach((a) => (a.onclick = () => act({ type: "forget_slot", key: a.dataset.k })));
}

let last = "";
async function refresh() {
  try {
    const r = await fetch("/state", { cache: "no-store" });
    const txt = await r.text();
    if (txt !== last) { last = txt; render(JSON.parse(txt)); }
  } catch (e) {
    $("who").textContent = "Companion server is not running";
  }
}
setInterval(refresh, 500);
refresh();
