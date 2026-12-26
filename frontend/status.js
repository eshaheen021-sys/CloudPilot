const $ = (id) => document.getElementById(id);

const SERVER_NAMES = ["web-01", "web-02"];

const COLORS = {
    blue: "#579bff",
    green: "#59dfb5",
    red: "#ff747f",
    muted: "#94a3b8",
    grid: "#27364b"
};

const MAX_SAMPLES = 60;
const STALE_MS = 7500;
let samples = [];
let latestMembers = [];
let staleTimer;
let lastEventKey = "";

function setDemoLink(url) {
    const link = $("demoLink");
    link.removeAttribute("href");
    link.setAttribute("aria-disabled", "true");
    if (!url) return;
    try {
        const target = new URL(url);
        if (!["http:", "https:"].includes(target.protocol) || target.username || target.password) return;
        link.href = target.href;
        link.removeAttribute("aria-disabled");
    } catch {
        // Never navigate to an invalid deployment URL.
    }
}

function formatTime(date) {
    return new Date(date).toLocaleTimeString("en-GB", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit"
    });
}


/* =========================
   Server Icon
========================= */

function serverIcon() {
    return `
        <svg class="icon" viewBox="0 0 24 24">
            <rect x="3" y="3"
                  width="18" height="7"
                  rx="2"/>
            <rect x="3" y="14"
                  width="18" height="7"
                  rx="2"/>
            <path d="M7 6.5H7.1M7 17.5H7.1"/>
        </svg>
    `;
}


/* =========================
   Service Status
========================= */

function updateServiceStatus(members, demoUrl) {
    const healthy = members.filter(
        member => member.ready
    ).length;
    const total = members.length;
    $("healthyCount").textContent =
        `${healthy} of ${total} healthy`;
    if (healthy === total) {
        $("service").className = "service online";
        $("summary").textContent = "All healthy";
    } else if (healthy > 0) {
        $("service").className = "service degraded";
        $("summary").textContent = "Degraded";
    } else {
        $("service").className = "service offline";
        $("summary").textContent = "All checks failed";
    }
    // A configured VIP stays stable. Selecting a port is only a local demo convenience.
    const index = members.findIndex(member => member.ready);
    const local = new URL("/", location.origin);
    local.port = String(8001 + index);
    setDemoLink(demoUrl || (index < 0 ? null : local.href));
}

function renderServers(members) {
    $("members").innerHTML = members.map((member, index) => {
        const healthy = member.ready;
        const state = healthy
            ? "healthy"
            : "offline";
        const statusText = healthy
            ? "Healthy"
            : "Failed";
        const latency = healthy
            ? `${member.latency_ms.toFixed(1)} ms`
            : "Check failed";
        return `
            <article class="server-card">
                <div class="server-top">
                    <div class="server-left">
                        <div class="server-icon">
                            ${serverIcon()}
                        </div>
                        <h3 class="server-name">
                            ${SERVER_NAMES[index]}
                        </h3>
                    </div>
                    <div class="server-status ${state}">
                        ${statusText}
                    </div>
                    <span class="latency ${healthy ? "" : "failed"}">
                        ${latency}
                    </span>
                </div>
                <canvas
                    class="mini-chart"
                    id="miniChart${index}">
                </canvas>
                <div class="strip" aria-hidden="true">
                    ${samples.map(row => row.values[index] === null
                        ? '<i class="down"></i>' : '<i></i>').join("")}
                </div>
                <p class="pass-count">${samples.filter(row => row.values[index] !== null).length}/${samples.length} checks passed</p>
            </article>
        `;
    }).join("");
    drawMiniCharts();

}


/* =========================
   Events
========================= */

