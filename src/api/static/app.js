// Aguara dashboard frontend - vanilla JS, no framework

const EXCHANGE_BRANDS = {
  Coinbase: { color: "#0052ff", letter: "C" },
  Kraken:   { color: "#5848d6", letter: "K" },
  Bitstamp: { color: "#00b76b", letter: "B" },
  OKX:      { color: "#cccccc", letter: "O" },
  Bybit:    { color: "#f7a600", letter: "Y" },
  Gemini:   { color: "#00dcfa", letter: "G" },
};

const POLL_INTERVALS = {
  overview: 2000,
  decisions: 1500,
  positions: 3000,
  oracle: 2000,
  oracle_history: 3000,
  learner: 5000,
  history: 5000,
};

const state = {
  activeTab: "overview",
  decisionsMaxId: 0,
  decisions: [],   // newest first, capped at 200
};

// ── Tabs ─────────────────────────────────────────────────────────

function setupTabs() {
  document.querySelectorAll(".tab").forEach(btn => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      state.activeTab = tab;
      document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-panel").forEach(p => {
        p.classList.toggle("active", p.dataset.panel === tab);
      });
    });
  });
}

// ── Format helpers ───────────────────────────────────────────────

function fmtDollar(v, signed = true) {
  if (v == null || isNaN(v)) return "—";
  const sign = signed ? (v >= 0 ? "+" : "") : "";
  const abs = Math.abs(v);
  if (abs >= 1_000_000) return `${sign}$${(v/1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${sign}$${(v/1_000).toFixed(1)}K`;
  return `${sign}$${v.toFixed(0)}`;
}
function fmtPct(v, signed = true) {
  if (v == null || isNaN(v)) return "—";
  const sign = signed && v >= 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}
