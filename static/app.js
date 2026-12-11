(() => {
  "use strict";

  const THEME_KEY = "b3-p2c-color-scheme";
  const PY_KEYWORDS = new Set([
    "False", "None", "True", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
  ]);

  const state = {
    config: null,
    notebooks: [],
    activeId: null,
    notebook: null,
    runs: [],
    baselineRun: null,
    selectedRunId: null,
    events: [],
    currentParams: {},
    jsonParamsMode: false,
    editAlgoMode: false,
    eventSource: null,
    pollTimer: null,
    rerunning: false,
  };

  const $ = (id) => document.getElementById(id);

  const els = {
    sidebar: $("sidebar"),
    sidebarToggle: $("sidebar-toggle"),
    drawerBackdrop: $("drawer-backdrop"),
    themeToggle: $("theme-toggle"),
    newNotebookBtn: $("new-notebook-btn"),
    authPill: $("auth-pill"),
    notebookCount: $("notebook-count"),
    notebookList: $("notebook-list"),
    paperForm: $("paper-form"),
    paperInput: $("paper-input"),
    repairAttempts: $("repair-attempts"),
    searchArxivBtn: $("search-arxiv-btn"),
    reproduceBtn: $("reproduce-btn"),
    searchTray: $("search-tray"),
    searchTrayTitle: $("search-tray-title"),
    closeSearchTray: $("close-search-tray"),
    searchResultsGrid: $("search-results-grid"),
    alertBanner: $("alert-banner"),
    alertCode: $("alert-code"),
    alertText: $("alert-text"),
    dismissAlert: $("dismiss-alert"),
    welcomeView: $("welcome-view"),
    quickpicksGrid: $("quickpicks-grid"),
    notebookView: $("notebook-view"),
    nbArxivId: $("nb-arxiv-id"),
    nbStatusBadge: $("nb-status-badge"),
    nbRepairBadge: $("nb-repair-badge"),
    nbPublished: $("nb-published"),
    nbTitle: $("nb-title"),
    nbAuthors: $("nb-authors"),
    nbCategories: $("nb-categories"),
    nbAbsLink: $("nb-abs-link"),
    nbPdfLink: $("nb-pdf-link"),
    nbExportPy: $("nb-export-py"),
    nbExportJson: $("nb-export-json"),
    nbDeleteBtn: $("nb-delete-btn"),
    timelineDot: $("timeline-dot"),
    timelineSummary: $("timeline-summary"),
    toggleTraceBtn: $("toggle-trace-btn"),
    pipelineStepper: $("pipeline-stepper"),
    traceDrawer: $("trace-drawer"),
    traceLog: $("trace-log"),
    eqCount: $("eq-count"),
    nbSummary: $("nb-summary"),
    nbEquations: $("nb-equations"),
    nbWikiSection: $("nb-wiki-section"),
    nbWikiList: $("nb-wiki-list"),
    paramsSliders: $("params-sliders"),
    paramsJsonWrap: $("params-json-wrap"),
    paramsJsonInput: $("params-json-input"),
    toggleJsonParams: $("toggle-json-params"),
    resetParamsBtn: $("reset-params-btn"),
    overrideCodeToggle: $("override-code-toggle"),
    rerunBtn: $("rerun-btn"),
    rerunBtnLabel: $("rerun-btn-label"),
    sandboxTelemetry: $("sandbox-telemetry"),
    metricsStrip: $("metrics-strip"),
    activeRunCaption: $("active-run-caption"),
    chartTimingPill: $("chart-timing-pill"),
    downloadSvgBtn: $("download-svg-btn"),
    chartFrame: $("chart-frame"),
    runsCountLabel: $("runs-count-label"),
    runsTbody: $("runs-tbody"),
    codeTablist: $("code-tablist"),
    toggleEditAlgo: $("toggle-edit-algo"),
    copyCodeBtn: $("copy-code-btn"),
    codeAlgorithm: $("code-algorithm"),
    editorAlgorithm: $("editor-algorithm"),
    codeTests: $("code-tests"),
    codeBenchmark: $("code-benchmark"),
    runStdout: $("run-stdout"),
    runStderr: $("run-stderr"),
    eventsList: $("events-list"),
  };

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = String(v);
      else if (k.startsWith("data-")) node.setAttribute(k, String(v));
      else node.setAttribute(k, String(v));
    }
    for (const child of children) {
      if (typeof child === "string") node.appendChild(document.createTextNode(child));
      else if (child) node.appendChild(child);
    }
    return node;
  }

  function showAlert(code, detail) {
    els.alertCode.textContent = String(code || "ERROR").toUpperCase();
    els.alertText.textContent = String(detail || "Request failed");
    els.alertBanner.hidden = false;
  }

  function clearAlert() {
    els.alertBanner.hidden = true;
  }

  async function apiFetch(path, options = {}) {
    const resp = await fetch(path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
    });
    const text = await resp.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch (_err) {
      data = { detail: text };
    }
    if (!resp.ok) {
      const errObj = data.error || data.detail || {};
      const code = typeof errObj === "object" ? (errObj.code || `HTTP_${resp.status}`) : `HTTP_${resp.status}`;
      const detail = typeof errObj === "object"
        ? (errObj.detail || errObj.message || JSON.stringify(errObj))
        : String(errObj || resp.statusText);
      const err = new Error(detail);
      err.code = code;
      throw err;
    }
    return data;
  }

  /* ===== Theme Management (Modern Web Guidance two-state override synced with OS & tabs) ===== */
  function getSystemScheme() {
    return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function applyTheme(stored) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (stored === "light" || stored === "dark") {
      meta.content = stored;
      document.documentElement.dataset.theme = stored;
    } else {
      meta.content = "dark light";
      document.documentElement.dataset.theme = getSystemScheme();
    }
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === "light" ? "light" : "dark";
    const target = current === "dark" ? "light" : "dark";
    const sys = getSystemScheme();
    try {
      if (target === sys) {
        localStorage.removeItem(THEME_KEY);
        applyTheme(null);
      } else {
        localStorage.setItem(THEME_KEY, target);
        applyTheme(target);
      }
    } catch (_err) {
      applyTheme(target);
    }
  }

  window.addEventListener("storage", (ev) => {
    if (ev.key === THEME_KEY) applyTheme(ev.newValue);
  });

  window.matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (_e) {}
    if (!saved) applyTheme(null);
  });

  /* ===== Accessible Tabs (Modern Web Guidance) ===== */
  const tabs = Array.from(els.codeTablist.querySelectorAll('[role="tab"]'));
  const panels = tabs.map((t) => $(t.dataset.panel));

  function selectTab(targetTab, focusTab = false) {
    tabs.forEach((tab, idx) => {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.tabIndex = selected ? 0 : -1;
      const panel = panels[idx];
      if (selected) {
        panel.hidden = false;
        panel.tabIndex = 0;
      } else {
        panel.hidden = "until-found";
        panel.removeAttribute("tabindex");
      }
    });
    if (focusTab) targetTab.focus();
    targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    els.toggleEditAlgo.hidden = targetTab.id !== "tab-algorithm";
  }

  tabs.forEach((tab, idx) => {
    tab.tabIndex = idx === 0 ? 0 : -1;
    tab.addEventListener("click", () => selectTab(tab, false));
    tab.addEventListener("keydown", (ev) => {
      let next = null;
      if (ev.key === "ArrowRight") next = tabs[(idx + 1) % tabs.length];
      else if (ev.key === "ArrowLeft") next = tabs[(idx - 1 + tabs.length) % tabs.length];
      else if (ev.key === "Home") next = tabs[0];
      else if (ev.key === "End") next = tabs[tabs.length - 1];
      if (next) {
        ev.preventDefault();
        selectTab(next, true);
      }
    });
    const panel = panels[idx];
    panel.addEventListener("beforematch", () => selectTab(tab, false));
  });

  /* ===== Safe Markdown & Python Syntax Renderers ===== */
  function renderInlineText(container, text) {
    const tokenRe = /(\*\*[^*]+\*\*|`[^`]+`)/g;
    let lastIdx = 0;
    let match;
    while ((match = tokenRe.exec(text)) !== null) {
      if (match.index > lastIdx) {
        container.appendChild(document.createTextNode(text.slice(lastIdx, match.index)));
      }
      const tok = match[0];
      if (tok.startsWith("**")) {
        container.appendChild(el("strong", { text: tok.slice(2, -2) }));
      } else if (tok.startsWith("`")) {
        container.appendChild(el("code", { class: "mono", text: tok.slice(1, -1) }));
      }
      lastIdx = tokenRe.lastIndex;
    }
    if (lastIdx < text.length) {
      container.appendChild(document.createTextNode(text.slice(lastIdx)));
    }
  }

  function renderProse(container, markdown) {
    container.textContent = "";
    const text = (markdown || "").trim();
    if (!text) {
      container.appendChild(el("p", { text: "Synthesizing paper summary..." }));
      return;
    }
    for (const block of text.split(/\n{2,}/)) {
      const trimmed = block.trim();
      if (!trimmed) continue;
      if (trimmed.startsWith("### ") || trimmed.startsWith("## ")) {
        const lines = trimmed.split("\n");
        const heading = lines[0].replace(/^#{2,3}\s+/, "");
        container.appendChild(el("h3", { text: heading }));
        const rest = lines.slice(1).join(" ").trim();
        if (rest) {
          const p = el("p");
          renderInlineText(p, rest);
          container.appendChild(p);
        }
      } else {
        const p = el("p");
        renderInlineText(p, trimmed.replace(/\n/g, " "));
        container.appendChild(p);
      }
    }
  }

  function renderPythonLine(lineContainer, line) {
    const tokenRe = /(#.*$|"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/g;
    let lastIdx = 0;
    let m;
    while ((m = tokenRe.exec(line)) !== null) {
      if (m.index > lastIdx) {
        lineContainer.appendChild(document.createTextNode(line.slice(lastIdx, m.index)));
      }
      const tok = m[0];
      let cls = "";
      if (tok.startsWith("#")) cls = "tok-com";
      else if (tok.startsWith('"') || tok.startsWith("'")) cls = "tok-str";
      else if (/^\d/.test(tok)) cls = "tok-num";
      else if (PY_KEYWORDS.has(tok)) cls = "tok-kw";
      else if (line[tokenRe.lastIndex] === "(") cls = "tok-fn";

      if (cls) {
        lineContainer.appendChild(el("span", { class: cls, text: tok }));
      } else {
        lineContainer.appendChild(document.createTextNode(tok));
      }
      lastIdx = tokenRe.lastIndex;
    }
    if (lastIdx < line.length) {
      lineContainer.appendChild(document.createTextNode(line.slice(lastIdx)));
    }
  }

  function renderPythonCode(container, source) {
    container.textContent = "";
    const text = source || "";
    if (!text.trim()) {
      container.appendChild(el("div", { class: "code-line" }, [
        el("span", { class: "ln", text: "1" }),
        el("span", { class: "lc tok-com", text: "# Waiting for synthesis..." }),
      ]));
      return;
    }
    const frag = document.createDocumentFragment();
    const lines = text.split("\n");
    lines.forEach((line, idx) => {
      const codeCell = el("span", { class: "lc" });
      renderPythonLine(codeCell, line);
      frag.appendChild(el("div", { class: "code-line" }, [
        el("span", { class: "ln", text: String(idx + 1) }),
        codeCell,
      ]));
    });
    container.appendChild(frag);
  }

  function mountSanitizedSvg(container, svgMarkup) {
    container.textContent = "";
    if (!svgMarkup || !svgMarkup.includes("<svg")) {
      container.appendChild(el("div", {
        class: "chart-placeholder mono",
        text: "No benchmark plot recorded for this run yet.",
      }));
      els.downloadSvgBtn.disabled = true;
      return;
    }
    const parser = new DOMParser();
    const doc = parser.parseFromString(svgMarkup, "image/svg+xml");
    const svg = doc.documentElement;
    if (!svg || svg.tagName.toLowerCase() !== "svg" || doc.querySelector("parsererror")) {
      container.appendChild(el("div", {
        class: "chart-placeholder mono",
        text: "Could not render SVG chart.",
      }));
      els.downloadSvgBtn.disabled = true;
      return;
    }
    container.appendChild(document.importNode(svg, true));
    els.downloadSvgBtn.disabled = false;
  }

  /* ===== Sidebar & Classic Quick-Picks ===== */
  function renderQuickPicks() {
    els.quickpicksGrid.textContent = "";
    const papers = (state.config && state.config.classic_papers) || [];
    for (const p of papers) {
      const btn = el("button", { type: "button", class: "quickpick-btn" }, [
        el("div", { class: "quickpick-top mono" }, [
          el("span", { text: p.arxiv_id }),
          el("span", { text: `${p.tag} · ${p.year}` }),
        ]),
        el("span", { class: "quickpick-title", text: p.short_title }),
      ]);
      btn.addEventListener("click", () => {
        els.paperInput.value = p.arxiv_id;
        startReproduction(p.arxiv_id);
      });
      els.quickpicksGrid.appendChild(btn);
    }
  }

  function renderNotebookList() {
    els.notebookCount.textContent = String(state.notebooks.length);
    els.notebookList.textContent = "";
    if (!state.notebooks.length) {
      els.notebookList.appendChild(
        el("div", { class: "empty-rail", text: "No notebooks yet. Pick a classic paper or enter any arXiv ID." })
      );
      return;
    }
    for (const nb of state.notebooks) {
      const dotCls = nb.status === "failed"
        ? "failed"
        : nb.status === "completed" && nb.tests_passed
        ? "ok"
        : nb.status === "running" || nb.status === "queued"
        ? "running"
        : "failed";
      const btn = el("button", {
        type: "button",
        class: `nb-item${nb.id === state.activeId ? " active" : ""}`,
      }, [
        el("div", { class: "nb-item-top" }, [
          el("span", { class: "nb-item-id mono" }, [
            el("span", { class: `dot ${dotCls}` }),
            document.createTextNode(nb.arxiv_id || nb.query.slice(0, 16)),
          ]),
          el("span", { class: "nb-item-runs mono", text: `${nb.run_count} run${nb.run_count === 1 ? "" : "s"}` }),
        ]),
        el("span", { class: "nb-item-title", text: nb.title || nb.query }),
      ]);
      btn.addEventListener("click", () => {
        closeMobileSidebar();
        loadNotebook(nb.id);
      });
      els.notebookList.appendChild(btn);
    }
  }

  /* ===== Pipeline Stepper & Trace Log ===== */
  const STAGE_ORDER = ["arxiv", "wikipedia", "synthesis", "sandbox", "benchmark"];

  function updateStepperFromEvents(events, status) {
    let highestDone = -1;
    let activeStage = 0;
    let latestMsg = "Initializing pipeline...";

    for (const ev of events) {
      const t = ev.event_type;
      const p = ev.payload || {};
      if (p.message) latestMsg = p.message;
      if (t === "paper") { highestDone = Math.max(highestDone, 0); activeStage = Math.max(activeStage, 1); }
      if (t === "background") { highestDone = Math.max(highestDone, 1); activeStage = Math.max(activeStage, 2); }
      if (t === "synthesis") { highestDone = Math.max(highestDone, 2); activeStage = Math.max(activeStage, 3); }
      if (t === "sandbox") { activeStage = Math.max(activeStage, 3); }
      if (t === "tests" && p.tests_passed) { highestDone = Math.max(highestDone, 3); activeStage = Math.max(activeStage, 4); }
      if (t === "benchmark") { highestDone = Math.max(highestDone, 4); }
      if (t === "complete") {
        highestDone = 4;
        latestMsg = p.tests_passed
          ? `Verified in Firecracker sandbox${p.repair_attempts ? ` after ${p.repair_attempts} self-repair${p.repair_attempts > 1 ? "s" : ""}` : ""}`
          : "Completed with test failures — inspect stdout/stderr";
      }
      if (t === "error") {
        latestMsg = `${p.code || "error"}: ${p.detail || "Pipeline failed"}`;
      }
    }

    els.timelineSummary.textContent = latestMsg;
    els.timelineDot.className = "pulse-dot " + (
      status === "failed" ? "error" : status === "completed" ? "done" : "active"
    );

    const stepNodes = els.pipelineStepper.querySelectorAll(".step");
    stepNodes.forEach((node, idx) => {
      node.classList.remove("done", "active", "error");
      if (status === "failed" && idx === activeStage) {
        node.classList.add("error");
      } else if (idx <= highestDone) {
        node.classList.add("done");
      } else if (idx === activeStage && (status === "running" || status === "queued")) {
        node.classList.add("active");
      }
    });

    // Trace log & Events tab
    els.traceLog.textContent = "";
    els.eventsList.textContent = "";
    for (const ev of events) {
      const lineText = `#${ev.seq} [${ev.event_type}] ${JSON.stringify(ev.payload)}`;
      els.traceLog.appendChild(el("div", { text: lineText }));
      els.eventsList.appendChild(el("div", { class: "event-row" }, [
        el("span", { text: `#${ev.seq}` }),
        el("span", { class: "event-type", text: ev.event_type }),
        el("span", { text: JSON.stringify(ev.payload) }),
      ]));
    }
    els.traceLog.scrollTop = els.traceLog.scrollHeight;
  }

  /* ===== Hyperparameter Controls ===== */
  function syncParamsJson() {
    els.paramsJsonInput.value = JSON.stringify(state.currentParams, null, 2);
  }

  function renderParamControls() {
    els.paramsSliders.textContent = "";
    const nb = state.notebook;
    if (!nb) return;
    const schema = nb.param_schema || [];
    if (!schema.length) {
      els.paramsSliders.appendChild(
        el("div", { class: "param-desc mono", text: "Parameters will populate once synthesis finishes." })
      );
      syncParamsJson();
      return;
    }

    for (const spec of schema) {
      const key = spec.name;
      const val = state.currentParams[key] !== undefined ? state.currentParams[key] : spec.default;
      const ptype = String(spec.type || "float").toLowerCase();

      if (ptype === "bool") {
        const input = el("input", { type: "checkbox", id: `param-${key}` });
        input.checked = Boolean(val);
        input.addEventListener("change", () => {
          state.currentParams[key] = input.checked;
          syncParamsJson();
        });
        const row = el("div", { class: "param-row" }, [
          el("label", { class: "checkbox-row", for: `param-${key}` }, [
            input,
            el("span", { class: "param-label", text: spec.label || key }),
          ]),
          spec.description ? el("span", { class: "param-desc", text: spec.description }) : null,
        ]);
        els.paramsSliders.appendChild(row);
        continue;
      }

      const valBadge = el("span", { class: "param-val mono", text: String(val) });
      const slider = el("input", {
        type: "range",
        id: `param-${key}`,
        min: spec.min !== undefined ? spec.min : 0,
        max: spec.max !== undefined ? spec.max : 100,
        step: spec.step !== undefined ? spec.step : (ptype === "int" ? 1 : 0.05),
        value: val,
      });
      slider.addEventListener("input", () => {
        const num = ptype === "int" ? parseInt(slider.value, 10) : parseFloat(slider.value);
        state.currentParams[key] = num;
        valBadge.textContent = String(num);
        syncParamsJson();
      });

      const row = el("div", { class: "param-row" }, [
        el("div", { class: "param-top" }, [
          el("label", { class: "param-label", for: `param-${key}`, text: spec.label || key }),
          valBadge,
        ]),
        slider,
        spec.description ? el("span", { class: "param-desc", text: spec.description }) : null,
      ]);
      els.paramsSliders.appendChild(row);
    }
    syncParamsJson();
  }

  /* ===== Metrics, Chart & Run History Table ===== */
  function fmtMetric(v) {
    if (typeof v !== "number" || !Number.isFinite(v)) return String(v);
    if (Math.abs(v) >= 1000) return v.toFixed(1);
    if (Math.abs(v) >= 10) return v.toFixed(2);
    if (Number.isInteger(v)) return String(v);
    return v.toFixed(4).replace(/0+$/, "").replace(/\.$/, "");
  }

  function formatDelta(d) {
    if (!d || d.delta === null || d.delta === undefined) return { text: "baseline", cls: "" };
    if (Math.abs(d.delta) < 1e-9) return { text: "0.0 (unchanged)", cls: "" };
    const sign = d.delta > 0 ? "+" : "";
    const arrow = d.delta > 0 ? "▲" : "▼";
    const pct = d.pct_change !== null && d.pct_change !== undefined ? ` (${sign}${d.pct_change}%)` : "";
    return {
      text: `${arrow} ${sign}${fmtMetric(d.delta)}${pct}`,
      cls: d.delta > 0 ? "up" : "down",
    };
  }

  function renderActiveRun() {
    const run = state.runs.find((r) => r.id === state.selectedRunId) || state.runs[0] || null;
    els.metricsStrip.textContent = "";

    if (!run) {
      els.activeRunCaption.textContent = "Waiting for baseline run";
      els.chartTimingPill.textContent = "";
      mountSanitizedSvg(els.chartFrame, "");
      els.runStdout.textContent = "(waiting for sandbox output)";
      els.runStderr.textContent = "(empty)";
      return;
    }

    const isBase = state.baselineRun && run.id === state.baselineRun.id;
    els.activeRunCaption.textContent = `${isBase ? "Baseline" : run.kind.toUpperCase()} · ${run.id}${run.code_override ? " · custom algorithm.py" : ""}`;
    const timingParts = [];
    if (run.sandbox_create_ms != null) timingParts.push(`create ${run.sandbox_create_ms.toFixed(1)}ms`);
    if (run.sandbox_exec_ms != null) timingParts.push(`exec ${run.sandbox_exec_ms.toFixed(1)}ms`);
    if (run.sandbox_total_ms != null) timingParts.push(`total ${run.sandbox_total_ms.toFixed(1)}ms`);
    els.chartTimingPill.textContent = timingParts.join(" · ");

    if (run.sandbox_total_ms != null) {
      els.sandboxTelemetry.textContent = "";
      els.sandboxTelemetry.appendChild(el("span", { text: `Last run: ${run.sandbox_total_ms.toFixed(1)} ms (${run.sandbox_id || "sandbox"})` }));
      els.sandboxTelemetry.appendChild(el("span", { text: `create ${run.sandbox_create_ms ?? "-"} ms · exec ${run.sandbox_exec_ms ?? "-"} ms · egress: deny` }));
    }

    const entries = Object.entries(run.metrics || {});
    for (const [k, v] of entries) {
      const diffObj = isBase ? null : (run.diff || {})[k];
      const deltaFmt = formatDelta(diffObj);
      els.metricsStrip.appendChild(el("div", { class: "metric-card" }, [
        el("span", { class: "metric-key mono", text: k, title: k }),
        el("span", { class: "metric-val mono", text: fmtMetric(v) }),
        el("span", { class: `metric-delta mono ${deltaFmt.cls}`, text: deltaFmt.text }),
      ]));
    }

    mountSanitizedSvg(els.chartFrame, run.svg_chart);
    els.runStdout.textContent = run.stdout || "(empty)";
    els.runStderr.textContent = run.stderr || "(empty)";
  }

  function renderRunsTable() {
    els.runsTbody.textContent = "";
    els.runsCountLabel.textContent = `${state.runs.length} run${state.runs.length === 1 ? "" : "s"}`;
    if (!state.runs.length) {
      els.runsTbody.appendChild(
        el("tr", {}, [el("td", { colspan: "7", class: "mono", text: "No sandbox runs recorded yet." })])
      );
      return;
    }

    state.runs.forEach((run, idx) => {
      const isSelected = run.id === state.selectedRunId;
      const paramStr = Object.entries(run.params || {})
        .slice(0, 4)
        .map(([k, v]) => `${k}=${v}`)
        .join(", ");
      const metricStr = Object.entries(run.metrics || {})
        .slice(0, 3)
        .map(([k, v]) => `${k}=${fmtMetric(v)}`)
        .join(" · ");
      const diffEntries = Object.entries(run.diff || {}).filter(([, d]) => d && d.delta !== null && Math.abs(d.delta) > 1e-9);
      const diffStr = diffEntries.length
        ? diffEntries.slice(0, 2).map(([k, d]) => `${k}: ${formatDelta(d).text}`).join(" · ")
        : (run.kind === "baseline" ? "baseline" : "—");

      const statusBadge = el("span", {
        class: `badge mono ${run.exit_code === 0 ? "ok" : "danger"}`,
        text: run.exit_code === 0 ? "OK" : `EXIT ${run.exit_code ?? "?"}`,
      });

      const tr = el("tr", { class: isSelected ? "selected" : "" }, [
        el("th", { scope: "row", text: `#${state.runs.length - idx}` }),
        el("td", { class: "mono", text: run.code_override ? `${run.kind}+code` : run.kind }),
        el("td", { class: "mono", text: paramStr || "defaults" }),
        el("td", { class: "mono", text: metricStr || "—" }),
        el("td", { class: "mono", text: diffStr }),
        el("td", { class: "mono", text: run.sandbox_total_ms != null ? `${run.sandbox_total_ms.toFixed(1)} ms` : "—" }),
        el("td", {}, [statusBadge]),
      ]);
      tr.addEventListener("click", () => {
        state.selectedRunId = run.id;
        renderRunsTable();
        renderActiveRun();
      });
      els.runsTbody.appendChild(tr);
    });
  }

  /* ===== Render Full Notebook ===== */
  function renderNotebook() {
    const nb = state.notebook;
    if (!nb) {
      els.welcomeView.hidden = false;
      els.notebookView.hidden = true;
      return;
    }
    els.welcomeView.hidden = true;
    els.notebookView.hidden = false;

    els.nbArxivId.textContent = nb.arxiv_id ? `arXiv:${nb.arxiv_id}` : "arXiv";
    els.nbPublished.textContent = nb.published ? `Published ${nb.published}` : "";
    els.nbTitle.textContent = nb.title || nb.query;
    els.nbAuthors.textContent = (nb.authors || []).slice(0, 8).join(", ") + ((nb.authors || []).length > 8 ? " et al." : "");

    els.nbCategories.textContent = "";
    for (const cat of (nb.categories || []).slice(0, 5)) {
      els.nbCategories.appendChild(el("span", { class: "cat-chip mono", text: cat }));
    }

    // Status badges
    if (nb.status === "failed") {
      els.nbStatusBadge.textContent = "FAILED";
      els.nbStatusBadge.className = "badge danger";
    } else if (nb.status === "completed" && nb.tests_passed) {
      els.nbStatusBadge.textContent = "TESTS PASSED";
      els.nbStatusBadge.className = "badge ok";
    } else if (nb.status === "completed") {
      els.nbStatusBadge.textContent = "TESTS FAILED";
      els.nbStatusBadge.className = "badge warn";
    } else {
      els.nbStatusBadge.textContent = "RUNNING";
      els.nbStatusBadge.className = "badge running";
    }

    if (nb.repair_attempts > 0) {
      els.nbRepairBadge.hidden = false;
      els.nbRepairBadge.textContent = `SELF-REPAIRED ×${nb.repair_attempts}`;
      els.nbRepairBadge.className = "badge warn mono";
    } else {
      els.nbRepairBadge.hidden = true;
    }

    // Links (relative export links!)
    if (nb.abs_url) {
      els.nbAbsLink.href = nb.abs_url;
      els.nbAbsLink.hidden = false;
    } else {
      els.nbAbsLink.hidden = true;
    }
    if (nb.pdf_url) {
      els.nbPdfLink.href = nb.pdf_url;
      els.nbPdfLink.hidden = false;
    } else {
      els.nbPdfLink.hidden = true;
    }
    els.nbExportPy.href = `./api/notebooks/${encodeURIComponent(nb.id)}/export.py`;
    els.nbExportJson.href = `./api/notebooks/${encodeURIComponent(nb.id)}/export.json`;

    // Prose & Equations
    renderProse(els.nbSummary, nb.summary_markdown || nb.abstract);
    const eqs = nb.equations || [];
    els.eqCount.textContent = `${eqs.length} equation${eqs.length === 1 ? "" : "s"}`;
    els.nbEquations.textContent = "";
    for (const eq of eqs) {
      els.nbEquations.appendChild(el("div", { class: "eq-card" }, [
        el("div", { class: "eq-name", text: eq.name || "Equation" }),
        el("div", { class: "eq-formula mono", text: eq.formula || "" }),
        eq.description ? el("div", { class: "eq-desc", text: eq.description }) : null,
      ]));
    }

    // Wikipedia background
    const bg = nb.background || [];
    els.nbWikiSection.hidden = bg.length === 0;
    els.nbWikiList.textContent = "";
    for (const item of bg) {
      const head = el("div", { class: "wiki-item-head" }, [
        item.url
          ? el("a", { href: item.url, target: "_blank", rel: "noopener noreferrer", text: item.title })
          : el("strong", { text: item.title }),
        item.description ? el("span", { class: "panel-meta", text: item.description }) : null,
      ]);
      els.nbWikiList.appendChild(el("div", { class: "wiki-item" }, [
        head,
        el("p", { text: item.extract || "" }),
      ]));
    }

    // Code viewers
    renderPythonCode(els.codeAlgorithm, nb.algorithm_py);
    if (!state.editAlgoMode) {
      els.editorAlgorithm.value = nb.algorithm_py || "";
    }
    renderPythonCode(els.codeTests, nb.test_algorithm_py);
    renderPythonCode(els.codeBenchmark, nb.benchmark_py);

    // Hyperparameter controls
    renderParamControls();
    els.rerunBtn.disabled = state.rerunning || !nb.algorithm_py || !nb.benchmark_py;

    updateStepperFromEvents(state.events, nb.status);
    renderRunsTable();
    renderActiveRun();
  }

  /* ===== Data Loading & SSE Streaming ===== */
  function closeEventStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  async function refreshNotebookList() {
    const data = await apiFetch("./api/notebooks");
    state.notebooks = data.notebooks || [];
    renderNotebookList();
  }

  async function loadNotebook(notebookId, { attachStream = true } = {}) {
    clearAlert();
    closeEventStream();
    state.activeId = notebookId;
    state.editAlgoMode = false;
    els.editorAlgorithm.hidden = true;
    els.codeAlgorithm.hidden = false;
    els.toggleEditAlgo.textContent = "Edit code";

    const data = await apiFetch(`./api/notebooks/${encodeURIComponent(notebookId)}`);
    state.notebook = data.notebook;
    state.runs = data.runs || [];
    state.baselineRun = data.baseline_run || state.runs.find((r) => r.kind === "baseline") || null;
    state.selectedRunId = state.runs[0] ? state.runs[0].id : null;
    state.events = data.events || [];
    state.currentParams = { ...(state.notebook.default_params || {}) };

    if (state.notebook.status === "failed" && state.notebook.last_error) {
      showAlert(state.notebook.last_error.code, state.notebook.last_error.detail);
    }

    renderNotebookList();
    renderNotebook();

    if (attachStream && (state.notebook.status === "queued" || state.notebook.status === "running")) {
      subscribeToStream(notebookId);
    }
  }

  function subscribeToStream(notebookId) {
    closeEventStream();
    const lastSeq = state.events.length ? state.events[state.events.length - 1].seq : 0;
    const url = `./api/notebooks/${encodeURIComponent(notebookId)}/stream?after_seq=${lastSeq}`;
    const es = new EventSource(url);
    state.eventSource = es;

    const handleEvent = (evType) => (msg) => {
      if (state.activeId !== notebookId) return;
      let payload = {};
      try { payload = JSON.parse(msg.data); } catch (_e) {}
      const seq = parseInt(msg.lastEventId || "0", 10) || (state.events.length + 1);
      if (!state.events.some((e) => e.seq === seq)) {
        state.events.push({ seq, event_type: evType, payload });
      }
      updateStepperFromEvents(state.events, evType === "error" ? "failed" : evType === "complete" ? "completed" : "running");

      if (evType === "paper" || evType === "synthesis" || evType === "benchmark") {
        // Hydrate live sections mid-flight
        apiFetch(`./api/notebooks/${encodeURIComponent(notebookId)}`).then((d) => {
          if (state.activeId !== notebookId) return;
          state.notebook = d.notebook;
          state.runs = d.runs || [];
          state.baselineRun = d.baseline_run || null;
          if (!state.selectedRunId && state.runs[0]) state.selectedRunId = state.runs[0].id;
          if (!Object.keys(state.currentParams).length) {
            state.currentParams = { ...(state.notebook.default_params || {}) };
          }
          renderNotebook();
        }).catch(() => {});
      }

      if (evType === "complete" || evType === "error") {
        closeEventStream();
        if (evType === "error") {
          showAlert(payload.code || "ERROR", payload.detail || "Pipeline failed");
        }
        refreshNotebookList().catch(() => {});
        loadNotebook(notebookId, { attachStream: false }).catch(() => {});
      }
    };

    for (const t of ["status", "paper", "background", "synthesis", "sandbox", "tests", "repair", "benchmark", "complete", "error"]) {
      es.addEventListener(t, handleEvent(t));
    }

    es.onerror = () => {
      // Browser auto-reconnects unless stream closed; polling fallback keeps progress live
      if (state.notebook && (state.notebook.status === "completed" || state.notebook.status === "failed")) {
        closeEventStream();
      }
    };

    // Lightweight polling fallback so live runs never stall if a reverse proxy buffers SSE
    state.pollTimer = setInterval(async () => {
      if (state.activeId !== notebookId) {
        closeEventStream();
        return;
      }
      try {
        const d = await apiFetch(`./api/notebooks/${encodeURIComponent(notebookId)}`);
        if (state.activeId !== notebookId) return;
        state.notebook = d.notebook;
        state.runs = d.runs || [];
        state.baselineRun = d.baseline_run || state.runs.find((r) => r.kind === "baseline") || null;
        state.events = d.events || state.events;
        if (!state.selectedRunId && state.runs[0]) state.selectedRunId = state.runs[0].id;
        if (!Object.keys(state.currentParams).length && state.notebook.default_params) {
          state.currentParams = { ...state.notebook.default_params };
        }
        renderNotebook();
        if (d.notebook.status === "completed" || d.notebook.status === "failed") {
          closeEventStream();
          if (d.notebook.status === "failed" && d.notebook.last_error) {
            showAlert(d.notebook.last_error.code, d.notebook.last_error.detail);
          }
          refreshNotebookList().catch(() => {});
        }
      } catch (_err) {
        // Keep polling on transient error
      }
    }, 2500);
  }

  /* ===== Actions: Search arXiv, Start Reproduction, 50ms Re-run, Delete ===== */
  async function searchArxiv() {
    const q = els.paperInput.value.trim();
    if (!q) return;
    clearAlert();
    els.searchArxivBtn.disabled = true;
    els.searchArxivBtn.textContent = "Searching...";
    try {
      const data = await apiFetch(`./api/papers/search?q=${encodeURIComponent(q)}&max_results=8`);
      const papers = data.papers || [];
      els.searchTrayTitle.textContent = `arXiv search "${q}" — ${papers.length} paper${papers.length === 1 ? "" : "s"}`;
      els.searchResultsGrid.textContent = "";
      if (!papers.length) {
        els.searchResultsGrid.appendChild(el("div", { class: "mono", text: "No papers matched your query." }));
      }
      for (const p of papers) {
        const reproBtn = el("button", { type: "button", class: "btn btn-primary btn-sm", text: "Reproduce" });
        reproBtn.addEventListener("click", () => {
          els.searchTray.hidden = true;
          els.paperInput.value = p.arxiv_id || p.title;
          startReproduction(p.arxiv_id || p.title);
        });
        const card = el("article", { class: "paper-card" }, [
          el("div", { class: "paper-card-top mono" }, [
            el("span", { text: p.arxiv_id || "arXiv" }),
            el("span", { text: `${p.primary_category || ""} ${p.published || ""}`.trim() }),
          ]),
          el("div", { class: "paper-card-title", text: p.title }),
          el("div", { class: "paper-card-authors", text: (p.authors || []).slice(0, 4).join(", ") }),
          el("div", { class: "paper-card-abstract", text: p.summary || "" }),
          el("div", { class: "paper-card-actions" }, [
            p.abs_url
              ? el("a", { class: "btn btn-ghost btn-sm", href: p.abs_url, target: "_blank", rel: "noopener noreferrer", text: "Abstract" })
              : el("span"),
            reproBtn,
          ]),
        ]);
        els.searchResultsGrid.appendChild(card);
      }
      els.searchTray.hidden = false;
    } catch (err) {
      showAlert(err.code || "SEARCH_ERROR", err.message);
    } finally {
      els.searchArxivBtn.disabled = false;
      els.searchArxivBtn.textContent = "Search arXiv";
    }
  }

  async function startReproduction(queryOverride) {
    const q = (queryOverride || els.paperInput.value).trim();
    if (!q) return;
    clearAlert();
    els.searchTray.hidden = true;
    els.reproduceBtn.disabled = true;
    try {
      const maxRepair = parseInt(els.repairAttempts.value || "2", 10);
      const data = await apiFetch("./api/notebooks", {
        method: "POST",
        body: JSON.stringify({ arxiv_id_or_query: q, max_repair_attempts: maxRepair }),
      });
      const nb = data.notebook;
      await refreshNotebookList();
      await loadNotebook(nb.id, { attachStream: true });
    } catch (err) {
      showAlert(err.code || "CREATE_ERROR", err.message);
    } finally {
      els.reproduceBtn.disabled = false;
    }
  }

  async function triggerRerun() {
    if (!state.notebook || state.rerunning) return;
    clearAlert();

    let paramsToSend = { ...state.currentParams };
    if (state.jsonParamsMode) {
      try {
        paramsToSend = JSON.parse(els.paramsJsonInput.value || "{}");
        state.currentParams = { ...paramsToSend };
      } catch (_err) {
        showAlert("INVALID_JSON", "Parameters JSON is malformed. Fix syntax before re-running.");
        return;
      }
    }

    const codeOverride = els.overrideCodeToggle.checked ? els.editorAlgorithm.value : null;
    state.rerunning = true;
    els.rerunBtn.disabled = true;
    els.rerunBtnLabel.textContent = "Running in Firecracker...";

    try {
      const res = await apiFetch(`./api/notebooks/${encodeURIComponent(state.notebook.id)}/rerun`, {
        method: "POST",
        body: JSON.stringify({
          params: paramsToSend,
          code_override: codeOverride,
          run_tests: Boolean(codeOverride),
        }),
      });
      state.runs.unshift(res.run);
      state.selectedRunId = res.run.id;
      if (res.baseline_run) state.baselineRun = res.baseline_run;
      renderRunsTable();
      renderActiveRun();
      refreshNotebookList().catch(() => {});
    } catch (err) {
      showAlert(err.code || "RERUN_ERROR", err.message);
    } finally {
      state.rerunning = false;
      els.rerunBtn.disabled = false;
      els.rerunBtnLabel.textContent = "Re-run in 50 ms Sandbox";
    }
  }

  async function deleteActiveNotebook() {
    if (!state.notebook) return;
    const id = state.notebook.id;
    closeEventStream();
    try {
      await apiFetch(`./api/notebooks/${encodeURIComponent(id)}`, { method: "DELETE" });
      state.activeId = null;
      state.notebook = null;
      state.runs = [];
      state.events = [];
      await refreshNotebookList();
      if (state.notebooks.length) {
        await loadNotebook(state.notebooks[0].id);
      } else {
        renderNotebook();
      }
    } catch (err) {
      showAlert(err.code || "DELETE_ERROR", err.message);
    }
  }

  /* ===== Mobile Sidebar Drawer ===== */
  function openMobileSidebar() {
    els.sidebar.classList.add("open");
    els.drawerBackdrop.hidden = false;
    els.sidebarToggle.setAttribute("aria-expanded", "true");
  }

  function closeMobileSidebar() {
    els.sidebar.classList.remove("open");
    els.drawerBackdrop.hidden = true;
    els.sidebarToggle.setAttribute("aria-expanded", "false");
  }

  /* ===== Wire Events & Keyboard Shortcuts ===== */
  els.themeToggle.addEventListener("click", toggleTheme);
  els.sidebarToggle.addEventListener("click", () => {
    if (els.sidebar.classList.contains("open")) closeMobileSidebar();
    else openMobileSidebar();
  });
  els.drawerBackdrop.addEventListener("click", closeMobileSidebar);

  els.newNotebookBtn.addEventListener("click", () => {
    closeMobileSidebar();
    closeEventStream();
    state.activeId = null;
    state.notebook = null;
    renderNotebookList();
    renderNotebook();
    els.paperInput.focus();
  });

  els.paperForm.addEventListener("submit", (ev) => {
    ev.preventDefault();
    startReproduction();
  });
  els.searchArxivBtn.addEventListener("click", searchArxiv);
  els.closeSearchTray.addEventListener("click", () => { els.searchTray.hidden = true; });
  els.dismissAlert.addEventListener("click", clearAlert);

  els.toggleTraceBtn.addEventListener("click", () => {
    const open = !els.traceDrawer.hidden;
    els.traceDrawer.hidden = open;
    els.toggleTraceBtn.setAttribute("aria-expanded", String(!open));
  });

  els.toggleJsonParams.addEventListener("click", () => {
    state.jsonParamsMode = !state.jsonParamsMode;
    els.paramsJsonWrap.hidden = !state.jsonParamsMode;
    els.paramsSliders.hidden = state.jsonParamsMode;
    els.toggleJsonParams.textContent = state.jsonParamsMode ? "Sliders" : "Raw JSON";
    if (state.jsonParamsMode) syncParamsJson();
    else {
      try {
        state.currentParams = JSON.parse(els.paramsJsonInput.value || "{}");
        renderParamControls();
      } catch (_e) {}
    }
  });

  els.resetParamsBtn.addEventListener("click", () => {
    if (!state.notebook) return;
    state.currentParams = { ...(state.notebook.default_params || {}) };
    renderParamControls();
  });

  els.rerunBtn.addEventListener("click", triggerRerun);
  els.nbDeleteBtn.addEventListener("click", deleteActiveNotebook);

  els.downloadSvgBtn.addEventListener("click", () => {
    const run = state.runs.find((r) => r.id === state.selectedRunId) || state.runs[0];
    if (!run || !run.svg_chart) return;
    const blob = new Blob([run.svg_chart], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = el("a", { href: url, download: `${(state.notebook && state.notebook.arxiv_id) || "benchmark"}_${run.id}.svg` });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  els.toggleEditAlgo.addEventListener("click", () => {
    state.editAlgoMode = !state.editAlgoMode;
    els.editorAlgorithm.hidden = !state.editAlgoMode;
    els.codeAlgorithm.hidden = state.editAlgoMode;
    els.toggleEditAlgo.textContent = state.editAlgoMode ? "View highlighted" : "Edit code";
    if (state.editAlgoMode) {
      els.overrideCodeToggle.checked = true;
      els.editorAlgorithm.focus();
    } else {
      renderPythonCode(els.codeAlgorithm, els.editorAlgorithm.value);
    }
  });

  els.copyCodeBtn.addEventListener("click", async () => {
    const activeTab = tabs.find((t) => t.getAttribute("aria-selected") === "true");
    if (!activeTab || !state.notebook) return;
    let text = "";
    if (activeTab.id === "tab-algorithm") text = state.editAlgoMode ? els.editorAlgorithm.value : state.notebook.algorithm_py;
    else if (activeTab.id === "tab-tests") text = state.notebook.test_algorithm_py;
    else if (activeTab.id === "tab-benchmark") text = state.notebook.benchmark_py;
    else if (activeTab.id === "tab-output") text = `${els.runStdout.textContent}\n\n${els.runStderr.textContent}`;
    else text = JSON.stringify(state.events, null, 2);
    try {
      await navigator.clipboard.writeText(text || "");
      els.copyCodeBtn.textContent = "Copied";
      setTimeout(() => { els.copyCodeBtn.textContent = "Copy"; }, 1200);
    } catch (_err) {
      showAlert("CLIPBOARD", "Browser blocked clipboard write.");
    }
  });

  document.addEventListener("keydown", (ev) => {
    const tag = (ev.target && ev.target.tagName) || "";
    const inInput = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
    if (ev.key === "/" && !inInput) {
      ev.preventDefault();
      els.paperInput.focus();
      els.paperInput.select();
    } else if (ev.key === "Escape") {
      els.searchTray.hidden = true;
      closeMobileSidebar();
    } else if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter" && state.notebook && !els.rerunBtn.disabled) {
      ev.preventDefault();
      triggerRerun();
    }
  });

  /* ===== Boot ===== */
  async function boot() {
    try {
      const [cfg, listData] = await Promise.all([
        apiFetch("./api/config"),
        apiFetch("./api/notebooks"),
      ]);
      state.config = cfg;
      state.notebooks = listData.notebooks || [];

      const authShort = cfg.auth_mode === "sandbox-grant" ? "grant" : cfg.auth_mode;
      els.authPill.textContent = cfg.demo_mode ? "demo mode" : `${authShort} · ${cfg.model}`;
      els.authPill.className = `status-pill mono ${cfg.demo_mode ? "demo" : "ok"}`;

      renderQuickPicks();
      renderNotebookList();

      if (state.notebooks.length) {
        const preferred = state.notebooks.find((n) => n.status === "completed") || state.notebooks[0];
        await loadNotebook(preferred.id);
      } else {
        renderNotebook();
      }
    } catch (err) {
      els.authPill.textContent = "offline";
      showAlert(err.code || "BOOT_ERROR", err.message);
    }
  }

  boot();
})();
