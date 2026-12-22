/* Hawa - reads api/v1/air.json and draws everything. No framework, no build. */

const state = { model: null, slug: null };

const $ = (selector) => document.querySelector(selector);

function esc(text) {
  return String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function hourLabel(hour) {
  const h = ((hour % 24) + 24) % 24;
  if (h === 0) return "12 am";
  if (h === 12) return "12 pm";
  return h < 12 ? `${h} am` : `${h - 12} pm`;
}

function shortDate(iso) {
  const [, month, day] = iso.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(day)} ${names[Number(month) - 1]}`;
}

function pickFromHash() {
  const wanted = (location.hash || "").replace("#", "");
  const city = state.model.cities.find((c) => c.slug === wanted);
  return city || state.model.cities.find((c) => c.slug === "bengaluru") || state.model.cities[0];
}

function show(city) {
  state.slug = city.slug;
  if (location.hash !== `#${city.slug}`) history.replaceState(null, "", `#${city.slug}`);

  const guide = state.model.who_24h;
  $("#city-eyebrow").textContent = `${city.name} · latest hour ${city.latest.time.slice(11, 16)}`;
  $("#value").textContent = city.latest.value;
  $("#hourline").textContent = `one hour's value, not a daily mean: the guideline below is a 24-hour average`;
  const cls = city.mean_30d > guide ? "over" : "under";
  $("#verdict").innerHTML =
    `Over ${city.days} days the mean is ${city.mean_30d} µg/m³, <span class="${cls}">${city.times_guideline_30d}×</span> the WHO 24-hour guideline of ${guide} µg/m³`;
  $("#sub").textContent =
    `The daily mean went above that line on ${city.days_above} of the last ${city.days} ` +
    `${city.days_above === 1 ? "day" : "days"}.`;

  renderPickers(city);
  renderMonth(city);
  renderHours(city);
  renderRank(city);
}

function renderPickers(active) {
  $("#pickers").innerHTML = state.model.cities
    .map((city) => {
      const over = city.mean_30d > state.model.who_24h ? " over" : "";
      return `<li><button type="button" data-slug="${esc(city.slug)}" aria-current="${city.slug === active.slug}">
        <span class="city">${esc(city.name)}</span><span class="val${over}">${city.latest.value}</span></button></li>`;
    })
    .join("");
}