function fmtNumber(v) {
  if (v == null || isNaN(v)) return "—";
  return v.toLocaleString();
}
function fmtTime(ts_ms) {
  if (!ts_ms) return "—";
  const d = new Date(ts_ms);
  return d.toTimeString().slice(0, 8);
}
function fmtDate(ts_ms) {
  if (!ts_ms) return "—";
  const d = new Date(ts_ms);
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${m}-${day} ${d.toTimeString().slice(0, 8)}`;
}
function classFor(v) {
  if (v == null || isNaN(v)) return "";
  return v > 0 ? "pos" : (v < 0 ? "neg" : "dim");
}

// ── Clock ────────────────────────────────────────────────────────

function tickClock() {
  const d = new Date();
  document.getElementById("clock").textContent =
    d.toLocaleTimeString("en-GB", { hour12: false });
}
setInterval(tickClock, 1000);
tickClock();

// ── Status pill ──────────────────────────────────────────────────

let consecutiveErrors = 0;
function setStatus(state) {
  const el = document.getElementById("status-pill");
  if (state === "live") {
    el.className = "status-pill";
    el.textContent = "● LIVE";
  } else if (state === "connecting") {
    el.className = "status-pill offline";
    el.textContent = "○ CONNECTING";
  } else {
    el.className = "status-pill error";
    el.textContent = "✗ ERROR";
  }
}

// ── API client ───────────────────────────────────────────────────

async function api(path) {
  try {
    const r = await fetch(path);
    if (!r.ok) throw new Error(`${r.status}`);
    consecutiveErrors = 0;
    setStatus("live");
    return await r.json();
  } catch (e) {
    consecutiveErrors++;
    if (consecutiveErrors > 3) setStatus("error");
    return null;
  }
}

// ── Overview ─────────────────────────────────────────────────────

async function refreshOverview() {
  const d = await api("/api/overview");
  if (!d || !d.ok) return;

  const setKpi = (id, value, cls) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = value;
    el.classList.remove("pos", "neg");
    if (cls) el.classList.add(cls);
  };

  setKpi("kpi-total-pnl", fmtDollar(d.total_pnl), classFor(d.total_pnl));
  document.getElementById("kpi-total-roi").textContent =
    `${fmtPct(d.roi)} on ${fmtDollar(d.total_wagered, false)}`;

  setKpi("kpi-pnl-today", fmtDollar(d.pnl_today), classFor(d.pnl_today));
  document.getElementById("kpi-bets-today").textContent =
    `${d.bets_today} bets · ${(d.win_rate_today * 100).toFixed(0)}% WR`;

  setKpi("kpi-winrate", `${(d.win_rate * 100).toFixed(1)}%`,
         d.win_rate >= 0.5 ? "pos" : "");
  document.getElementById("kpi-winrate-today").textContent =
    `today ${(d.win_rate_today * 100).toFixed(1)}%`;

  setKpi("kpi-resolved", fmtNumber(d.total_bets));
  document.getElementById("kpi-pending").textContent =
    `${d.pending_n} pending`;

  setKpi("kpi-decisions", fmtNumber(d.decisions_today));

  setKpi("kpi-at-risk", fmtDollar(d.pending_at_risk, false));

  // Quick stats panel
  const stats = document.getElementById("overview-stats");
  if (stats) {
    stats.innerHTML = `
      <div class="kv-row"><span>Total wagered</span><span>${fmtDollar(d.total_wagered, false)}</span></div>
      <div class="kv-row"><span>Total bets</span><span>${fmtNumber(d.total_bets)}</span></div>
      <div class="kv-row"><span>Wins</span><span>${fmtNumber(d.total_wins)}</span></div>
      <div class="kv-row"><span>Win rate</span><span class="${d.win_rate >= 0.5 ? "pos" : ""}">${(d.win_rate * 100).toFixed(1)}%</span></div>
      <div class="kv-row"><span>Total ROI</span><span class="${classFor(d.roi)}">${fmtPct(d.roi)}</span></div>
      <div class="kv-row"><span>Pending bets</span><span>${d.pending_n}</span></div>
      <div class="kv-row"><span>Capital at risk</span><span>${fmtDollar(d.pending_at_risk, false)}</span></div>
    `;
  }
}

// ── Decisions feed ───────────────────────────────────────────────

async function refreshDecisions() {
  // Always do a full fetch (limit 100 = plenty for the visible feed).
  // Dedupe by id and merge into state. Always re-render.
  const d = await api(`/api/decisions?limit=100`);
  if (!d || !d.ok) return;

  const incoming = d.decisions || [];
  if (incoming.length > 0) {
    // Build a map of existing by id for fast lookup
    const byId = new Map(state.decisions.map(x => [x.id, x]));
    let added = 0;
    for (const item of incoming) {
      if (!byId.has(item.id)) {
        byId.set(item.id, item);
        added++;
      }
    }
    if (added > 0 || state.decisions.length === 0) {
      // Sort newest first
      state.decisions = Array.from(byId.values())
        .sort((a, b) => b.id - a.id)
        .slice(0, 200);
    }
  }

  const tbody = document.getElementById("decisions-tbody");
  if (state.decisions.length === 0) {
    tbody.innerHTML = '<tr><td colspan="10" class="empty">waiting for first decision…</td></tr>';
    return;
  }

  // Track new ids since last render to fade them in
  const prevSeen = state._lastRenderedIds || new Set();
  const newSeen = new Set(state.decisions.map(d => d.id));
  state._lastRenderedIds = newSeen;

  tbody.innerHTML = state.decisions.map((row) => {
    const isNew = !prevSeen.has(row.id) && prevSeen.size > 0;
    const action = (row.action || "?").replace("_", " ");
    const stake = row.stake ? `$${row.stake.toFixed(0)}` : "—";
    const variant = row.variant || "legacy";
    const vColor = VARIANT_COLORS[variant] || VARIANT_COLORS.unknown;
    const variantPill = `<span class="variant-pill" style="background:${vColor}22;color:${vColor};border-color:${vColor}66;">${variant.slice(0,4).toUpperCase()}</span>`;
    return `
      <tr class="${isNew ? "fade-in" : ""}">
        <td class="dim">${fmtTime(row.ts_ms)}</td>
        <td>${variantPill}</td>
        <td><span class="dim">${row.coin || "?"}/${row.duration || "?"}</span> ${(row.slug || "").slice(-10)}</td>
        <td><span class="action ${row.action || ""}">${action}</span></td>
        <td class="num">${(row.lr_p ?? 0).toFixed(3)}</td>
        <td class="num">${(row.xgb_p ?? 0).toFixed(3)}</td>
        <td class="num">${(row.ens_p ?? 0).toFixed(3)}</td>
        <td class="num">${(row.fav_prob ?? 0).toFixed(3)}</td>
        <td class="num">${stake}</td>
        <td class="dim">${row.reason || ""}</td>
      </tr>
    `;
  }).join("");

  document.getElementById("decisions-count").textContent =
    `${state.decisions.length} events`;
}

// ── Oracle ───────────────────────────────────────────────────────

async function refreshOracle() {
  const d = await api("/api/oracle");
  if (!d || !d.ok) return;

  document.getElementById("oracle-syn-price").textContent =
    `$${(d.synthetic_price ?? 0).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
  document.getElementById("oracle-syn-sources").textContent =
    `${d.synthetic_n_ok}/${d.synthetic_n_total ?? 6}`;
  document.getElementById("oracle-syn-spread").textContent =
    `${(d.synthetic_spread_bps ?? 0).toFixed(1)} bps`;
  document.getElementById("oracle-syn-updated").textContent =
    fmtTime(d.timestamp_ms);

  document.getElementById("oracle-binance-price").textContent =
    d.binance_price ? `$${d.binance_price.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}` : "—";

  const dev = d.binance_vs_synthetic_bps;
  const devEl = document.getElementById("oracle-deviation");
  devEl.textContent = dev != null ? `${dev >= 0 ? "+" : ""}${dev.toFixed(1)} bps vs synthetic` : "—";
  devEl.className = "oracle-deviation " + classFor(dev);

  document.getElementById("oracle-onchain-price").textContent =
    d.onchain_chainlink_price ? `$${d.onchain_chainlink_price.toLocaleString(undefined, {maximumFractionDigits: 2})}` : "—";
  document.getElementById("oracle-onchain-age").textContent =
    d.onchain_chainlink_age_s != null ? `${Math.floor(d.onchain_chainlink_age_s)}s ago` : "—";

  // Exchange grid
  const grid = document.getElementById("exchange-grid");
  const raw = d.synthetic_raw_prices || {};
  const ok = d.synthetic_raw_ok || {};
  const ordered = ["Coinbase", "Kraken", "Bitstamp", "OKX", "Bybit", "Gemini"];
  grid.innerHTML = ordered.map(ex => {
    const brand = EXCHANGE_BRANDS[ex] || { color: "#888", letter: "?" };
    const price = raw[ex];
    const isOk = ok[ex];
    if (!isOk || price == null) {
      return `
        <div class="exchange-card offline">
          <div class="exchange-badge" style="background:${brand.color};">${brand.letter}</div>
          <div class="exchange-info">
            <div class="exchange-name">${ex}</div>
            <div class="exchange-price">offline</div>
          </div>
        </div>
      `;
    }
    const dev = (price - d.synthetic_price) / d.synthetic_price * 10_000;
    const devClass = classFor(dev);
    return `
      <div class="exchange-card">
        <div class="exchange-badge" style="background:${brand.color};">${brand.letter}</div>
        <div class="exchange-info">
          <div class="exchange-name">${ex}</div>
          <div class="exchange-price">$${price.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}</div>
          <div class="exchange-dev ${devClass}">${dev >= 0 ? "+" : ""}${dev.toFixed(1)} bps</div>
        </div>
      </div>
    `;
  }).join("");
}

// ── Variants (A/B comparison) ────────────────────────────────────

const VARIANT_COLORS = {
  conservative:    "#1447e6",  // blue   — tight, careful
  moderate:        "#facc15",  // yellow — balanced
  super_aggressive:"#ff6568",  // red    — maximum activity
  aggressive:      "#facc15",  // legacy alias
  legacy:          "#a1a1a1",
  unknown:         "#5a6878",
  "pre-variant":   "#5a6878",
};

// Static config cached in-memory (refreshed every 60s)
let variantConfigs = {};

async function refreshVariantConfigs() {
  const d = await api("/api/variant-config");
  if (d && d.ok) variantConfigs = d.variants || {};
}

function variantConfigHTML(variantName) {
  const c = variantConfigs[variantName];
  if (!c) return '';
  const k = c.kelly || {};
  const lines = [
    ['Kelly fraction',  (k.kelly_fraction ?? 0).toFixed(2)],
    ['Base / max stake', `$${(k.base_stake ?? 0).toFixed(0)} / $${(k.max_stake ?? 0).toFixed(0)}`],
    ['Min stake',       `$${(k.min_stake ?? 0).toFixed(0)}`],
    ['Min edge',        `${((k.min_edge ?? 0)*100).toFixed(1)}%`],
    ['Bandit threshold', (c.bandit_threshold ?? 0).toFixed(2)],
    ['Gate offset',     (c.gate_offset ?? 0).toFixed(2)],
    ['Heuristic min',   `${c.heuristic_min_bps ?? 0} bps`],
    ['Flat fallback',   c.heuristic_flat_fallback ? 'yes' : 'no'],
  ];
  const rows = lines.map(([k2, v2]) =>
    `<div class="kv-row"><span>${k2}</span><span>${v2}</span></div>`
  ).join('');
  return `
    <div class="variant-section">
      <div class="variant-section-label">CONFIG</div>
      <div class="variant-description">${c.description || ''}</div>
      <div class="kv-list">${rows}</div>
    </div>
  `;
}

async function refreshVariants() {
  // Fetch config + live stats in parallel
  await refreshVariantConfigs();
  const d = await api("/api/variants");
  if (!d || !d.ok) return;
  const grid = document.getElementById("variants-grid");

  // Build a unified list: every defined variant + any unexpected ones from data
  const definedVariants = Object.keys(variantConfigs);
  const observedVariants = (d.variants || []).map(v => v.variant);
  const allVariants = Array.from(new Set([...definedVariants, ...observedVariants]));

  // Sort: conservative, moderate, super_aggressive first, then anything else
  const order = ["conservative", "moderate", "super_aggressive"];
  allVariants.sort((a, b) => {
    const ai = order.indexOf(a);
    const bi = order.indexOf(b);
    if (ai === -1 && bi === -1) return a.localeCompare(b);
    if (ai === -1) return 1;
    if (bi === -1) return -1;
    return ai - bi;
  });

  if (allVariants.length === 0) {
    grid.innerHTML = '<div class="empty">no variant data yet…</div>';
    return;
  }

  const statsByVariant = {};
  for (const v of (d.variants || [])) statsByVariant[v.variant] = v;
  const fmt = fmtDollar;

  grid.innerHTML = allVariants.map(name => {
    const v = statsByVariant[name] || {
      variant: name, bets_resolved: 0, bets_pending: 0,
      wins: 0, losses: 0, win_rate: 0, wagered: 0, pnl: 0, roi: 0,
      decisions_total: 0, decisions_by_action: {}, by_strategy: {},
    };
    const color = VARIANT_COLORS[name] || VARIANT_COLORS.unknown;
    const pnlClass = classFor(v.pnl);
    const wrClass = v.win_rate >= 0.5 ? "pos" : (v.bets_resolved > 0 ? "neg" : "dim");

    const actions = v.decisions_by_action || {};
    const actionRows = Object.entries(actions).sort((a,b) => b[1]-a[1]).map(([a, n]) =>
      `<div class="kv-row"><span>${a.replace("_", " ")}</span><span>${n}</span></div>`
    ).join("");

    const strats = v.by_strategy || {};
    const stratRows = Object.entries(strats).map(([k, s]) => {
      const wr = s.n > 0 ? (s.wins / s.n * 100).toFixed(0) + "%" : "—";
      const sPnlCls = classFor(s.pnl);
      return `<div class="kv-row"><span>${k}</span><span>${s.n} bets · ${wr} WR · <span class="${sPnlCls}">${fmt(s.pnl)}</span></span></div>`;
    }).join("");

    return `
      <div class="variant-card" style="border-left: 4px solid ${color};">
        <div class="variant-header">
          <span class="variant-name" style="color:${color};">${name.toUpperCase().replace("_", " ")}</span>
          <span class="variant-status ${pnlClass}">${fmt(v.pnl)}</span>
        </div>
        <div class="variant-kpis">
          <div class="variant-kpi">
            <div class="variant-kpi-label">ROI</div>
            <div class="variant-kpi-value ${classFor(v.roi)}">${v.roi >= 0 ? "+" : ""}${v.roi.toFixed(1)}%</div>
          </div>
          <div class="variant-kpi">
            <div class="variant-kpi-label">Win rate</div>
            <div class="variant-kpi-value ${wrClass}">${(v.win_rate * 100).toFixed(1)}%</div>
          </div>
          <div class="variant-kpi">
            <div class="variant-kpi-label">Bets</div>
            <div class="variant-kpi-value">${v.bets_resolved}<span class="dim" style="font-size:0.7em;"> / ${v.bets_pending}p</span></div>
          </div>
          <div class="variant-kpi">
            <div class="variant-kpi-label">Wagered</div>
            <div class="variant-kpi-value">${fmt(v.wagered)}</div>
          </div>
        </div>
        ${variantConfigHTML(name)}
        <div class="variant-section">
          <div class="variant-section-label">DECISIONS (${v.decisions_total})</div>
          <div class="kv-list">${actionRows || '<div class="dim" style="font-size:0.75rem;">no decisions yet</div>'}</div>
        </div>
        <div class="variant-section">
          <div class="variant-section-label">BY STRATEGY</div>
          <div class="kv-list">${stratRows || '<div class="dim" style="font-size:0.75rem;">no resolved bets yet</div>'}</div>
        </div>
      </div>
    `;
  }).join("");
}

// ── Oracle history chart ─────────────────────────────────────────

let oracleChart = null;

function ensureOracleChart() {
  if (oracleChart) return oracleChart;
  const ctx = document.getElementById("oracle-chart");
  if (!ctx || typeof Chart === "undefined") return null;

  oracleChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: [],
      datasets: [
        {
          label: "Synthetic CL",
          data: [],
          borderColor: "#1447e6",
          backgroundColor: "rgba(20,71,230,0.08)",
          borderWidth: 2,
          tension: 0.2,
          pointRadius: 0,
          yAxisID: "y",
        },
        {
          label: "Binance",
          data: [],
          borderColor: "#00bb7f",
          backgroundColor: "rgba(0,187,127,0.05)",
          borderWidth: 1.5,
          tension: 0.2,
          pointRadius: 0,
          yAxisID: "y",
        },
        {
          label: "On-chain CL",
          data: [],
          borderColor: "#a1a1a1",
          borderWidth: 1.2,
          borderDash: [4, 4],
          tension: 0.0,
          pointRadius: 0,
          yAxisID: "y",
        },
        {
          label: "Polymarket fav (P)",
          data: [],
          borderColor: "#facc15",
          backgroundColor: "rgba(250,204,21,0.05)",
          borderWidth: 1.8,
          tension: 0.3,
          pointRadius: 0,
          yAxisID: "y2",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "top",
          align: "end",
          labels: {
            color: "#a1a1a1",
            font: { family: "Geist Mono, monospace", size: 11 },
            boxWidth: 18, boxHeight: 2, padding: 14,
          },
        },
        tooltip: {
          backgroundColor: "#111113",
          borderColor: "rgba(255,255,255,0.1)",
          borderWidth: 1,
          titleColor: "#fafafa",
          bodyColor: "#a1a1a1",
          titleFont: { family: "Geist Mono, monospace", size: 11 },
          bodyFont: { family: "Geist Mono, monospace", size: 11 },
          callbacks: {
            label: (ctx) => {
              if (ctx.dataset.yAxisID === "y2") {
                return `${ctx.dataset.label}: ${ctx.parsed.y.toFixed(3)}`;
              }
              return `${ctx.dataset.label}: $${ctx.parsed.y.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
            },
          },
        },
      },
      scales: {
        x: {
          ticks: {
            color: "#5a6878",
            font: { family: "Geist Mono, monospace", size: 10 },
            maxRotation: 0, autoSkip: true, maxTicksLimit: 8,
          },
          grid: { color: "rgba(255,255,255,0.04)" },
        },
        y: {
          position: "left",
          ticks: {
            color: "#a1a1a1",
            font: { family: "Geist Mono, monospace", size: 10 },
            callback: (v) => "$" + v.toLocaleString(undefined, {maximumFractionDigits: 0}),
          },
          grid: { color: "rgba(255,255,255,0.06)" },
        },
        y2: {
          position: "right",
          min: 0, max: 1,
          ticks: {
            color: "#facc15",
            font: { family: "Geist Mono, monospace", size: 10 },
            callback: (v) => v.toFixed(2),
          },
          grid: { display: false },
        },
      },
    },
  });
  return oracleChart;
}

async function refreshOracleHistory() {
  const d = await api("/api/oracle/history?minutes=10");
  if (!d || !d.ok) return;
  const chart = ensureOracleChart();
  if (!chart) return;

  const samples = d.samples || [];
  const status = document.getElementById("oracle-history-status");
  if (status) status.textContent = `${samples.length} samples · last 10 min`;

  if (samples.length === 0) return;

  const labels = samples.map(s => {
    const dt = new Date(s.ts_ms);
    return dt.toTimeString().slice(0, 8);
  });

  chart.data.labels = labels;
  chart.data.datasets[0].data = samples.map(s => s.synthetic);
  chart.data.datasets[1].data = samples.map(s => s.binance);
  chart.data.datasets[2].data = samples.map(s => s.onchain);
  chart.data.datasets[3].data = samples.map(s => s.polymarket_fav);
  chart.update("none");
}

// ── Positions ────────────────────────────────────────────────────

// Track which positions are expanded
const expandedPositions = new Set();

function togglePosition(id) {
  if (expandedPositions.has(id)) {
    expandedPositions.delete(id);
  } else {
    expandedPositions.add(id);
  }
  refreshPositions();
}
window.togglePosition = togglePosition;

function renderPositionDetail(p) {
  const f = p.features || {};
  const has_prices = f.entry_binance_price != null || f.entry_synthetic_cl_price != null;
  if (!has_prices) {
    return `<div class="detail-empty">No price snapshot recorded for this bet (placed before logging fix).</div>`;
  }

  const fmt = (v) => v == null ? "—" : `$${v.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
  const fmtBps = (v) => v == null ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(1)} bps`;

  // Compute Binance move in bps during the bet
  let binMove = null;
  if (f.entry_binance_price != null && f.exit_binance_price != null && f.entry_binance_price > 0) {
    binMove = ((f.exit_binance_price - f.entry_binance_price) / f.entry_binance_price) * 10000;
  }
  // Synthetic move
  let synMove = null;
  if (f.entry_synthetic_cl_price != null && f.exit_synthetic_cl_price != null && f.entry_synthetic_cl_price > 0) {
    synMove = ((f.exit_synthetic_cl_price - f.entry_synthetic_cl_price) / f.entry_synthetic_cl_price) * 10000;
  }
  // Did the move agree with our bet direction?
  let verdict = "—";
  let verdictClass = "dim";
  if (binMove != null) {
    const movedUp = binMove > 0;
    const betUp = p.side === "Up";
    const agreed = movedUp === betUp;
    if (Math.abs(binMove) < 1) {
      verdict = `flat (${fmtBps(binMove)})`;
      verdictClass = "dim";
    } else if (agreed) {
      verdict = `binance moved ${fmtBps(binMove)} → ${p.side}, in our favor`;
      verdictClass = "pos";
    } else {
      verdict = `binance moved ${fmtBps(binMove)}, AGAINST our ${p.side} bet`;
      verdictClass = "neg";
    }
  }

  // Spot return at decision time
  const spot60 = f.spot_return_60s;
  const spot300 = f.spot_return_300s;

  return `
    <div class="bet-detail">
      <div class="bet-detail-grid">
        <div class="bet-detail-col">
          <div class="bet-detail-label">ENTRY (decision time)</div>
          <div class="bet-detail-row"><span>Binance</span><span>${fmt(f.entry_binance_price)}</span></div>
          <div class="bet-detail-row"><span>Synthetic CL</span><span>${fmt(f.entry_synthetic_cl_price)}</span></div>
          <div class="bet-detail-row"><span>On-chain CL</span><span>${fmt(f.entry_onchain_chainlink_price)}</span></div>
          <div class="bet-detail-row"><span>On-chain age</span><span>${f.entry_onchain_chainlink_age_s != null ? Math.floor(f.entry_onchain_chainlink_age_s) + "s" : "—"}</span></div>
          <div class="bet-detail-row"><span>Fill price (ask)</span><span>${f.fill_price != null ? "$" + f.fill_price.toFixed(4) : "—"}</span></div>
          <div class="bet-detail-row"><span>Shares</span><span>${f.shares_bought != null ? f.shares_bought.toFixed(2) : "—"}</span></div>
          <div class="bet-detail-row"><span>Decision @</span><span>${f.decision_t_secs != null ? "t+" + f.decision_t_secs + "s of 5min" : "—"}</span></div>
        </div>
        <div class="bet-detail-col">
          <div class="bet-detail-label">EXIT (resolution)</div>
          <div class="bet-detail-row"><span>Binance</span><span>${fmt(f.exit_binance_price)}</span></div>
          <div class="bet-detail-row"><span>Synthetic CL</span><span>${fmt(f.exit_synthetic_cl_price)}</span></div>
          <div class="bet-detail-row"><span>On-chain CL</span><span>${fmt(f.exit_onchain_chainlink_price)}</span></div>
          <div class="bet-detail-row"><span>Up won?</span><span>${f.exit_resolution_up_won === true ? "yes" : f.exit_resolution_up_won === false ? "no" : "—"}</span></div>
        </div>
        <div class="bet-detail-col">
          <div class="bet-detail-label">MOVE DURING BET</div>
          <div class="bet-detail-row"><span>Binance Δ</span><span class="${binMove != null ? classFor(binMove) : ''}">${fmtBps(binMove)}</span></div>
          <div class="bet-detail-row"><span>Synthetic Δ</span><span class="${synMove != null ? classFor(synMove) : ''}">${fmtBps(synMove)}</span></div>
          <div class="bet-detail-row"><span>spot_60s</span><span>${spot60 != null ? fmtBps(spot60 * 10000) : "—"}</span></div>
          <div class="bet-detail-row"><span>spot_300s</span><span>${spot300 != null ? fmtBps(spot300 * 10000) : "—"}</span></div>
        </div>
      </div>
      <div class="bet-verdict ${verdictClass}">
        ${verdict}
      </div>
    </div>
  `;
}

async function refreshPositions() {
  const d = await api("/api/positions?limit=50");
  if (!d || !d.ok) return;
  const tbody = document.getElementById("positions-tbody");
  if (!d.positions || d.positions.length === 0) {
    tbody.innerHTML = '<tr><td colspan="10" class="empty">no bets yet</td></tr>';
    return;
  }
  const rows = [];
  for (const p of d.positions) {
    const pnl = p.realized_pnl;
    const pnlClass = classFor(pnl);
    const isExpanded = expandedPositions.has(p.id);
    const arrow = isExpanded ? "▼" : "▶";
    rows.push(`
      <tr class="position-row" onclick="togglePosition(${p.id})" style="cursor: pointer;">
        <td class="dim"><span class="dim" style="display:inline-block;width:1.2em;">${arrow}</span>${fmtDate(p.timestamp_ms)}</td>
        <td>${(p.market_slug || "").slice(-22)}</td>
        <td>${p.coin || "?"}</td>
        <td>${p.duration || "?"}</td>
        <td class="num">${(p.predicted_prob ?? 0).toFixed(3)}</td>
        <td class="num">${(p.market_price ?? 0).toFixed(3)}</td>
        <td class="num">$${(p.stake ?? 0).toFixed(0)}</td>
        <td>${p.side || "?"}</td>
        <td class="dim">${p.status}</td>
        <td class="num ${pnlClass}">${pnl != null ? fmtDollar(pnl) : "—"}</td>
      </tr>
    `);
    if (isExpanded) {
      rows.push(`<tr class="position-detail-row"><td colspan="10">${renderPositionDetail(p)}</td></tr>`);
    }
  }
  tbody.innerHTML = rows.join("");
}

// ── Learner ──────────────────────────────────────────────────────

async function refreshLearner() {
  const d = await api("/api/learner");
  if (!d || !d.ok) return;

  // Bandit
  const banditTbody = document.getElementById("bandit-tbody");
  const stats = (d.bandit && d.bandit.stats) || [];
  if (stats.length === 0) {
    banditTbody.innerHTML = '<tr><td colspan="4" class="empty">no trials yet</td></tr>';
  } else {
    banditTbody.innerHTML = stats.map(t => {
      const wr = t.trials > 0 ? (t.win_rate * 100).toFixed(1) + "%" : "—";
      return `
        <tr>
          <td>${t.range}</td>
          <td class="num">${t.trials}</td>
          <td class="num ${t.win_rate >= 0.5 ? "pos" : ""}">${wr}</td>
          <td class="num dim">${t.alpha.toFixed(0)} / ${t.beta.toFixed(0)}</td>
        </tr>
      `;
    }).join("");
  }

  // Kelly
  const k = d.kelly || {};
  const kellyEl = document.getElementById("kelly-stats");
  kellyEl.innerHTML = `
    <div class="kv-row"><span>Calibration ratio</span><span>${(k.calibration_ratio ?? 0).toFixed(3)}</span></div>
    <div class="kv-row"><span>Rolling accuracy</span><span>${(k.rolling_accuracy ?? 0).toFixed(3)}</span></div>
    <div class="kv-row"><span>Rolling Brier</span><span>${(k.rolling_brier ?? 0).toFixed(4)}</span></div>
    <div class="kv-row"><span>Window samples</span><span>${k.calibration_samples ?? 0}</span></div>
    <div class="kv-row"><span>Total bets</span><span>${k.total_bets ?? 0}</span></div>
    <div class="kv-row"><span>Total P&L</span><span class="${classFor(k.total_pnl)}">${fmtDollar(k.total_pnl)}</span></div>
  `;
}

// ── History ──────────────────────────────────────────────────────

async function refreshHistory() {
  const d = await api("/api/audit?limit=200");
  if (!d || !d.ok) return;
  const tbody = document.getElementById("history-tbody");
  if (!d.events || d.events.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="empty">no events yet</td></tr>';
    return;
  }
  tbody.innerHTML = d.events.map(ev => {
    const payloadStr = Object.keys(ev.payload || {}).length
      ? JSON.stringify(ev.payload).slice(0, 120)
      : "";
    return `
      <tr>
        <td class="dim">${fmtTime(ev.ts_ms)}</td>
        <td class="dim">${ev.level}</td>
        <td>${ev.event}</td>
        <td class="dim">${payloadStr}</td>
      </tr>
    `;
  }).join("");
}

// ── Polling loops ────────────────────────────────────────────────

function startPolling() {
  refreshOverview(); setInterval(refreshOverview, POLL_INTERVALS.overview);
  refreshDecisions(); setInterval(refreshDecisions, POLL_INTERVALS.decisions);
  refreshVariants(); setInterval(refreshVariants, 3000);
  refreshOracle(); setInterval(refreshOracle, POLL_INTERVALS.oracle);
  refreshOracleHistory(); setInterval(refreshOracleHistory, POLL_INTERVALS.oracle_history);
  refreshPositions(); setInterval(refreshPositions, POLL_INTERVALS.positions);
  refreshLearner(); setInterval(refreshLearner, POLL_INTERVALS.learner);
  refreshHistory(); setInterval(refreshHistory, POLL_INTERVALS.history);
}

// ── Boot ─────────────────────────────────────────────────────────

setupTabs();
setStatus("connecting");
startPolling();
