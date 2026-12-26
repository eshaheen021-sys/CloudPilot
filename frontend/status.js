const el = id => document.getElementById(id);
const clock = iso => new Date(iso).toLocaleTimeString("en-GB");
const colors = ["#5747dc", "#008e89"];
let historyData = [];
let timer;
const stream = new EventSource("/api/live");

function renderChart() {
  const limit = Number(el("range").value);
  const rows = historyData.slice(-limit);
  if (!rows.length) return;
  const members = rows.at(-1).members;
  const max = Math.max(4, ...rows.flatMap(r => r.members.filter(m => m.ready).map(m => m.latency_ms)));
  const top = Math.ceil(max / 4) * 4;
  const x = i => 56 + 516 * (limit - rows.length + i) / (limit - 1);
  const y = value => 182 - 160 * value / top;
  let svg = '<svg viewBox="0 0 590 216" role="img" aria-label="Successful health check latency in milliseconds">';
  for (let i = 0; i <= 4; i++) {
    const val = i * top / 4;
    svg += `<path d="M56 ${y(val)}H572" stroke="#e6eaf2"/><text x="46" y="${y(val)+4}" text-anchor="end" font-size="12" fill="#586781">${val}</text>`;
  }
  members.forEach((member, j) => {
    let path = "", dots = "", pen = "M";
    rows.forEach((row, i) => {
      const sample = row.members[j];
      if (!sample.ready) { pen = "M"; return; }
      const cy = y(sample.latency_ms);
      path += pen + x(i) + " " + cy + " ";
      pen = "L";
      dots += `<circle cx="${x(i)}" cy="${cy}" r="${i === rows.length-1 ? 4 : 2}" fill="${colors[j]}"><title>${member.instance} · ${clock(row.checked_at)} · ${sample.latency_ms} ms</title></circle>`;
    });
    if (path) svg += `<path d="${path}" fill="none" stroke="${colors[j]}" stroke-width="2" stroke-linejoin="round"/>${dots}`;
  });
  svg += '<text x="56" y="206" font-size="12" fill="#586781">Checks ago</text>';
  for (let i=0; i<4; i++) {
    const offset = Math.round(i*(limit-1)/5);
    svg += `<text x="${x(rows.length-1-offset)}" y="206" text-anchor="middle" font-size="12" fill="#586781">${offset || "Latest"}</text>`;
  }
  el("chart").innerHTML = svg + "</svg>";
  el("caption").textContent = rows.length + " checks · Latency in ms · Failed checks leave gaps";
}

function render(rows) {
  historyData = rows;
  const last = rows.at(-1);
  const healthy = last.members.filter(m => m.ready).length;
  el("stream").className = "on";
  el("stream").textContent = "Live";
  el("clock").textContent = "Last check " + clock(last.checked_at);
  el("summary").textContent = healthy + " of " + last.members.length + " instances healthy";
  el("members").innerHTML = last.members.map((m, i) => {
    const checks = rows.filter(r => r.members[i].ready).length;
    const strip = rows.map(row => {
      const ok = row.members[i].ready;
      return `<i class="${ok ? "up":"down"}" title="${clock(row.checked_at)} · ${ok ? "Passed":"Failed"}"></i>`;
    }).join("");
    return `<section><div class="row"><h2>${m.instance}</h2><span class="pill ${m.ready?"ok":"bad"}">${m.ready?"Healthy":"Check failed"}</span></div>
    <div class="metric">${m.ready ? m.latency_ms.toFixed(1) + " <small>ms</small>" : "—"}</div>
    <div class="strip">${"<i></i>".repeat(60-rows.length)}${strip}</div>
    <div class="row"><p>${checks}/${rows.length} checks passed</p><p>Latest →</p></div></section>`;
  }).join("");
  el("legend").innerHTML = last.members.map((m,i) => `<span style="--ink:${colors[i]}">${m.instance}</span>`).join("");
  const events = [];
  rows.forEach((r,i) => r.members.forEach((m,j) => {
    if (i && rows[i-1].members[j].ready !== m.ready) {
      events.unshift(`<li><span class="pill ${m.ready?"ok":"bad"}">${m.ready?"Recovered":"Failed"}</span>${m.instance}<time>${clock(r.checked_at)}</time></li>`);
    }
  }));
  el("events").innerHTML = events.join("") || "<li>No changes in the last " + rows.length + " checks.</li>";
  el("count").textContent = events.length;
  renderChart();
}

function stale() {
  el("stream").className = "off";
  el("stream").textContent = "No live data";
  el("summary").textContent = "Monitoring connection interrupted. Current instance health is unknown.";
  el("members").replaceChildren();
  el("clock").textContent = "";
  el("caption").textContent = "History paused until the connection returns.";
}
el("range").onchange = () => { if (el("stream").className === "on") renderChart(); };
stream.onmessage = event => {
  clearTimeout(timer);
  render(JSON.parse(event.data));
  timer = setTimeout(stale, 7500);
};
stream.onerror = stale;
timer = setTimeout(stale, 7500);
