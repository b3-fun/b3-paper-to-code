(() => {
  "use strict";

  const THEME_KEY = "b3-p2c-color-scheme";
  const PY_KEYWORDS = new Set([
    "False", "None", "True", "and", "as", "assert", "async", "await", "break",
    "class", "continue", "def", "del", "elif", "else", "except", "finally",
    "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
    "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
  ]);

  const ICON_SVG = {
    checkCircle: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>`,
    alertCircle: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/></svg>`,
    alertTriangle: (size = 12) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>`,
    trash: (size = 13) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>`,
    play: (size = 14) =>
      `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="6 3 20 12 6 21 6 3"/></svg>`,
  };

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
    connDot: $("conn-dot"),
    authPill: $("auth-pill"),
    notebookCount: $("notebook-count"),
    notebookList: $("notebook-list"),
    paperForm: $("paper-form"),
    paperInput: $("paper-input"),
    repairAttempts: $("repair-attempts"),
    searchArxivBtn: $("search-arxiv-btn"),
    searchArxivLabel: $("search-arxiv-label"),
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
    nbPublished: $("nb-published"),
    nbTitle: $("nb-title"),
    nbAuthors: $("nb-authors"),
    nbCategories: $("nb-categories"),
    nbPdfLink: $("nb-pdf-link"),
    nbExportPy: $("nb-export-py"),
    nbExportJson: $("nb-export-json"),
    nbDeleteBtn: $("nb-delete-btn"),
    nbVerifiedRow: $("nb-verified-row"),
    verifiedIcon: $("verified-icon"),
    verifiedSummary: $("verified-summary"),
    toggleTraceBtn: $("toggle-trace-btn"),
    toggleTraceLiveBtn: $("toggle-trace-live-btn"),
    closeTraceBtn: $("close-trace-btn"),
    timelineCard: $("timeline-card"),
    timelineDot: $("timeline-dot"),
    timelineSummary: $("timeline-summary"),
    pipelineStepper: $("pipeline-stepper"),
    traceDrawer: $("trace-drawer"),
    traceMetaSummary: $("trace-meta-summary"),
    traceLog: $("trace-log"),
    kpi1Label: $("kpi-1-label"),
    kpi1Value: $("kpi-1-value"),
    kpi1Sub: $("kpi-1-sub"),
    kpi2Label: $("kpi-2-label"),
    kpi2Value: $("kpi-2-value"),
    kpi2Sub: $("kpi-2-sub"),
    kpiRuntimeValue: $("kpi-runtime-value"),
    kpiRuntimeSub: $("kpi-runtime-sub"),
    kpiTestsValue: $("kpi-tests-value"),
    kpiTestsSub: $("kpi-tests-sub"),
    briefTablist: $("brief-tablist"),
    eqCount: $("eq-count"),
    nbEquationsBlock: $("nb-equations-block"),
    nbSummary: $("nb-summary"),
    nbEquations: $("nb-equations"),
    nbWikiSection: $("nb-wiki-section"),
    nbWikiList: $("nb-wiki-list"),
    toggleEditAlgo: $("toggle-edit-algo"),
    toggleEditAlgoLabel: $("toggle-edit-algo-label"),
    copyAlgoBtn: $("copy-algo-btn"),
    copyBenchBtn: $("copy-bench-btn"),
    paramsSliders: $("params-sliders"),
    paramsJsonWrap: $("params-json-wrap"),
    paramsJsonInput: $("params-json-input"),
    toggleJsonParams: $("toggle-json-params"),
    resetParamsBtn: $("reset-params-btn"),
    overrideCodeToggle: $("override-code-toggle"),
    rerunBtn: $("rerun-btn"),
    rerunBtnLabel: $("rerun-btn-label"),
    sandboxTelemetry: $("sandbox-telemetry"),
    extraMetricsWrap: $("extra-metrics-wrap"),
    metricsStrip: $("metrics-strip"),
    activeRunCaption: $("active-run-caption"),
    chartTimingPill: $("chart-timing-pill"),
    downloadSvgBtn: $("download-svg-btn"),
    chartFrame: $("chart-frame"),
    runsCountLabel: $("runs-count-label"),
    runsTbody: $("runs-tbody"),
    codeTablist: $("code-tablist"),
    copyCodeBtn: $("copy-code-btn"),
    copyCodeLabel: $("copy-code-label"),
    codeAlgorithm: $("code-algorithm"),
    editorAlgorithm: $("editor-algorithm"),
    codeTests: $("code-tests"),
    codeBenchmark: $("code-benchmark"),
    runStdout: $("run-stdout"),
    runStderr: $("run-stderr"),
    eventsList: $("events-list"),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = String(v);
      else node.setAttribute(k, String(v));
    }
    for (const child of children) {
      if (typeof child === "string") node.appendChild(document.createTextNode(child));
      else if (child) node.appendChild(child);
    }
    return node;
  }

  function setHtmlIcon(container, svgMarkup) {
    container.innerHTML = svgMarkup;
  }

  function showAlert(code, detail) {
    const cleanCode = String(code || "Error").replace(/_/g, " ");
    els.alertCode.textContent = cleanCode.charAt(0).toUpperCase() + cleanCode.slice(1).toLowerCase();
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

  /* ===== Theme Management ===== */
  function applyTheme(stored) {
    const mode = stored === "dark" ? "dark" : "light";
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = mode;
    document.documentElement.dataset.theme = mode;
  }

  applyTheme(document.documentElement.dataset.theme || "light");

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const target = current === "dark" ? "light" : "dark";
    applyTheme(target);
    try {
      localStorage.setItem(THEME_KEY, target);
    } catch (_err) {}
  }

  window.addEventListener("storage", (ev) => {
    if (ev.key === THEME_KEY && (ev.newValue === "light" || ev.newValue === "dark")) {
      applyTheme(ev.newValue);
    }
  });

  /* ===== Accessible Tabs (Modern Web Guidance) ===== */
  function initTablist(tablistEl) {
    const tabs = Array.from(tablistEl.querySelectorAll('[role="tab"]'));
    const panels = tabs.map((t) => $(t.dataset.panel));

    function selectTab(targetTab, focusTab = false) {
      tabs.forEach((tab, idx) => {
        const selected = tab === targetTab;
        tab.setAttribute("aria-selected", selected ? "true" : "false");
        tab.tabIndex = selected ? 0 : -1;
        const panel = panels[idx];
        if (!panel) return;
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
      if (panel) {
        panel.addEventListener("beforematch", () => selectTab(tab, false));
      }
    });

    return { tabs, selectTab };
  }

  const briefTabsCtrl = initTablist(els.briefTablist);
  const codeTabsCtrl = initTablist(els.codeTablist);

  /* ===== P0: XSS-Safe Typographic LaTeX Math Renderer ===== */
  function readBraceGroup(str, openIdx) {
    if (str[openIdx] !== "{") return null;
    let depth = 0;
    for (let i = openIdx; i < str.length; i++) {
      if (str[i] === "{") depth++;
      else if (str[i] === "}") {
        depth--;
        if (depth === 0) {
          return { content: str.slice(openIdx + 1, i), end: i + 1 };
        }
      }
    }
    return null;
  }

  function replaceCommand1(str, cmd, renderFn) {
    let out = str;
    let safety = 0;
    while (safety++ < 40) {
      const idx = out.indexOf(cmd + "{");
      if (idx === -1) break;
      const g = readBraceGroup(out, idx + cmd.length);
      if (!g) break;
      out = out.slice(0, idx) + renderFn(g.content) + out.slice(g.end);
    }
    return out;
  }

  function replaceCommand2(str, cmd, renderFn) {
    let out = str;
    let safety = 0;
    while (safety++ < 40) {
      const idx = out.indexOf(cmd + "{");
      if (idx === -1) break;
      const g1 = readBraceGroup(out, idx + cmd.length);
      if (!g1) break;
      let nextIdx = g1.end;
      while (nextIdx < out.length && out[nextIdx] === " ") nextIdx++;
      const g2 = readBraceGroup(out, nextIdx);
      if (!g2) break;
      out = out.slice(0, idx) + renderFn(g1.content, g2.content) + out.slice(g2.end);
    }
    return out;
  }

  function replaceScriptBraces(str, marker, tagName) {
    let out = str;
    let safety = 0;
    while (safety++ < 60) {
      const idx = out.indexOf(marker + "{");
      if (idx === -1) break;
      const g = readBraceGroup(out, idx + 1);
      if (!g) break;
      const inner = replaceScriptBraces(replaceScriptBraces(g.content, "_", "sub"), "^", "sup");
      out = out.slice(0, idx) + `<${tagName}>${inner}</${tagName}>` + out.slice(g.end);
    }
    return out;
  }

  const MATH_BB_MAP = {
    R: "ℝ", E: "𝔼", N: "ℕ", Z: "ℤ", C: "ℂ", P: "ℙ", Q: "ℚ",
  };

  const LATEX_SYMBOLS = [
    ["\\approx", "≈"],
    ["\\cdot", "·"],
    ["\\times", "×"],
    ["\\sum", "∑"],
    ["\\prod", "∏"],
    ["\\int", "∫"],
    ["\\infty", "∞"],
    ["\\pm", "±"],
    ["\\mp", "∓"],
    ["\\leq", "≤"],
    ["\\le", "≤"],
    ["\\geq", "≥"],
    ["\\ge", "≥"],
    ["\\neq", "≠"],
    ["\\ne", "≠"],
    ["\\equiv", "≡"],
    ["\\sim", "∼"],
    ["\\propto", "∝"],
    ["\\notin", "∉"],
    ["\\in", "∈"],
    ["\\subseteq", "⊆"],
    ["\\subset", "⊂"],
    ["\\forall", "∀"],
    ["\\exists", "∃"],
    ["\\nabla", "∇"],
    ["\\partial", "∂"],
    ["\\top", "⊤"],
    ["\\Rightarrow", "⇒"],
    ["\\leftrightarrow", "↔"],
    ["\\rightarrow", "→"],
    ["\\leftarrow", "←"],
    ["\\to", "→"],
    ["\\cdots", "…"],
    ["\\ldots", "…"],
    ["\\dots", "…"],
    ["\\varepsilon", "ε"],
    ["\\epsilon", "ε"],
    ["\\vartheta", "θ"],
    ["\\varphi", "φ"],
    ["\\alpha", "α"],
    ["\\beta", "β"],
    ["\\gamma", "γ"],
    ["\\delta", "δ"],
    ["\\zeta", "ζ"],
    ["\\eta", "η"],
    ["\\theta", "θ"],
    ["\\iota", "ι"],
    ["\\kappa", "κ"],
    ["\\lambda", "λ"],
    ["\\mu", "μ"],
    ["\\nu", "ν"],
    ["\\xi", "ξ"],
    ["\\pi", "π"],
    ["\\rho", "ρ"],
    ["\\sigma", "σ"],
    ["\\tau", "τ"],
    ["\\upsilon", "υ"],
    ["\\phi", "φ"],
    ["\\chi", "χ"],
    ["\\psi", "ψ"],
    ["\\omega", "ω"],
    ["\\Gamma", "Γ"],
    ["\\Delta", "Δ"],
    ["\\Theta", "Θ"],
    ["\\Lambda", "Λ"],
    ["\\Xi", "Ξ"],
    ["\\Pi", "Π"],
    ["\\Sigma", "Σ"],
    ["\\Phi", "Φ"],
    ["\\Psi", "Ψ"],
    ["\\Omega", "Ω"],
  ];

  function formatMathText(expr) {
    // 1. Escape HTML first for 100% XSS safety
    let s = escapeHtml(String(expr ?? "").trim());
    if (!s) return "";

    // Strip outer display/inline LaTeX delimiters
    s = s.replace(/^\$\$([\s\S]*)\$\$$/, "$1").replace(/^\$([\s\S]*)\$$/, "$1");
    s = s.replace(/^\\\[([\s\S]*)\\\]$/, "$1").replace(/^\\\(([\s\S]*)\\\)$/, "$1");

    // 2. Expand structured commands (\frac, \sqrt, \mathbb, \text, \mathrm, \mathbf, etc.)
    s = replaceCommand2(s, "\\frac", (num, den) => {
      const n = num.trim();
      const d = den.trim();
      const nWrap = /[\s+\-/]/.test(n) ? `(${n})` : n;
      const dWrap = /[\s+\-/]/.test(d) ? `(${d})` : d;
      return `${nWrap} / ${dWrap}`;
    });
    s = replaceCommand1(s, "\\sqrt", (inner) => `√(${inner.trim()})`);
    s = replaceCommand1(s, "\\mathbb", (ch) => MATH_BB_MAP[ch.trim()] || ch.trim());
    s = replaceCommand1(s, "\\mathbf", (inner) => `<strong>${inner}</strong>`);
    s = replaceCommand1(s, "\\boldsymbol", (inner) => `<strong>${inner}</strong>`);
    for (const cmd of ["\\mathrm", "\\text", "\\operatorname", "\\mathcal", "\\mathit"]) {
      s = replaceCommand1(s, cmd, (inner) => inner);
    }

    // 3. Strip sizing/spacing macros
    s = s.replace(/\\(?:left|right|big|Big|bigg|Bigg)\b/g, "");
    s = s.replace(/\\(?:qquad|quad|,|;|!)/g, " ");
    s = s.replace(/\\(log|exp|min|max|arg|softmax|sin|cos|tan|tanh|lim|sup|inf)\b/g, "$1");

    // 4. Replace LaTeX math symbols & Greek letters (longest commands ordered safely)
    for (const [cmd, sym] of LATEX_SYMBOLS) {
      const re = new RegExp(cmd.replace(/\\/g, "\\\\") + "(?![A-Za-z])", "g");
      s = s.replace(re, sym);
    }

    // Bare \sqrt not using braces
    s = s.replace(/\\sqrt(?![A-Za-z])/g, "√");

    // Escaped braces / underscores
    s = s.replace(/\\([{}])/g, "$1");

    // 5. Handle braced sub/superscripts: X_{sub}, X^{sup}
    s = replaceScriptBraces(s, "_", "sub");
    s = replaceScriptBraces(s, "^", "sup");

    // 6. Plain-ASCII math polish inside formulas (sqrt(...), tau, K^T, W_0, d_k, multiplication *)
    s = s.replace(/\bsqrt\s*\(/g, "√(");
    s = s.replace(/\btau\b/g, "τ");
    s = s.replace(/\balpha\b/g, "α");
    s = s.replace(/\bbeta\b/g, "β");
    s = s.replace(/\bgamma\b/g, "γ");
    s = s.replace(/\blambda\b/g, "λ");
    s = s.replace(/\bsigma\b/g, "σ");
    s = s.replace(/\btheta\b/g, "θ");
    s = s.replace(/([\p{L}0-9)\]])\^([\p{L}0-9⊤+\-]+)/gu, "$1<sup>$2</sup>");
    s = s.replace(/([\p{L}0-9)\]])_([\p{L}0-9]+)/gu, "$1<sub>$2</sub>");
    s = s.replace(/\s*\*\s*/g, " · ");
    s = s.replace(/\s{2,}/g, " ").trim();

    return s;
  }

  /* ===== Safe Markdown & Python Syntax Renderers ===== */
  function renderInlineText(container, text) {
    // Support **bold**, `code`, $inline math$, and bare LaTeX tokens
    const tokenRe = /(\*\*[^*]+\*\*|`[^`]+`|\$[^$\n]+\$)/g;
    let lastIdx = 0;
    let match;
    const appendPlainWithMath = (chunk) => {
      if (!chunk) return;
      if (/\\(?:cdot|approx|times|sum|sqrt|alpha|beta|gamma|delta|Delta|sigma|theta|lambda|tau|le|ge|neq|in|mathbb|frac|text|mathrm)|[A-Za-z0-9]_\{[^}]+\}|[A-Za-z0-9]\^\{[^}]+\}/.test(chunk)) {
        const span = document.createElement("span");
        span.className = "math-inline";
        span.innerHTML = formatMathText(chunk);
        container.appendChild(span);
      } else {
        container.appendChild(document.createTextNode(chunk));
      }
    };

    while ((match = tokenRe.exec(text)) !== null) {
      if (match.index > lastIdx) {
        appendPlainWithMath(text.slice(lastIdx, match.index));
      }
      const tok = match[0];
      if (tok.startsWith("**")) {
        container.appendChild(el("strong", { text: tok.slice(2, -2) }));
      } else if (tok.startsWith("`")) {
        container.appendChild(el("code", { class: "mono", text: tok.slice(1, -1) }));
      } else if (tok.startsWith("$")) {
        const span = document.createElement("span");
        span.className = "math-inline";
        span.innerHTML = formatMathText(tok.slice(1, -1));
        container.appendChild(span);
      }
      lastIdx = tokenRe.lastIndex;
    }
    if (lastIdx < text.length) {
      appendPlainWithMath(text.slice(lastIdx));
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
        class: "chart-placeholder",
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
        class: "chart-placeholder",
        text: "Could not render benchmark chart.",
      }));
      els.downloadSvgBtn.disabled = true;
      return;
    }
    container.appendChild(document.importNode(svg, true));
    els.downloadSvgBtn.disabled = false;
  }

  /* ===== Human-Readable Metric Formatting ===== */
  const METRIC_LABELS = {
    param_reduction: "Parameter reduction",
    param_reduction_x: "Parameter reduction",
    compression_ratio: "Compression ratio",
    trainable_param_pct: "Trainable parameters",
    speedup: "Forward speedup",
    net_speedup_x: "Net speedup",
    forward_speedup: "Forward speedup",
    forward_ms: "Forward latency",
    latency_ms: "Latency",
    scaled_entropy: "Scaled entropy",
    scaled_entropy_nats: "Scaled entropy",
    unscaled_entropy_nats: "Unscaled entropy",
    loss_reduction_pct: "Loss reduction",
    final_mse: "Final MSE",
    final_dpo_loss: "Final DPO loss",
    reward_margin: "Reward margin",
    tokens_per_target_pass: "Tokens per pass",
  };

  const ACRONYMS = new Set(["mse", "dpo", "lora", "kl", "rmse", "mae", "auc", "gpu", "cpu", "flops", "bleu", "rouge"]);

  function humanizeMetricKey(key) {
    const raw = String(key || "").trim();
    if (!raw) return "Metric";
    if (METRIC_LABELS[raw]) return METRIC_LABELS[raw];
    const stripped = raw.replace(/_(pct|percent|ms|x|nats|sec|s)$/i, "");
    const words = stripped.split(/[_\-\s]+/).filter(Boolean);
    if (!words.length) return raw;
    return words
      .map((w, i) => {
        const lower = w.toLowerCase();
        if (ACRONYMS.has(lower)) return lower === "lora" ? "LoRA" : lower.toUpperCase();
        if (i === 0) return lower.charAt(0).toUpperCase() + lower.slice(1);
        return lower;
      })
      .join(" ");
  }

  function fmtMetric(v) {
    if (typeof v !== "number" || !Number.isFinite(v)) return String(v);
    if (Math.abs(v) >= 1000) return v.toFixed(1);
    if (Math.abs(v) >= 10) return v.toFixed(2).replace(/\.00$/, "");
    if (Number.isInteger(v)) return String(v);
    return v.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
  }

  function formatMetricDisplay(key, val) {
    if (typeof val !== "number" || !Number.isFinite(val)) return String(val ?? "—");
    const k = String(key || "").toLowerCase();
    if (k.endsWith("_pct") || k.endsWith("_percent") || k.includes("percentage")) {
      return `${val.toFixed(1).replace(/\.0$/, "")}%`;
    }
    if (k.endsWith("_ms") || k.includes("latency_ms")) {
      return `${val.toFixed(val >= 10 ? 1 : 2)} ms`;
    }
    if (
      k.endsWith("_x") ||
      k === "speedup" ||
      k.endsWith("_speedup") ||
      k === "param_reduction" ||
      k === "compression_ratio"
    ) {
      if (val >= 1) {
        return `${val.toFixed(val >= 10 ? 1 : 2).replace(/0$/, "").replace(/\.$/, "")}×`;
      }
      return `${(val * 100).toFixed(1).replace(/\.0$/, "")}%`;
    }
    if (k.endsWith("_nats")) {
      return `${fmtMetric(val)} nats`;
    }
    return fmtMetric(val);
  }

  function formatDelta(d) {
    if (!d || d.delta === null || d.delta === undefined) return { text: "Baseline run", cls: "" };
    if (Math.abs(d.delta) < 1e-9) return { text: "Unchanged vs baseline", cls: "" };
    const sign = d.delta > 0 ? "+" : "";
    const pct = d.pct_change !== null && d.pct_change !== undefined ? ` (${sign}${d.pct_change}%)` : "";
    return {
      text: `${sign}${fmtMetric(d.delta)}${pct} vs baseline`,
      cls: d.delta > 0 ? "up" : "down",
    };
  }

  function formatRuntimeMs(ms) {
    if (typeof ms !== "number" || !Number.isFinite(ms)) return "—";
    if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`;
    return `${ms.toFixed(1)} ms`;
  }

  /* ===== Sidebar & Classic Quick-Picks ===== */
  function renderQuickPicks() {
    els.quickpicksGrid.textContent = "";
    const papers = (state.config && state.config.classic_papers) || [];
    for (const p of papers) {
      const btn = el("button", { type: "button", class: "quickpick-btn" }, [
        el("div", { class: "quickpick-top tabular-nums" }, [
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
      const isActive = nb.id === state.activeId;
      const isLive = nb.status === "running" || nb.status === "queued";
      const statusNode = isLive
        ? el("span", { class: "b3-live-dot", "aria-hidden": "true" })
        : el("span", {
            class: `nb-status-ico ${nb.status === "failed" ? "failed" : nb.tests_passed ? "ok" : "warn"}`,
            "aria-hidden": "true",
          });
      if (!isLive) {
        setHtmlIcon(
          statusNode,
          nb.status === "failed"
            ? ICON_SVG.alertCircle(12)
            : nb.tests_passed
            ? ICON_SVG.checkCircle(12)
            : ICON_SVG.alertTriangle(12)
        );
      }

      const mainBtn = el("button", {
        type: "button",
        class: "nb-item",
        "aria-current": isActive ? "page" : undefined,
      }, [
        el("span", { class: "nb-item-title", text: nb.title || nb.query }),
        el("div", { class: "nb-item-meta tabular-nums" }, [
          statusNode,
          el("span", { text: nb.arxiv_id || nb.query.slice(0, 16) }),
          el("span", { text: "·" }),
          el("span", { text: `${nb.run_count} run${nb.run_count === 1 ? "" : "s"}` }),
        ]),
      ]);
      mainBtn.addEventListener("click", () => {
        closeMobileSidebar();
        loadNotebook(nb.id);
      });

      const delBtn = el("button", {
        type: "button",
        class: "nb-row-del",
        "aria-label": `Delete ${nb.title || nb.arxiv_id || "notebook"}`,
        title: "Delete notebook",
      });
      setHtmlIcon(delBtn, ICON_SVG.trash(13));
      delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        deleteNotebookById(nb.id);
      });

      const row = el("div", { class: `nb-row${isActive ? " active" : ""}` }, [mainBtn, delBtn]);
      els.notebookList.appendChild(row);
    }
  }

  /* ===== Pipeline Stepper, Quiet Verified Row & Trace Drawer ===== */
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
          ? `Verified in Firecracker${p.repair_attempts ? ` · ${p.repair_attempts} auto-repair${p.repair_attempts > 1 ? "s" : ""}` : ""}`
          : "Completed with test failures — inspect output";
      }
      if (t === "error") {
        latestMsg = `${p.code || "Error"}: ${p.detail || "Pipeline failed"}`;
      }
    }

    const isCompleted = status === "completed";
    els.timelineCard.hidden = isCompleted;
    els.nbVerifiedRow.hidden = !isCompleted;

    els.timelineSummary.textContent = latestMsg;
    if (els.timelineDot) {
      els.timelineDot.hidden = status === "failed";
    }

    const stepNodes = els.pipelineStepper.querySelectorAll(".step");
    stepNodes.forEach((node, idx) => {
      node.classList.remove("done", "active", "error");
      const badge = node.querySelector(".step-idx");
      if (status === "failed" && idx === activeStage) {
        node.classList.add("error");
        if (badge) badge.innerHTML = ICON_SVG.alertCircle(12);
      } else if (idx <= highestDone) {
        node.classList.add("done");
        if (badge) badge.innerHTML = ICON_SVG.checkCircle(12);
      } else if (idx === activeStage && (status === "running" || status === "queued")) {
        node.classList.add("active");
        if (badge) badge.textContent = String(idx + 1);
      } else if (badge) {
        badge.textContent = String(idx + 1);
      }
    });

    // Populate Trace log & Events tab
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

  /* ===== Hyperparameter Controls (Modern Web Guidance Custom Slider) ===== */
  function syncSliderVars(slider) {
    slider.style.setProperty("--attr-min", slider.min || "0");
    slider.style.setProperty("--attr-max", slider.max || "100");
    slider.style.setProperty("--control-value", slider.value);
  }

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
        el("div", { class: "param-desc", text: "Parameters will appear once synthesis finishes." })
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
            el("span", { class: "param-label", text: spec.label || humanizeMetricKey(key) }),
          ]),
          spec.description ? el("span", { class: "param-desc", text: spec.description }) : null,
        ]);
        els.paramsSliders.appendChild(row);
        continue;
      }

      const valBadge = el("span", { class: "b3-pill tabular-nums", "data-tone": "quiet", text: String(val) });
      const slider = el("input", {
        type: "range",
        class: "b3-slider",
        id: `param-${key}`,
        min: spec.min !== undefined ? spec.min : 0,
        max: spec.max !== undefined ? spec.max : 100,
        step: spec.step !== undefined ? spec.step : (ptype === "int" ? 1 : 0.05),
        value: val,
      });
      syncSliderVars(slider);
      slider.addEventListener("input", () => {
        const num = ptype === "int" ? parseInt(slider.value, 10) : parseFloat(slider.value);
        state.currentParams[key] = num;
        valBadge.textContent = String(num);
        slider.setAttribute("aria-valuetext", String(num));
        syncSliderVars(slider);
        syncParamsJson();
      });

      const row = el("div", { class: "param-row" }, [
        el("div", { class: "param-top" }, [
          el("label", { class: "param-label", for: `param-${key}`, text: spec.label || humanizeMetricKey(key) }),
          valBadge,
        ]),
        slider,
        spec.description ? el("span", { class: "param-desc", text: spec.description }) : null,
      ]);
      els.paramsSliders.appendChild(row);
    }
    syncParamsJson();
  }

  /* ===== Active Run, Promoted KPI Strip, Chart & Run History ===== */
  function renderActiveRun() {
    const nb = state.notebook;
    const run = state.runs.find((r) => r.id === state.selectedRunId) || state.runs[0] || null;
    els.metricsStrip.textContent = "";

    // Update quiet verified row & Trace metadata (tucking plumbing inside Trace)
    if (nb && nb.status === "completed") {
      const runtimePart = run && run.sandbox_total_ms != null ? ` · ${formatRuntimeMs(run.sandbox_total_ms)}` : "";
      const repairCount = Number(nb.repair_attempts || 0);
      const repairPart = repairCount > 0 ? ` · ${repairCount} auto-repair${repairCount > 1 ? "s" : ""}` : "";
      if (nb.tests_passed) {
        els.verifiedIcon.className = "verified-icon";
        setHtmlIcon(els.verifiedIcon, ICON_SVG.checkCircle(14));
        els.verifiedSummary.textContent = `Verified in Firecracker${runtimePart}${repairPart}`;
      } else {
        els.verifiedIcon.className = "verified-icon warn";
        setHtmlIcon(els.verifiedIcon, ICON_SVG.alertTriangle(14));
        els.verifiedSummary.textContent = `Completed with test failures${runtimePart}${repairPart}`;
      }
    }

    // Trace drawer plumbing summary (sandbox ID, model, auth, egress)
    const traceMetaParts = [];
    if (run && run.sandbox_id) traceMetaParts.push(run.sandbox_id);
    if (state.config && state.config.model) traceMetaParts.push(state.config.model);
    if (state.config && state.config.sandbox_egress) traceMetaParts.push(`egress: ${state.config.sandbox_egress}`);
    els.traceMetaSummary.textContent = traceMetaParts.join(" · ");

    // Unit tests KPI cell
    if (!nb || nb.status === "queued" || nb.status === "running") {
      els.kpiTestsValue.textContent = "Running";
      els.kpiTestsValue.className = "b3-kpi";
      els.kpiTestsSub.textContent = "Verifying in sandbox";
      els.kpiTestsSub.className = "kpi-sub";
    } else if (nb.status === "failed") {
      els.kpiTestsValue.textContent = "Failed";
      els.kpiTestsValue.className = "b3-kpi tone-error";
      els.kpiTestsSub.innerHTML = `${ICON_SVG.alertCircle(12)}<span>Pipeline error</span>`;
      els.kpiTestsSub.className = "kpi-sub error";
    } else if (nb.tests_passed) {
      els.kpiTestsValue.textContent = "Passed";
      els.kpiTestsValue.className = "b3-kpi";
      const repairs = Number(nb.repair_attempts || 0);
      const repairLabel = repairs > 0 ? `${repairs} auto-repair${repairs > 1 ? "s" : ""}` : "First pass · 0 repairs";
      els.kpiTestsSub.innerHTML = `${ICON_SVG.checkCircle(12)}<span>${escapeHtml(repairLabel)}</span>`;
      els.kpiTestsSub.className = "kpi-sub up";
    } else {
      els.kpiTestsValue.textContent = "Failed";
      els.kpiTestsValue.className = "b3-kpi tone-warn";
      els.kpiTestsSub.innerHTML = `${ICON_SVG.alertTriangle(12)}<span>Inspect sandbox output</span>`;
      els.kpiTestsSub.className = "kpi-sub down";
    }

    if (!run) {
      els.kpi1Label.textContent = "Primary metric";
      els.kpi1Value.textContent = "—";
      els.kpi1Sub.textContent = "Waiting for benchmark";
      els.kpi1Sub.className = "kpi-sub";
      els.kpi2Label.textContent = "Secondary metric";
      els.kpi2Value.textContent = "—";
      els.kpi2Sub.textContent = "Waiting for benchmark";
      els.kpi2Sub.className = "kpi-sub";
      els.kpiRuntimeValue.textContent = "—";
      els.kpiRuntimeSub.textContent = "Isolated Firecracker";
      els.extraMetricsWrap.hidden = true;
      els.activeRunCaption.textContent = "Waiting for baseline run";
      els.chartTimingPill.textContent = "";
      els.sandboxTelemetry.textContent = "Ready to run parameter sweep";
      mountSanitizedSvg(els.chartFrame, "");
      els.runStdout.textContent = "(waiting for sandbox output)";
      els.runStderr.textContent = "(empty)";
      return;
    }

    const isBase = state.baselineRun && run.id === state.baselineRun.id;
    const runIdx = state.runs.findIndex((r) => r.id === run.id);
    const runNum = runIdx >= 0 ? state.runs.length - runIdx : 1;
    els.activeRunCaption.textContent = isBase
      ? `Baseline run (#${runNum})`
      : `Run #${runNum} · ${run.code_override ? "Custom code sweep" : "Parameter sweep"}`;

    // Sandbox runtime KPI cell
    if (run.sandbox_total_ms != null) {
      els.kpiRuntimeValue.textContent = formatRuntimeMs(run.sandbox_total_ms);
      const subParts = [];
      if (run.sandbox_create_ms != null) subParts.push(`${run.sandbox_create_ms.toFixed(1)} ms boot`);
      if (run.sandbox_exec_ms != null) subParts.push(`${run.sandbox_exec_ms.toFixed(1)} ms exec`);
      els.kpiRuntimeSub.textContent = subParts.join(" · ") || "Firecracker microVM";
      els.chartTimingPill.textContent = `${formatRuntimeMs(run.sandbox_total_ms)} total`;
      els.sandboxTelemetry.textContent = `Last run: ${formatRuntimeMs(run.sandbox_total_ms)}${subParts.length ? ` (${subParts.join(" · ")})` : ""}`;
    } else {
      els.kpiRuntimeValue.textContent = "—";
      els.kpiRuntimeSub.textContent = "Firecracker microVM";
      els.chartTimingPill.textContent = "";
    }

    // Dynamic top 2 empirical metrics promoted into the unified .b3-strip
    const entries = Object.entries(run.metrics || {});
    const setKpiSlot = (labelEl, valEl, subEl, entry, fallbackLabel) => {
      if (!entry) {
        labelEl.textContent = fallbackLabel;
        valEl.textContent = "—";
        subEl.textContent = "No metric reported";
        subEl.className = "kpi-sub";
        return;
      }
      const [k, v] = entry;
      const diffObj = isBase ? null : (run.diff || {})[k];
      const deltaFmt = formatDelta(diffObj);
      labelEl.textContent = humanizeMetricKey(k);
      valEl.textContent = formatMetricDisplay(k, v);
      subEl.textContent = deltaFmt.text;
      subEl.className = `kpi-sub ${deltaFmt.cls}`.trim();
    };

    setKpiSlot(els.kpi1Label, els.kpi1Value, els.kpi1Sub, entries[0], "Primary metric");
    setKpiSlot(els.kpi2Label, els.kpi2Value, els.kpi2Sub, entries[1], "Secondary metric");

    // Extra metrics (>2) listed cleanly inside studio
    if (entries.length > 2) {
      els.extraMetricsWrap.hidden = false;
      for (const [k, v] of entries.slice(2)) {
        const diffObj = isBase ? null : (run.diff || {})[k];
        const deltaFmt = formatDelta(diffObj);
        els.metricsStrip.appendChild(el("li", { class: "extra-metric-row" }, [
          el("span", { class: "extra-metric-name", text: humanizeMetricKey(k) }),
          el("span", { class: "extra-metric-right tabular-nums" }, [
            el("span", { class: "extra-metric-val", text: formatMetricDisplay(k, v) }),
            !isBase && diffObj && diffObj.delta !== null
              ? el("span", { class: `extra-metric-delta ${deltaFmt.cls}`, text: deltaFmt.text.replace(" vs baseline", "") })
              : null,
          ]),
        ]));
      }
    } else {
      els.extraMetricsWrap.hidden = true;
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
        el("tr", {}, [el("td", { colspan: "7", class: "b3-label", text: "No sandbox runs recorded yet." })])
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
        .slice(0, 2)
        .map(([k, v]) => `${humanizeMetricKey(k)}: ${formatMetricDisplay(k, v)}`)
        .join(" · ");
      const diffEntries = Object.entries(run.diff || {}).filter(([, d]) => d && d.delta !== null && Math.abs(d.delta) > 1e-9);
      const diffStr = diffEntries.length
        ? diffEntries
            .slice(0, 2)
            .map(([k, d]) => {
              const sign = d.delta > 0 ? "+" : "";
              return `${humanizeMetricKey(k)} ${sign}${fmtMetric(d.delta)}`;
            })
            .join(" · ")
        : (run.kind === "baseline" ? "Baseline" : "—");

      const passed = run.exit_code === 0;
      const statusBadge = el("span", {
        class: "b3-pill",
        "data-tone": passed ? "success" : "error",
      });
      statusBadge.innerHTML = `${passed ? ICON_SVG.checkCircle(12) : ICON_SVG.alertCircle(12)}<span>${passed ? "Passed" : `Exit ${run.exit_code ?? "?"}`}</span>`;

      const kindLabel = run.kind === "baseline"
        ? "Baseline"
        : run.code_override
        ? "Sweep + code"
        : "Sweep";

      const tr = el("tr", { class: isSelected ? "selected" : "" }, [
        el("th", { scope: "row", class: "tabular-nums", text: `#${state.runs.length - idx}` }),
        el("td", { text: kindLabel }),
        el("td", { class: "mono", text: paramStr || "Defaults" }),
        el("td", { class: "tabular-nums", text: metricStr || "—" }),
        el("td", { class: "tabular-nums", text: diffStr }),
        el("td", { class: "tabular-nums", text: run.sandbox_total_ms != null ? formatRuntimeMs(run.sandbox_total_ms) : "—" }),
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

  /* ===== Render Full Notebook & Enforce Single Primary CTA ===== */
  function syncPrimaryCta() {
    if (state.notebook) {
      els.reproduceBtn.className = "b3-btn b3-btn-raised";
    } else {
      els.reproduceBtn.className = "b3-btn b3-btn-brand";
    }
  }

  function renderNotebook() {
    const nb = state.notebook;
    syncPrimaryCta();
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
    for (const cat of (nb.categories || []).slice(0, 4)) {
      els.nbCategories.appendChild(el("span", { class: "b3-pill", "data-tone": "quiet", text: cat }));
    }

    // Export & PDF Links (relative export links!)
    const pdfHref = nb.pdf_url || nb.abs_url;
    if (pdfHref) {
      els.nbPdfLink.href = pdfHref;
      els.nbPdfLink.hidden = false;
    } else {
      els.nbPdfLink.hidden = true;
    }
    els.nbExportPy.href = `./api/notebooks/${encodeURIComponent(nb.id)}/export.py`;
    els.nbExportJson.href = `./api/notebooks/${encodeURIComponent(nb.id)}/export.json`;

    // Prose & Typographic Equations (hairline rows in --ov-inset, NO colored left stripes!)
    renderProse(els.nbSummary, nb.summary_markdown || nb.abstract);
    const eqs = nb.equations || [];
    els.nbEquationsBlock.hidden = eqs.length === 0;
    els.eqCount.textContent = `${eqs.length} equation${eqs.length === 1 ? "" : "s"}`;
    els.nbEquations.textContent = "";
    for (const eq of eqs) {
      const formulaEl = document.createElement("div");
      formulaEl.className = "eq-formula";
      formulaEl.innerHTML = formatMathText(eq.formula || "");

      const descEl = eq.description ? document.createElement("div") : null;
      if (descEl) {
        descEl.className = "eq-desc";
        renderInlineText(descEl, eq.description);
      }

      els.nbEquations.appendChild(el("li", { class: "eq-row" }, [
        el("div", { class: "eq-name", text: eq.name || "Equation" }),
        formulaEl,
        descEl,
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
        item.description ? el("span", { class: "b3-label", text: item.description }) : null,
      ]);
      els.nbWikiList.appendChild(el("li", { class: "wiki-row" }, [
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
    els.toggleEditAlgoLabel.textContent = "Edit";
    els.traceDrawer.hidden = true;
    els.toggleTraceBtn.setAttribute("aria-expanded", "false");
    els.toggleTraceLiveBtn.setAttribute("aria-expanded", "false");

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
          showAlert(payload.code || "Error", payload.detail || "Pipeline failed");
        }
        refreshNotebookList().catch(() => {});
        loadNotebook(notebookId, { attachStream: false }).catch(() => {});
      }
    };

    for (const t of ["status", "paper", "background", "synthesis", "sandbox", "tests", "repair", "benchmark", "complete", "error"]) {
      es.addEventListener(t, handleEvent(t));
    }

    es.onerror = () => {
      if (state.notebook && (state.notebook.status === "completed" || state.notebook.status === "failed")) {
        closeEventStream();
      }
    };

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
      } catch (_err) {}
    }, 2500);
  }

  /* ===== Actions ===== */
  async function searchArxiv() {
    const q = els.paperInput.value.trim();
    if (!q) return;
    clearAlert();
    els.searchArxivBtn.disabled = true;
    els.searchArxivLabel.textContent = "Searching...";
    try {
      const data = await apiFetch(`./api/papers/search?q=${encodeURIComponent(q)}&max_results=8`);
      const papers = data.papers || [];
      els.searchTrayTitle.textContent = `arXiv search "${q}" · ${papers.length} paper${papers.length === 1 ? "" : "s"}`;
      els.searchResultsGrid.textContent = "";
      if (!papers.length) {
        els.searchResultsGrid.appendChild(el("div", { class: "b3-label", text: "No papers matched your query." }));
      }
      for (const p of papers) {
        const reproBtn = el("button", { type: "button", class: "b3-btn b3-btn-raised", "data-size": "xs" });
        reproBtn.innerHTML = `${ICON_SVG.play(12)}<span>Reproduce</span>`;
        reproBtn.addEventListener("click", () => {
          els.searchTray.hidden = true;
          els.paperInput.value = p.arxiv_id || p.title;
          startReproduction(p.arxiv_id || p.title);
        });
        const card = el("article", { class: "paper-card" }, [
          el("div", { class: "paper-card-top tabular-nums" }, [
            el("span", { text: p.arxiv_id || "arXiv" }),
            el("span", { text: `${p.primary_category || ""} ${p.published || ""}`.trim() }),
          ]),
          el("div", { class: "paper-card-title", text: p.title }),
          el("div", { class: "paper-card-authors", text: (p.authors || []).slice(0, 4).join(", ") }),
          el("div", { class: "paper-card-abstract", text: p.summary || "" }),
          el("div", { class: "paper-card-actions" }, [
            p.abs_url
              ? el("a", { class: "b3-btn b3-btn-ghost", "data-size": "xs", href: p.abs_url, target: "_blank", rel: "noopener noreferrer", text: "Abstract" })
              : el("span"),
            reproBtn,
          ]),
        ]);
        els.searchResultsGrid.appendChild(card);
      }
      els.searchTray.hidden = false;
    } catch (err) {
      showAlert(err.code || "Search error", err.message);
    } finally {
      els.searchArxivBtn.disabled = false;
      els.searchArxivLabel.textContent = "Search arXiv";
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
      showAlert(err.code || "Create error", err.message);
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
        showAlert("Invalid JSON", "Parameters JSON is malformed. Fix syntax before re-running.");
        return;
      }
    }

    const codeOverride = els.overrideCodeToggle.checked ? els.editorAlgorithm.value : null;
    state.rerunning = true;
    els.rerunBtn.disabled = true;
    els.rerunBtnLabel.textContent = "Running in sandbox...";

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
      showAlert(err.code || "Rerun error", err.message);
    } finally {
      state.rerunning = false;
      els.rerunBtn.disabled = false;
      els.rerunBtnLabel.textContent = "Re-run in sandbox";
    }
  }

  async function deleteNotebookById(id) {
    if (!id) return;
    const deletingActive = state.activeId === id;
    if (deletingActive) closeEventStream();
    try {
      await apiFetch(`./api/notebooks/${encodeURIComponent(id)}`, { method: "DELETE" });
      await refreshNotebookList();
      if (deletingActive) {
        state.activeId = null;
        state.notebook = null;
        state.runs = [];
        state.events = [];
        if (state.notebooks.length) {
          await loadNotebook(state.notebooks[0].id);
        } else {
          renderNotebook();
        }
      }
    } catch (err) {
      showAlert(err.code || "Delete error", err.message);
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

  function toggleTraceDrawer() {
    const open = !els.traceDrawer.hidden;
    els.traceDrawer.hidden = open;
    els.toggleTraceBtn.setAttribute("aria-expanded", String(!open));
    els.toggleTraceLiveBtn.setAttribute("aria-expanded", String(!open));
  }

  async function copyTextWithFeedback(text, btn, defaultLabel) {
    try {
      await navigator.clipboard.writeText(text || "");
      const span = btn.querySelector("span");
      if (span) {
        span.textContent = "Copied";
        setTimeout(() => { span.textContent = defaultLabel; }, 1200);
      }
    } catch (_err) {
      showAlert("Clipboard", "Browser blocked clipboard write.");
    }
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

  els.toggleTraceBtn.addEventListener("click", toggleTraceDrawer);
  els.toggleTraceLiveBtn.addEventListener("click", toggleTraceDrawer);
  els.closeTraceBtn.addEventListener("click", () => {
    els.traceDrawer.hidden = true;
    els.toggleTraceBtn.setAttribute("aria-expanded", "false");
    els.toggleTraceLiveBtn.setAttribute("aria-expanded", "false");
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
  els.nbDeleteBtn.addEventListener("click", () => {
    if (state.notebook) deleteNotebookById(state.notebook.id);
  });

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
    els.toggleEditAlgoLabel.textContent = state.editAlgoMode ? "Preview" : "Edit";
    if (state.editAlgoMode) {
      els.overrideCodeToggle.checked = true;
      els.editorAlgorithm.focus();
    } else {
      renderPythonCode(els.codeAlgorithm, els.editorAlgorithm.value);
    }
  });

  els.copyAlgoBtn.addEventListener("click", () => {
    if (!state.notebook) return;
    const text = state.editAlgoMode ? els.editorAlgorithm.value : state.notebook.algorithm_py;
    copyTextWithFeedback(text, els.copyAlgoBtn, "Copy");
  });

  els.copyBenchBtn.addEventListener("click", () => {
    if (!state.notebook) return;
    copyTextWithFeedback(state.notebook.benchmark_py, els.copyBenchBtn, "Copy");
  });

  els.copyCodeBtn.addEventListener("click", () => {
    const activeTab = codeTabsCtrl.tabs.find((t) => t.getAttribute("aria-selected") === "true");
    if (!activeTab || !state.notebook) return;
    let text = "";
    if (activeTab.id === "tab-tests") text = state.notebook.test_algorithm_py;
    else if (activeTab.id === "tab-output") text = `${els.runStdout.textContent}\n\n${els.runStderr.textContent}`;
    else text = JSON.stringify(state.events, null, 2);
    copyTextWithFeedback(text, els.copyCodeBtn, "Copy");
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

      if (cfg.demo_mode) {
        els.connDot.dataset.state = "demo";
        els.authPill.textContent = "Demo preview";
      } else {
        els.connDot.dataset.state = "live";
        els.authPill.textContent = "Sandbox connected";
      }

      renderQuickPicks();
      renderNotebookList();

      if (state.notebooks.length) {
        const preferred = state.notebooks.find((n) => n.status === "completed") || state.notebooks[0];
        await loadNotebook(preferred.id);
      } else {
        renderNotebook();
      }
    } catch (err) {
      els.connDot.dataset.state = "offline";
      els.authPill.textContent = "Offline";
      showAlert(err.code || "Boot error", err.message);
    }
  }

  boot();
})();