function renderEvents(events) {
    const key = JSON.stringify(events);
    if (key === lastEventKey) return;
    lastEventKey = key;
    const container = $("events");
    container.replaceChildren();
    if (events.length === 0) {
        const empty = document.createElement("div");
        empty.className = "empty-events";
        empty.textContent =
            "No status changes in the current sample window.";
        container.appendChild(empty);
        return;
    }
    events.forEach(event => {
        const row = document.createElement("div");
        row.className = "event-row";
        const time = document.createElement("span");
        time.className = "event-time";
        time.textContent = event.time;
        const message = document.createElement("div");
        message.className = "event-message";
        const indicator = document.createElement("span");
        indicator.className =
            `event-indicator ${event.type}`;
        const text = document.createElement("span");
        text.textContent = event.message;
        message.append(indicator, text);
        row.append(time, message);
        container.appendChild(row);
    });

}


/* =========================
   Detect Server Changes
========================= */

// Every SSE frame contains the server's rolling window. Rebuild from that
// window so a reload or reconnection cannot duplicate or lose transitions.
function normalize(row) {
    if (!Array.isArray(row?.members) || !Number.isFinite(Date.parse(row.checked_at))) {
        throw new Error("Invalid sample");
    }
    const members = SERVER_NAMES.map(name => row.members.find(m => m.instance === name));
    if (!members.every(m => m && typeof m.ready === "boolean" &&
        Number.isFinite(m.latency_ms) && m.latency_ms >= 0)) {
        throw new Error("Invalid member");
    }
    return {
        time: formatTime(row.checked_at),
        members,
        values: members.map(m => m.ready ? m.latency_ms : null),
        demoUrl: row.demo_url
    };
}

function renderFrame(rows) {
    if (!Array.isArray(rows) || !rows.length) throw new Error("Empty stream");
    samples = rows.slice(-MAX_SAMPLES).map(normalize);
    const latest = samples.at(-1);
    latestMembers = latest.members;
    const events = [];
    for (let i = 1; i < samples.length; i++) {
        samples[i].members.forEach((member, j) => {
            if (member.ready === samples[i-1].members[j].ready) return;
            events.unshift({
                type: member.ready ? "recovery" : "failure",
                message: member.instance + (member.ready ? " recovered successfully" : " failed its health check"),
                time: samples[i].time
            });
        });
    }
    updateServiceStatus(latestMembers, latest.demoUrl);
    renderServers(latestMembers);
    renderEvents(events);
    drawMainChart();
    $("stream").textContent = "Live";
    $("stream").className = "live";
    $("lastChecked").textContent = "Last checked " + latest.time;
}

function setupCanvas(canvas) {
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    ctx.scale(ratio, ratio);
    return {
        ctx,
        width,
        height
    };

}


/* =========================
   Draw Chart Line
========================= */

function drawLine(
    ctx,
    values,
    color,
    left,
    top,
    width,
    height,
    maxValue
) {
    let connected = false;
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 2.5;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    values.forEach((value, index) => {
        if (value === null) {
            connected = false;
            return;
        }
        const x = values.length === 1
            ? left + width / 2
            : left + (
                index / (values.length - 1)
            ) * width;
        const y = top + height -
            (value / maxValue) * height;
        if (connected) {
            ctx.lineTo(x, y);
        } else {
            ctx.moveTo(x, y);
        }
        ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
        connected = true;
    });
    ctx.stroke();

}


/* =========================
   Mini Charts
========================= */

function drawMiniCharts() {
    latestMembers.forEach((member, index) => {
        const canvas = $(`miniChart${index}`);
        if (!canvas) return;
        const { ctx, width, height } =
            setupCanvas(canvas);
        const values = samples
            .slice(-20)
            .map(sample => sample.values[index]);
        const validValues = values.filter(
            value => value !== null
        );
        const maxValue =
            Math.max(1, ...validValues) * 1.2;
        const color = member.ready
            ? COLORS.green
            : COLORS.red;
        drawLine(
            ctx,
            values,
            color,
            4,
            5,
            width - 8,
            height - 10,
            maxValue
        );
        if (!member.ready) {
            ctx.beginPath();
            ctx.strokeStyle = COLORS.red;
            ctx.setLineDash([5, 5]);
            ctx.moveTo(width - 35, height / 2);
            ctx.lineTo(width - 4, height / 2);
            ctx.stroke();
            ctx.setLineDash([]);
        }
    });

}


