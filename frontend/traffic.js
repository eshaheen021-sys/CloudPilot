"use strict";
const pages = {
  overview: [
    "Overview",
    "Live traffic and backend health",
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  ],
  traffic: ["Traffic", "HTTP responses through the load balancer", "M2 12h5l3-8 4 16 3-8h5"],
  servers: [
    "Servers",
    "OpenStack power states and Nova latency",
    "M3 3h18v7H3z M3 14h18v7H3z M6 6.5h1 M6 17.5h1",
  ],
  incidents: ["Incidents", "Server recovery and full pool outages", "M12 3 1.8 21h20.4z M12 9v5 M12 17v.1"],
  reports: ["Reports", "Export an operations snapshot", "M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h4"],
};
const icons = {
  sun: "M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5 1.5 1.5 M5 19l1.5-1.5 M17.5 6.5l1.5-1.5 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
  moon: "M21 14a9 9 0 0 1-11-11 9.3 9.3 0 1 0 11 11z",
  check: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M7.5 12l3 3 6-6",
  fail: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9l6 6 M9 15l6-6",
  timer: "M21 14a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 14l4-4 M10 2h4",
};
function icon(key) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", 18);
  svg.setAttribute("height", 18);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML =
    '<path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="' +
    (icons[key] || pages[key][2]) +
    '"/>';
  return svg;
}
const fmt = (v) => (v == null ? "—" : v.toLocaleString("en-US"));
const percent = (a, b) => (b ? ((a * 100) / b).toFixed(1) + "%" : "—");
const duration = (s) =>
  s == null ? "—" : s < 60 ? Math.round(s) + "s" : Math.floor(s / 60) + "m " + Math.floor(s % 60) + "s";
const stamp = (t) => (t ? new Date(t).toLocaleString("en-GB") : "—");
const palette = ["var(--blue)", "var(--mint)"];
const dot = (color) => {
  const x = element("i", "");
  x.style.background = color;
  return x;
};
let feed = null,
  page = "overview";
