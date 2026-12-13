// Passive tree: GGG 1.0 node positions, our plan highlighted. Drag to pan, wheel to zoom.
const Tree = (() => {
  const cv = document.getElementById("tree");
  const ctx = cv.getContext("2d");
  let tree = null, plan = null, taken = 0, view = null, hover = null, lastCentered = -1;
  const col = { edge: "#2a2a30", node: "#3a3a42", done: "#6fbf73", next: "#e0b354", later: "#7a6a40", start: "#b06ad9",
    int: "#4f8dff", intDone: "#2f5aa8" };

  Promise.all([fetch("/tree.json").then((r) => r.json()), fetch("/plan.json").then((r) => r.json())])
    .then(([t, p]) => { tree = t; plan = p; resize(); update(taken); })
    .catch(() => (document.getElementById("tree-tip").textContent = "Tree data missing: run src/build_tree.py"));

  function resize() {
    const r = cv.getBoundingClientRect();
    cv.width = r.width * devicePixelRatio; cv.height = r.height * devicePixelRatio;
    draw();
  }
  window.addEventListener("resize", resize);

  function centerOn(ids) {
    const pts = ids.map((id) => tree.nodes[id]).filter(Boolean);
    if (!pts.length) return;
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 2500);
    view = { cx, cy, scale: Math.min(cv.width, cv.height) / (span * 1.6) };
  }

  function toScreen(p) {
    return [(p.x - view.cx) * view.scale + cv.width / 2, (p.y - view.cy) * view.scale + cv.height / 2];
  }

  function draw() {
    if (!tree || !plan || !view) return;
    ctx.clearRect(0, 0, cv.width, cv.height);
    const order = plan.order.map((o) => o.id);
    const status = {};
    order.forEach((id, i) => (status[id] = i < taken ? "done" : i < taken + 3 ? "next" : "later"));
    status[plan.start] = "start";
    ctx.lineWidth = 2 * devicePixelRatio;
    for (const [a, b] of tree.edges) {
      const A = tree.nodes[a], B = tree.nodes[b];
      const [x1, y1] = toScreen(A), [x2, y2] = toScreen(B);
      if ((x1 < -50 && x2 < -50) || (x1 > cv.width + 50 && x2 > cv.width + 50)) continue;
      const sa = status[a], sb = status[b];
      ctx.strokeStyle = sa && sb && sa !== "later" && sb !== "later" ? (sa === "next" || sb === "next" ? col.next : col.done) : col.edge;
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    }
    for (const [id, n] of Object.entries(tree.nodes)) {
      const [x, y] = toScreen(n);
      if (x < -20 || y < -20 || x > cv.width + 20 || y > cv.height + 20) continue;
      const big = n.t === "n" || n.t === "k" || n.t === "s";
      const r = (big ? 9 : 5) * devicePixelRatio * Math.max(0.6, Math.min(1.6, view.scale * 20));
      const s = status[id];
      const attr = n.t === "a" && s && s !== "start";  // planned attribute point: always Intelligence for this build
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
      if (attr) {
        ctx.fillStyle = s === "done" ? col.intDone : s === "next" ? col.int : col.node; ctx.fill();
        ctx.strokeStyle = s === "next" ? col.next : col.int; ctx.lineWidth = (s === "next" ? 3 : 2) * devicePixelRatio; ctx.stroke();
        if (view.scale > 0.04) { ctx.fillStyle = "#fff"; ctx.font = `bold ${10 * devicePixelRatio}px system-ui`; ctx.fillText("I", x - 3 * devicePixelRatio, y + 4 * devicePixelRatio); }
      } else if (s === "done" || s === "next" || s === "start") { ctx.fillStyle = col[s]; ctx.fill(); }
      else { ctx.fillStyle = col.node; ctx.fill(); if (s === "later") { ctx.strokeStyle = col.later; ctx.lineWidth = 2 * devicePixelRatio; ctx.stroke(); } }
      if (big && (s || view.scale > 0.06)) {
        ctx.fillStyle = s ? "#e6e2d8" : "#77736b";
        ctx.font = `${12 * devicePixelRatio}px system-ui`;
        ctx.fillText(n.n, x + r + 3, y + 4);
      }
    }
    if (hover) {
      const n = tree.nodes[hover];
      document.getElementById("tree-tip").innerHTML = `<b>${esc(n.n)}</b><br>${n.st.map(esc).join("<br>")}`;
    }
  }

  function renderList() {
    const nxt = plan.order.slice(taken, taken + 3);
    document.getElementById("next-nodes").innerHTML = nxt.length ? nxt.map((o) =>
      `<li>${o.attribute ? `<span class="badge int">INT</span> <b class="int-text">Attribute: pick Intelligence</b>` : `<b>${esc(o.name)}</b>`}${o.notable ? " ★" : ""}` +
      `<span class="stat">${esc(o.attribute ? "" : o.stats.join(" · "))} (toward ${esc(o.toward)})</span></li>`).join("")
      : "<li>Plan finished. The next stage comes from the endgame tree.</li>";
    document.getElementById("tree-sub").textContent =
      `· ${Math.min(taken, plan.order.length)}/${plan.order.length} planned points · ${plan.method}`;
  }

  // pan / zoom / hover
  let drag = null;
  cv.addEventListener("mousedown", (e) => (drag = [e.clientX, e.clientY]));
  window.addEventListener("mouseup", () => (drag = null));
  cv.addEventListener("mousemove", (e) => {
    if (!view) return;
    if (drag) {
      view.cx -= ((e.clientX - drag[0]) * devicePixelRatio) / view.scale;
      view.cy -= ((e.clientY - drag[1]) * devicePixelRatio) / view.scale;
      drag = [e.clientX, e.clientY]; draw(); return;
    }
    const r = cv.getBoundingClientRect();
    const mx = (e.clientX - r.left) * devicePixelRatio, my = (e.clientY - r.top) * devicePixelRatio;
    let best = null, bd = 15 * devicePixelRatio;
    for (const [id, n] of Object.entries(tree.nodes)) {
      const [x, y] = toScreen(n); const d = Math.hypot(x - mx, y - my);
      if (d < bd) { bd = d; best = id; }
    }
    if (best !== hover) { hover = best; draw(); }
  });
  cv.addEventListener("wheel", (e) => { e.preventDefault(); view.scale *= e.deltaY < 0 ? 1.15 : 1 / 1.15; draw(); }, { passive: false });
  cv.addEventListener("dblclick", () => { lastCentered = -1; update(taken); });

  function update(points) {
    taken = Math.max(0, points);
    if (!tree || !plan) return;
    if (lastCentered !== taken) {  // follow your progress; dragging stays until the next point
      const ids = plan.order.slice(Math.max(0, taken - 4), taken + 3).map((o) => o.id);
      centerOn(taken === 0 ? [plan.start, ...ids] : ids);
      lastCentered = taken;
    }
    renderList(); draw();
  }
  return { update };
})();
