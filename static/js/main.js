const formatNumber = (value) => new Intl.NumberFormat().format(value || 0);

const chartDefaults = {
  plugins: {
    legend: {
      labels: {
        color: "#f5f7fb",
      },
    },
  },
  scales: {
    x: {
      ticks: { color: "#9aa4b2" },
      grid: { color: "rgba(255,255,255,0.06)" },
    },
    y: {
      ticks: { color: "#9aa4b2" },
      grid: { color: "rgba(255,255,255,0.06)" },
    },
  },
};

let trendChart;
let comparisonChart;

async function fetchJson(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

async function loadDashboard() {
  const root = document.querySelector("[data-dashboard-root]");
  const selector = document.getElementById("game-selector");
  const startInput = document.getElementById("start-date");
  const endInput = document.getElementById("end-date");
  const applyButton = document.getElementById("apply-range");
  const rangeLabel = document.querySelector("[data-range-label]");
  const rangeMeta = document.querySelector("[data-range-meta]");
  const trendCanvas = document.getElementById("trendChart");
  const comparisonCanvas = document.getElementById("comparisonChart");
  if (!root || !selector || !trendCanvas || !comparisonCanvas || !startInput || !endInput || !applyButton) {
    return;
  }

  const buildQuery = () => {
    const params = new URLSearchParams();
    if (startInput.value) {
      params.set("start_date", startInput.value);
    }
    if (endInput.value) {
      params.set("end_date", endInput.value);
    }
    const query = params.toString();
    return query ? `?${query}` : "";
  };

  const renderComparison = (comparison) => {
    const labels = comparison.map((game) => game.name);
    const values = comparison.map((game) => Math.round(game.average));
    if (comparisonChart) {
      comparisonChart.destroy();
    }
    comparisonChart = new Chart(comparisonCanvas, {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: "Average Player Count",
          data: values,
          borderRadius: 10,
          backgroundColor: "rgba(59, 130, 246, 0.75)",
        }],
      },
      options: {
        ...chartDefaults,
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          ...chartDefaults.scales,
          y: {
            ...chartDefaults.scales.y,
            type: "logarithmic",
          },
        },
      },
    });
  };

  const renderStats = (analysis) => {
    document.querySelector('[data-stat="average"]').textContent = formatNumber(Math.round(analysis.average));
    document.querySelector('[data-stat="max"]').textContent = formatNumber(analysis.max);
    document.querySelector('[data-stat="min"]').textContent = formatNumber(analysis.min);
    document.querySelector('[data-stat="trend"]').textContent = analysis.trend;
    const hasRange = analysis.start_date || analysis.end_date;
    const start = analysis.start_date || "start";
    const end = analysis.end_date || "latest";
    rangeLabel.textContent = hasRange
      ? `Showing ${start} to ${end}`
      : "Showing full tracked range";
    rangeMeta.textContent = `${analysis.count} data point${analysis.count === 1 ? "" : "s"} in view.`;
  };

  const renderTrend = (analysis) => {
    const labels = analysis.series.map((item) => item.recorded_at.slice(5, 10));
    const values = analysis.series.map((item) => item.player_count);
    if (trendChart) {
      trendChart.destroy();
    }
    trendChart = new Chart(trendCanvas, {
      type: "line",
      data: {
        labels,
        datasets: [{
          label: `${analysis.game.name} Players`,
          data: values,
          fill: true,
          tension: 0.35,
          borderColor: "#60a5fa",
          backgroundColor: "rgba(59, 130, 246, 0.18)",
          pointRadius: 2,
        }],
      },
      options: {
        ...chartDefaults,
        responsive: true,
        maintainAspectRatio: false,
      },
    });
  };

  const refreshGame = async () => {
    const query = buildQuery();
    const analysis = await fetchJson(`/api/analysis/${selector.value}${query}`);
    const comparison = await fetchJson(`/api/comparison${query}`);
    renderStats(analysis);
    renderTrend(analysis);
    renderComparison(comparison);
  };

  const initialAnalysis = await fetchJson(`/api/analysis/${selector.value}`);
  if (initialAnalysis.series.length) {
    startInput.value = initialAnalysis.series[0].recorded_at.slice(0, 10);
    endInput.value = initialAnalysis.series[initialAnalysis.series.length - 1].recorded_at.slice(0, 10);
  }
  await refreshGame();
  selector.addEventListener("change", refreshGame);
  applyButton.addEventListener("click", refreshGame);
}

