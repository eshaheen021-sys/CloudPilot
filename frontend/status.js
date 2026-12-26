const cards = document.querySelector("#members");
const summary = document.querySelector("#summary");

async function refresh() {
  try {
    const response = await fetch("/api/status", {cache: "no-store", signal: AbortSignal.timeout(5000)});
    if (!response.ok) throw new Error("Status unavailable");
    const {members, checked_at} = await response.json();
    const count = members.filter(member => member.ready).length;
    cards.replaceChildren(...members.map(member => {
      const card = document.createElement("article");
      const name = document.createElement("strong");
      name.textContent = member.instance;
      const result = document.createElement("p");
      result.textContent = member.ready ? "Healthy · " + member.latency_ms + " ms" : "Health check failed";
      if (!member.ready) result.className = "failed";
      card.append(name, result);
      return card;
    }));
    summary.textContent = count + " of " + members.length + " healthy · Checked at " + new Date(checked_at).toLocaleTimeString();
  } catch {
    cards.replaceChildren();
    summary.textContent = "Monitoring API unavailable. Instance health is unknown.";
  } finally {
    setTimeout(refresh, 3000);
  }
}
refresh();