const rows = () => Object.entries(feed?.current?.members || {}).sort(([a], [b]) => a.localeCompare(b));
const incidents = () => feed?.incidents || [];
const signal = () => feed?.state === "live";
function stats() {
  const items = incidents().filter((i) => i.name !== "BACKEND");
  const closed = items.filter((i) => i.state === "recovered");
  const avg = closed.length ? closed.reduce((sum, i) => sum + i.seconds, 0) / closed.length : null;
  return [items.length, items.filter((i) => i.state === "down").length, closed.length, avg];
}
function pill(label, color) {
  const x = element("span", "pill " + color, label);
  x.prepend(element("i", ""));
  return x;
}
function link(name) {
  const url = feed?.links?.[name];
  if (!url) return null;
  const target = new URL(url);
  if (target.protocol !== "http:" || target.hostname !== "127.0.0.1") return null;
  if (location.hostname !== "localhost") target.hostname = location.hostname;
  const a = element("a", "open", "Open :" + target.port + " ↗");
  a.href = target.href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
window.vmLink = (vm) => {
  const name = rows().find(([id]) => vm.name === id || vm.name?.endsWith("-" + id))?.[0];
  return name ? link(name) : null;
};
function table(id, headers, data, empty = "Waiting for HAProxy statistics") {
  const target = $(id);
  if (!data.length) {
    target.replaceChildren(element("div", "empty", empty));
    return;
  }
  const t = element("table", "");
  const hr = t.createTHead().insertRow();
  headers.forEach((h) => hr.append(element("th", "", h)));
  const body = t.createTBody();
  data.forEach((r) => {
    const tr = body.insertRow();
    r.forEach((value, i) => {
      const cell = tr.insertCell();
      cell.dataset.field = headers[i];
      cell.append(value ?? "—");
    });
  });
  target.replaceChildren(t);
}
function metrics(id, list) {
  $(id).replaceChildren(
    ...list.map(([title, value, detail, color, key]) => {
      const panel = element("article", "metric");
      const label = element("div", "label", title),
        badge = element("span", "badge-icon " + color);
      badge.append(icon(key));
      label.append(badge);
      panel.append(label, element("strong", "", value), element("p", "", detail));
      return panel;
    }),
  );
}
function trafficTable(id, small = false, report = false) {
  const sum = rows().reduce((s, [, v]) => s + v.total, 0);
  const heading = ["Server", "HTTP health", "Responses", "Share"];
  if (!small) heading.push("2xx + 3xx", "4xx + 5xx");
  if (!report) heading.push("Direct link");
  table(
    id,
    heading,
    rows().map(([name, v]) => {
      const server = element("span", "name", name);
      server.prepend(icon("servers"));
      const data = [
        server,
        pill(v.status, v.status === "UP" ? "ok" : v.status === "DOWN" ? "bad" : "warn"),
        fmt(v.total),
        percent(v.total, sum),
      ];
      if (!small) data.push(fmt(v.ok), fmt(v.failed));
      if (!report) data.push(link(name));
      return data;
    }),
  );
}
function incidentTable(id, events) {
  table(
    id,
    ["Target", "Status", "Down since", "Recovered", "Duration"],
    events.map((e) => {
      const state = e.state === "down" && !signal() ? "unknown" : e.state;
      const time = state === "down" ? e.seconds : state === "recovered" ? e.seconds : null;
      return [
        e.name === "BACKEND" ? "Pool" : e.name,
        pill(
          state[0].toUpperCase() + state.slice(1),
          state === "recovered" ? "ok" : state === "down" ? "bad" : "warn",
        ),
        stamp(e.start),
        stamp(e.end),
        duration(time),
      ];
    }),
    feed?.state === "disabled" ? "Connect HAProxy to track recovery" : "No matching incidents recorded",
  );
}
function distribution() {
  const total = rows().reduce((s, [, v]) => s + v.total, 0);
  const host = $("distribution");
  host.replaceChildren();
  if (!rows().length) {
    host.append(element("div", "empty", "No traffic data"));
    return;
  }
  const ring = element("div", "ring");
  ring.append(element("strong", "", fmt(total)), element("span", "", "Responses"));
  if (total) {
    const pct = (rows()[0][1].total / total) * 100;
    ring.style.background = "conic-gradient(var(--blue) 0 " + pct + "%,var(--mint) " + pct + "% 100%)";
  }
  host.append(ring);
  rows().forEach(([name, v], i) => {
    const line = element("div", "share");
    line.append(
      dot(palette[i]),
      name,
      element("b", "", fmt(v.total)),
      element("small", "", percent(v.total, total)),
    );
    host.append(line);
  });
}
function chart(id, keys, colors, seconds) {
  const host = $(id);
  if (!host.clientWidth) return;
  const data = (feed?.samples || []).filter((x) => Date.now() - Date.parse(x.at) <= seconds * 1000);
  if (!signal() || data.length < 2 || !data.some((x) => x.delta)) {
    host.replaceChildren(
      element("div", "empty", signal() ? "Collecting traffic samples…" : "Waiting for a live connection"),
    );
    return;
  }
  const w = host.clientWidth,
    h = host.clientHeight,
    left = 36,
    right = w - 7,
    bottom = h - 25;
  const max = Math.max(4, ...data.flatMap((x) => keys.map((k) => x.delta?.[k] || 0)));
  const top = Math.ceil(max / 4) * 4,
    start = Date.parse(data[0].at),
    end = Date.parse(data.at(-1).at);
  const x = (d) => left + ((right - left) * (Date.parse(d.at) - start)) / Math.max(1, end - start);
  const y = (v) => bottom - (v / top) * (bottom - 14);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Responses per sample");
  let html = "";
  for (let n = 0; n <= 4; n++) {
    const v = (top * n) / 4;
    html +=
      '<path d="M' +
      left +
      " " +
      y(v) +
      "H" +
      right +
      '" stroke="var(--grid)" stroke-dasharray="3 4"/><text text-anchor="end" x="' +
      (left - 8) +
      '" y="' +
      (y(v) + 4) +
      '">' +
      fmt(v) +
      "</text>";
  }
  const ticks = Math.min(data.length, Math.max(2, Math.floor(w / 96)));
  for (let i = 0; i < ticks; i++) {
    const row = data[Math.round((i * (data.length - 1)) / (ticks - 1))];
    html +=
      '<text x="' +
      x(row) +
      '" y="' +
      (h - 3) +
      '" text-anchor="' +
      (i === 0 ? "start" : i === ticks - 1 ? "end" : "middle") +
      '">' +
      clock(row.at) +
      "</text>";
  }
  keys.forEach((k, i) => {
    let path = "",
      move = true;
    const color = colors[i];
    data.forEach((d) => {
      const v = d.delta?.[k];
      if (v == null) {
        move = true;
        return;
      }
      path += (move ? "M" : "L") + x(d) + " " + y(v);
      move = false;
      html +=
        '<circle cx="' +
        x(d) +
        '" cy="' +
        y(v) +
        '" r="' +
        (data.length < 30 || d === data.at(-1) ? 3 : 1.25) +
        '" fill="' +
        color +
        '"/>';
    });
    html +=
      '<path d="' +
      path +
      '" fill="none" stroke="' +
      color +
      '" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>';
  });
  svg.innerHTML = html;
  data.forEach((d, i) => {
    const rect = document.createElementNS(svg.namespaceURI, "rect"),
      tip = document.createElementNS(svg.namespaceURI, "title");
    const a = i ? (x(data[i - 1]) + x(d)) / 2 : left;
    rect.setAttribute("x", a);
    rect.setAttribute("width", (i === data.length - 1 ? right : (x(data[i + 1]) + x(d)) / 2) - a);
    rect.setAttribute("height", bottom);
    rect.setAttribute("fill", "transparent");
    tip.textContent = clock(d.at) + " · " + keys.map((k) => k + " " + fmt(d.delta?.[k])).join(" · ");
    rect.append(tip);
    svg.append(rect);
  });
  host.replaceChildren(svg);
}
function trafficKpis(id) {
  const f = feed?.current?.front;
  metrics(id, [
    ["Total responses", fmt(f?.total), "Through HAProxy", "blue", "traffic"],
    ["Successful", fmt(f?.ok), "HTTP 2xx + 3xx", "ok", "check"],
    ["Failed", fmt(f?.failed), "HTTP 4xx + 5xx", "bad", "fail"],
    ["Success rate", percent(f?.ok, f?.total), "Of final responses", "blue", "overview"],
  ]);
}
function recovery(id) {
  const [count, active, closed, avg] = stats();
  metrics(id, [
    ["Server incidents", fmt(count), "Recorded in session", "blue", "incidents"],
    ["Ongoing", signal() ? fmt(active) : "—", "Servers marked down", "bad", "fail"],
    ["Recovered", fmt(closed), "Confirmed transitions", "ok", "check"],
    ["Mean recovery", duration(avg), "Recovered servers", "blue", "timer"],
  ]);
}
function inventory() {
  const row = samples.at(-1);
  return row?.state === "connected" && $("stream").className === "live" ? row.servers : null;
}
function report() {
  const vms = inventory();
  $("reportDate").textContent = stamp(Date.now());
  $("reportScope").textContent =
    "Last proxy sample " +
    stamp(feed?.current?.at) +
    " · Monitor started " +
    stamp(feed?.started) +
    " · Counter resets observed " +
    (feed?.resets ?? "—") +
    ". Totals cover the current proxy counters. Recovery history holds up to 100 events per dashboard process.";
  const f = feed?.current?.front;
  table(
    "reportTotals",
    ["Responses", "Successful", "Failed", "Success rate"],
    f ? [[fmt(f.total), fmt(f.ok), fmt(f.failed), percent(f.ok, f.total)]] : [],
  );
  trafficTable("reportTraffic", false, true);
  const [count, , closed, avg] = stats();
  $("reportStats").textContent =
    count +
    " server incidents · " +
    closed +
    " recovered · Mean recovery " +
    duration(avg) +
    " · " +
    incidents().filter((i) => i.name === "BACKEND").length +
    " pool outages";
  incidentTable("reportLog", incidents());
  table(
    "reportVM",
    ["Instance", "Power", "IPv4", "vCPU", "RAM (MB)"],
    (vms || []).map((v) => [v.name, v.status, v.ipv4.join(", "), v.vcpus, v.ram_mb]),
    vms ? "No instances" : "Nova unavailable",
  );
}
function renderPage() {
  const live = signal(),
    disabled = feed?.state === "disabled",
    at = feed?.current?.at;
  $("proxy").className = live ? "online" : "";
  $("proxyLabel").textContent = live
    ? "HAProxy connected"
    : disabled
      ? "HAProxy disabled"
      : "HAProxy offline";
  $("notice").hidden = page === "servers" || live || !feed;
  $("notice").textContent = disabled
    ? "Traffic is disabled. Enable HAProxy metrics, start the SSH tunnel and launch the dashboard with --lab."
    : "HAProxy statistics unavailable. Check the SSH tunnel on port 9101. Monitoring gaps are excluded from recovery times.";
  $("fresh").className = "fresh" + (live ? " live" : "");
  $("fresh").replaceChildren();
  if (page !== "servers") {
    if (live) $("fresh").append(dot("var(--mint)"));
    $("fresh").append(live ? "Live · " + clock(at) : feed ? "No live traffic" : "Connecting…");
  }
  if (page === "overview") {
    const healthy = rows().filter(([, s]) => s.status === "UP").length;
    $("subtitle").textContent = live
      ? `Pool ${feed.current.pool.status} · ${healthy} of ${rows().length} servers healthy`
      : pages.overview[1];
    trafficKpis("kpis");
    distribution();
    $("legend").replaceChildren(
      ...rows().map(([key], i) => {
        const n = element("span", "", key);
        n.prepend(dot(palette[i]));
        return n;
      }),
      element("span", "muted", "Responses / sample"),
    );
    chart(
      "series",
      rows().map((r) => r[0]),
      palette,
      Number($("range").value),
    );
    trafficTable("backends", true);
    incidentTable("recent", incidents().slice(0, 3));
  } else if (page === "traffic") {
    trafficKpis("trafficKpis");
    chart("httpChart", ["ok", "failed"], ["var(--mint)", "var(--red)"], 300);
    trafficTable("breakdown");
  } else if (page === "incidents") {
    recovery("recoveryKpis");
    incidentTable(
      "incidentLog",
      incidents().filter((i) => $("filter").value === "all" || i.state === $("filter").value),
    );
  } else if (page === "reports") report();
  else redraw();
}
function download(type) {
  const snapshot = { generated: new Date().toISOString(), nova: inventory(), traffic: feed };
  const lines = [
    ["section", "target", "state", "start_utc", "end_utc", "duration_s", "successful", "failed", "total"],
  ];
  const f = feed?.current?.front;
  if (f) lines.push(["traffic", "frontend", "", feed.current.at, "", "", f.ok, f.failed, f.total]);
  rows().forEach(([k, v]) =>
    lines.push(["traffic", k, v.status, feed.current.at, "", "", v.ok, v.failed, v.total]),
  );
  incidents().forEach((i) =>
    lines.push([
      "incident",
      i.name,
      i.state,
      i.start,
      i.end,
      i.state === "recovered" ? i.seconds : "",
      "",
      "",
      "",
    ]),
  );
  const text =
    type === "json" ? JSON.stringify(snapshot, null, 2) : lines.map((r) => r.join(",")).join("\r\n");
  const a = element("a", "");
  a.download = "cloudpilot-" + Date.now() + "." + type;
  a.href = URL.createObjectURL(new Blob([text], { type: type === "json" ? "application/json" : "text/csv" }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
function route() {
  const id = location.hash.slice(1);
  page = Object.hasOwn(pages, id) ? id : "overview";
  for (const k in pages) {
    $(k).hidden = k !== page;
    const a = $("nav-" + k);
    if (k === page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title = "CloudPilot · " + pages[page][0];
  $("pageTitle").textContent = $("crumb").textContent = pages[page][0];
  $("subtitle").textContent = pages[page][1];
  renderPage();
  window.scrollTo(0, 0);
}
function theme() {
  const dark = document.documentElement.dataset.theme === "dark";
  $("theme").replaceChildren(icon(dark ? "sun" : "moon"));
  $("theme").title = dark ? "Use light mode" : "Use dark mode";
  $("theme").setAttribute("aria-label", $("theme").title);
}
for (const [key, [label]] of Object.entries(pages)) {
  const a = element("a", "", label);
  a.id = "nav-" + key;
  a.href = "#" + key;
  a.prepend(icon(key));
  $("nav").append(a);
}
$("theme").onclick = () => {
  document.documentElement.dataset.theme =
    document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try {
    localStorage.setItem("cp-theme", document.documentElement.dataset.theme);
  } catch {}
  theme();
  renderPage();
};
$("print").onclick = () => {
  report();
  window.print();
};
$("csv").onclick = () => download("csv");
$("json").onclick = () => download("json");
$("filter").onchange = $("range").onchange = renderPage;
window.addEventListener("hashchange", route);
window.addEventListener("resize", renderPage);
theme();
route();
async function update() {
  try {
    const r = await fetch("/api/traffic", { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!r.ok) throw Error("offline");
    feed = await r.json();
    if (feed.site) setVip(feed.site);
    if (feed.state === "disabled" && !location.hash) location.replace("#servers");
  } catch {
    feed = { ...feed, state: "offline", current: null };
  }
  renderPage();
  setTimeout(update, 2000);
}
update();