function initHistoryTable() {
  const table = document.getElementById("history-table");
  const search = document.getElementById("history-search");
  const gameFilter = document.getElementById("history-game-filter");
  if (!table || !search || !gameFilter) {
    return;
  }

  const tbody = table.querySelector("tbody");
  let rows = Array.from(tbody.querySelectorAll("tr"));
  let sortState = { key: "recorded_at", asc: false };

  const applyFilters = () => {
    const term = search.value.trim().toLowerCase();
    const game = gameFilter.value.toLowerCase();

    rows.forEach((row) => {
      const cells = Array.from(row.children).map((cell) => cell.textContent.toLowerCase());
      const matchesSearch = !term || cells.some((value) => value.includes(term));
      const matchesGame = !game || cells[0] === game;
      row.style.display = matchesSearch && matchesGame ? "" : "none";
    });
  };

  const sortRows = (key) => {
    const headers = ["game_name", "genre", "platform", "player_count", "recorded_at"];
    const index = headers.indexOf(key);
    sortState.asc = sortState.key === key ? !sortState.asc : key !== "recorded_at";
    sortState.key = key;

    rows.sort((a, b) => {
      const aCell = a.children[index];
      const bCell = b.children[index];
      const aValue = aCell.dataset.value || aCell.textContent.trim();
      const bValue = bCell.dataset.value || bCell.textContent.trim();
      const numeric = key === "player_count";
      const comparison = numeric
        ? Number(aValue) - Number(bValue)
        : aValue.localeCompare(bValue);
      return sortState.asc ? comparison : -comparison;
    });

    rows.forEach((row) => tbody.appendChild(row));
    applyFilters();
  };

  table.querySelectorAll("th[data-sort]").forEach((header) => {
    header.addEventListener("click", () => sortRows(header.dataset.sort));
  });

  search.addEventListener("input", applyFilters);
  gameFilter.addEventListener("change", applyFilters);
}

async function initForms() {
  const gameForm = document.getElementById("game-form");
  const statForm = document.getElementById("stat-form");
  if (!gameForm && !statForm) {
    return;
  }

  const setMessage = (key, message, type) => {
    const target = document.querySelector(`[data-form-message="${key}"]`);
    if (!target) {
      return;
    }
    target.textContent = message;
    target.className = `form-message ${type}`;
  };

  if (gameForm) {
    gameForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = Object.fromEntries(new FormData(gameForm).entries());
      try {
        const game = await fetchJson("/api/games", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        setMessage("game", `${game.name} added successfully.`, "success");
        gameForm.reset();

        const select = document.getElementById("stat-game-select");
        if (select) {
          const option = new Option(game.name, game.id);
          select.add(option);
          select.value = game.id;
        }
      } catch (error) {
        setMessage("game", error.message, "error");
      }
    });
  }

  if (statForm) {
    const recordedInput = statForm.querySelector('input[name="recorded_at"]');
    if (recordedInput && !recordedInput.value) {
      recordedInput.value = new Date(Date.now() - new Date().getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16);
    }

    statForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const payload = Object.fromEntries(new FormData(statForm).entries());
      payload.recorded_at = new Date(payload.recorded_at).toISOString();
      try {
        await fetchJson("/api/stats", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        setMessage("stat", "Statistic saved successfully.", "success");
        statForm.reset();
      } catch (error) {
        setMessage("stat", error.message, "error");
      }
    });
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  try {
    await loadDashboard();
    initHistoryTable();
    await initForms();
  } catch (error) {
    console.error(error);
  }
});