/* =========================
   Main Response Chart
========================= */

function drawMainChart() {
    const canvas = $("responseChart");
    const { ctx, width, height } =
        setupCanvas(canvas);
    const range = Number($("chartRange").value);
    const currentSamples = samples.slice(-range);
    $("caption").textContent = currentSamples.length + " checks · Failed checks leave gaps";
    const padding = {
        top: 15,
        right: 15,
        bottom: 32,
        left: 60
    };
    const chartWidth =
        width - padding.left - padding.right;
    const chartHeight =
        height - padding.top - padding.bottom;
    if (chartWidth <= 0 || chartHeight <= 0) {
        return;
    }
    const values = currentSamples
        .flatMap(sample => sample.values)
        .filter(value => value !== null);
    const maxValue = Math.ceil(
        Math.max(1, ...values) * 1.2
    );
    ctx.font = '12px "Segoe UI", Arial';
    ctx.textBaseline = "middle";
    // Horizontal grid
    for (let i = 0; i <= 4; i++) {
        const y = padding.top +
            (chartHeight / 4) * i;
        const value = maxValue -
            (maxValue / 4) * i;
        ctx.beginPath();
        ctx.strokeStyle = COLORS.grid;
        ctx.lineWidth = 1;
        ctx.moveTo(padding.left, y);
        ctx.lineTo(width - padding.right, y);
        ctx.stroke();
        ctx.fillStyle = COLORS.muted;
        ctx.textAlign = "right";
        ctx.fillText(
            `${Number(value.toFixed(1))} ms`,
            padding.left - 10,
            y
        );
    }
    // Time labels
    const labelCount = Math.min(
        currentSamples.length,
        Math.max(1, Math.floor(chartWidth / 85))
    );
    for (let i = 0; i < labelCount; i++) {
        const index = labelCount === 1
            ? currentSamples.length - 1
            : Math.round(
                i * (currentSamples.length - 1) /
                (labelCount - 1)
            );
        const x = currentSamples.length === 1
            ? padding.left + chartWidth / 2
            : padding.left +
                (index / (currentSamples.length - 1))
                * chartWidth;
        ctx.fillStyle = COLORS.muted;
        ctx.textAlign = index === currentSamples.length - 1
            && currentSamples.length > 1
            ? "right"
            : "center";
        ctx.fillText(
            currentSamples[index].time,
            x,
            height - 10
        );
    }
    // Web-01
    drawLine(
        ctx,
        currentSamples.map(sample => sample.values[0]),
        COLORS.blue,
        padding.left,
        padding.top,
        chartWidth,
        chartHeight,
        maxValue
    );
    // Web-02
    drawLine(
        ctx,
        currentSamples.map(sample => sample.values[1]),
        COLORS.green,
        padding.left,
        padding.top,
        chartWidth,
        chartHeight,
        maxValue
    );

}


// Losing the monitor does not tell us that either web server stopped.
function stale() {
    clearTimeout(staleTimer);
    latestMembers = [];
    setDemoLink(null);
    $("stream").textContent = "No live data";
    $("stream").className = "";
    $("service").className = "service unknown";
    $("summary").textContent = "Status unknown";
    $("healthyCount").textContent = "Monitoring unavailable";
    $("members").innerHTML = '<div class="loading">Waiting for live monitoring data…</div>';
    $("caption").textContent = "History paused until live data returns.";
}

const stream = new EventSource("/api/live");
stream.onmessage = event => {
    try {
        renderFrame(JSON.parse(event.data));
        clearTimeout(staleTimer);
        staleTimer = setTimeout(stale, STALE_MS);
    } catch (error) {
        console.error("Invalid monitoring frame", error);
        stale();
    }
};
stream.onerror = stale;
staleTimer = setTimeout(stale, STALE_MS);

$("chartRange").addEventListener("change", () => {
    if (latestMembers.length) drawMainChart();
});
window.addEventListener("resize", () => {
    if (!latestMembers.length) return;
    drawMainChart();
    drawMiniCharts();
});