function barChart({ values, labels, width, height, highlightIndex, threshold }) {
  const max = Math.max(threshold * 1.2, ...values.filter((v) => v != null));
  const pad = { top: 16, right: 8, bottom: 26, left: 34 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const step = plotW / values.length;
  const barW = Math.max(3, step * 0.62);
  const y = (v) => pad.top + plotH - (v / max) * plotH;

  const bars = values
    .map((value, index) => {
      if (value == null) return "";
      const x = pad.left + index * step + (step - barW) / 2;
      const h = Math.max(1, plotH - (y(value) - pad.top));
      const fill = index === highlightIndex ? "var(--over)" : "var(--accent)";
      const opacity = index === highlightIndex ? 1 : 0.42;
      return `<rect x="${x.toFixed(1)}" y="${y(value).toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" fill="${fill}" opacity="${opacity}" rx="1.5"></rect>`;
    })
    .join("");

  const guideY = y(threshold).toFixed(1);
  const ticks = [0, max / 2, max].map(
    (value) => `<text x="${pad.left - 6}" y="${(y(value) + 3.5).toFixed(1)}" font-size="10" fill="var(--muted)" text-anchor="end" font-family="ui-monospace,monospace">${Math.round(value)}</text>`
  ).join("");

  const xLabels = labels
    .map((label, index) => {
      if (!label) return "";
      const x = pad.left + index * step + step / 2;
      return `<text x="${x.toFixed(1)}" y="${height - 8}" font-size="10" fill="var(--muted)" text-anchor="middle" font-family="ui-monospace,monospace">${esc(label)}</text>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="bar chart">
    ${ticks}
    <line x1="${pad.left}" x2="${width - pad.right}" y1="${guideY}" y2="${guideY}" stroke="var(--over)" stroke-width="1" stroke-dasharray="4 4" opacity=".7"></line>
    ${bars}${xLabels}
  </svg>`;
}

function renderMonth(city) {
  const values = city.daily.map((day) => day.mean);
  const labels = city.daily.map((day, index) =>
    index === 0 || index === city.daily.length - 1 || index === Math.floor(city.daily.length / 2) ? shortDate(day.date) : ""
  );
  const worstIndex = values.indexOf(Math.max(...values));
  $("#month-chart").innerHTML = barChart({
    values, labels, width: 1000, height: 240, highlightIndex: worstIndex, threshold: state.model.who_24h,
  });
  const worst = city.worst_day;
  $("#month-read").innerHTML =
    `The worst day was <b>${shortDate(worst.date)}</b> at <b>${worst.mean} µg/m³</b>, ` +
    `${(worst.mean / state.model.who_24h).toFixed(1)}× the guideline. ` +
    `That bar is filled solid; the dashed line is the guideline itself.`;
}

function renderHours(city) {
  const values = city.hour_profile;
  const worst = city.worst_hour;
  const best = city.best_hour;
  const labels = values.map((_, hour) => (hour % 6 === 0 ? hourLabel(hour).replace(" ", "") : ""));
  $("#hour-chart").innerHTML = barChart({
    values, labels, width: 1000, height: 220, highlightIndex: worst.hour, threshold: state.model.who_24h,
  });
  $("#hour-read").innerHTML =
    `The highest average is around <b>${hourLabel(worst.hour)}</b> (${worst.mean} µg/m³) and the lowest around ` +
    `<b>${hourLabel(best.hour)}</b> (${best.mean}), across the same 30 days. This is one grid cell's modelled ` +
    `hourly values, not a monitor near you.`;
}

function renderRank(active) {
  const max = Math.max(...state.model.cities.map((city) => city.mean_30d));
  $("#rank-body").innerHTML = state.model.cities
    .map((city) => {
      const width = Math.round((city.mean_30d / max) * 90);
      return `<tr class="${city.slug === active.slug ? "me" : ""}">
        <td class="num">${city.rank}</td>
        <td>${esc(city.name)}</td>
        <td class="num"><span class="bar" style="width:${width}px"></span>${city.mean_30d}</td>
        <td class="num">${city.latest.value}</td>
        <td class="num">${city.days_above} / ${city.days}</td>
      </tr>`;
    })
    .join("");
}

function renderMeta(model) {
  $("#meta").textContent = `hourly PM2.5 · ${model.cities.length} Indian cities · Open-Meteo / CAMS`;
  $("#source-line").textContent =
    `Readings from the ${model.source}, pulled ${model.generated_date} for a grid cell over each city, covering ${model.window_days} days. ` +
    `${model.licence}.`;
  $("#foot-meta").textContent = `data pulled ${model.generated_at.slice(0, 16).replace("T", " ")} IST`;
}

async function start() {
  try {
    const response = await fetch("api/v1/air.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.model = await response.json();
  } catch (error) {
    $("#loading").textContent = "The data file did not load. Reload the page, or open api/v1/air.json directly.";
    return;
  }
  if (!state.model.cities.length) {
    $("#loading").textContent = "No city came back with a reading this run.";
    return;
  }
  $("#loading").hidden = true;
  ["#hero", "#month", "#hours", "#rank", "#notes"].forEach((id) => { $(id).hidden = false; });
  renderMeta(state.model);
  show(pickFromHash());

  $("#pickers").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-slug]");
    if (!button) return;
    const city = state.model.cities.find((c) => c.slug === button.dataset.slug);
    if (city) show(city);
  });
  window.addEventListener("hashchange", () => show(pickFromHash()));
}

start();
