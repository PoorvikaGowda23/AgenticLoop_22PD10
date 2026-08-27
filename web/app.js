// Agentic Loop Dashboard — Application Logic

document.addEventListener("DOMContentLoaded", () => {
  // DOM Elements
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabContents = document.querySelectorAll(".tab-content");
  const presetBtns = document.querySelectorAll(".btn-preset");

  const taskInput = document.getElementById("taskInput");
  const sessionIdInput = document.getElementById("sessionIdInput");
  const targetReadabilityInput = document.getElementById("targetReadabilityInput");
  const targetReadabilityVal = document.getElementById("targetReadabilityVal");
  const btnRunLoop = document.getElementById("btnRunLoop");

  const outputBody = document.getElementById("outputBody");
  const resIters = document.getElementById("resIters");
  const resScore = document.getElementById("resScore");
  const resStatus = document.getElementById("resStatus");
  const stepCountBadge = document.getElementById("stepCountBadge");

  const trajectoryTimeline = document.getElementById("trajectoryTimeline");
  const memoryGrid = document.getElementById("memoryGrid");
  const memorySearchInput = document.getElementById("memorySearchInput");
  const btnRefreshMemory = document.getElementById("btnRefreshMemory");
  const historyList = document.getElementById("historyList");
  const telemetryTokens = document.getElementById("telemetryTokens");
  const tokenProgress = document.getElementById("tokenProgress");

  // Preset Passages Dictionary
  const PRESETS = {
    arch: "The microservices architecture suffers from severe memory contention and thread starvation because synchronous database calls bypass the distributed cache. This reduces overall throughput and increases endpoint latency across the API, causing network invalidation under heavy load.",
    genetics: "The CRISPR-Cas9 endonuclease induces double-strand breaks to facilitate target gene knockout via non-homologous end joining or homology-directed repair.",
    quantum: "Superconducting qubits experience decoherence due to environmental thermal noise, requiring fault-tolerant quantum error correction codes to maintain quantum state fidelity.",
    finance: "Amortized liquidity pools mitigate impermanent loss by dynamically rebalancing automated market maker bonding curves based on volatility indexes."
  };

  // Set default passage
  taskInput.value = PRESETS.arch;

  // 1. Tab Switching
  tabBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      const tabId = btn.getAttribute("data-tab");
      tabBtns.forEach(b => b.classList.remove("active"));
      tabContents.forEach(c => c.classList.remove("active"));

      btn.classList.add("active");
      document.getElementById(`tab-${tabId}`).classList.add("active");

      if (tabId === "memory") loadMemoryStore();
      if (tabId === "harness") loadRunHistory();
    });
  });

  // 2. Preset Buttons
  presetBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-preset");
      if (PRESETS[key]) {
        taskInput.value = PRESETS[key];
      }
    });
  });

  // 3. Slider Binding
  targetReadabilityInput.addEventListener("input", (e) => {
    targetReadabilityVal.textContent = e.target.value;
  });

  // 4. Run Agentic Loop Execution
  btnRunLoop.addEventListener("click", async () => {
    const task = taskInput.value.strip ? taskInput.value.strip() : taskInput.value.trim();
    if (!task) {
      alert("Please enter a technical passage.");
      return;
    }

    const targetReadability = parseFloat(targetReadabilityInput.value);
    const sessionId = sessionIdInput.value.trim() || "web_session";

    btnRunLoop.disabled = true;
    btnRunLoop.querySelector(".btn-text").textContent = "Running 4-Step Loop...";

    try {
      const response = await fetch("/api/simplify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          task: task,
          target_readability: targetReadability,
          session_id: sessionId
        })
      });

      const data = await response.json();
      if (data.error) {
        alert(`Error: ${data.error}`);
        return;
      }

      renderResults(data);
      renderTrajectory(data.history || []);
      renderMemoryGrid(data.glossary || {});
      updateTelemetry(data.total_tokens_used || 0);

    } catch (err) {
      alert(`Failed to communicate with web server: ${err.message}`);
    } finally {
      btnRunLoop.disabled = false;
      btnRunLoop.querySelector(".btn-text").textContent = "Run Agentic Loop";
    }
  });

  // ── 4a. Interactive Tooltip Popover Engine ───────────────────────
  let popoverEl = null;

  function createPopoverElement() {
    if (!popoverEl) {
      popoverEl = document.createElement("div");
      popoverEl.className = "jargon-popover hidden";
      document.body.appendChild(popoverEl);
    }
  }

  function showPopover(targetEl, term, definition, analogy) {
    createPopoverElement();
    popoverEl.innerHTML = `
      <div class="popover-header">
        <span class="popover-icon">🏷️</span>
        <span class="popover-term">${escapeHtml(term)}</span>
      </div>
      <div class="popover-def">${escapeHtml(definition)}</div>
      ${analogy ? `<div class="popover-analogy">💡 <strong>Analogy:</strong> ${escapeHtml(analogy)}</div>` : ""}
    `;

    popoverEl.classList.remove("hidden");
    const rect = targetEl.getBoundingClientRect();
    const popoverRect = popoverEl.getBoundingClientRect();

    let top = rect.top + window.scrollY - popoverRect.height - 10;
    let left = rect.left + window.scrollX + (rect.width / 2) - (popoverRect.width / 2);

    // Keep popover within screen bounds
    if (top < window.scrollY + 10) top = rect.bottom + window.scrollY + 10;
    if (left < 10) left = 10;
    if (left + popoverRect.width > window.innerWidth - 10) left = window.innerWidth - popoverRect.width - 10;

    popoverEl.style.top = `${top}px`;
    popoverEl.style.left = `${left}px`;
  }

  function hidePopover() {
    if (popoverEl) popoverEl.classList.add("hidden");
  }

  // Hide popover on window scroll or click outside
  window.addEventListener("scroll", hidePopover);
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".jargon-mark") && !e.target.closest(".term-pill") && !e.target.closest(".jargon-popover")) {
      hidePopover();
    }
  });

  // ── 4b. Render Output Tab Summary (Interactive Tooltips) ───────────
  function renderResults(data) {
    const rawText = data.final_answer || data.task || "";
    const dbGlossary = data.glossary || {};
    const { cleanText, termsList } = parseGlossaryAndMap(rawText, dbGlossary);

    let html = `<div class="output-passage">${cleanText}</div>`;

    if (termsList.length > 0) {
      html += `
        <div class="quick-terms-bar">
          <span class="bar-title">✨ ${termsList.length} Simplified Terms (Hover or Click to view meaning):</span>
          <div class="pills-wrapper">
            ${termsList.map(t => `
              <button class="term-pill" data-term="${escapeHtml(t.term)}" data-def="${escapeHtml(t.definition)}" data-analogy="${escapeHtml(t.analogy || "")}">
                ${escapeHtml(t.term)}
              </button>
            `).join("")}
          </div>
        </div>
      `;
    }

    outputBody.innerHTML = html;
    resIters.textContent = data.total_iterations;
    resScore.textContent = data.current_readability ? data.current_readability.toFixed(2) : "N/A";
    resStatus.textContent = data.done ? "🟢 Complete" : "🟡 Cap Reached";
    stepCountBadge.textContent = (data.history || []).length;

    // Attach Tooltip Event Listeners to both inline marks and pill buttons
    const interactiveElements = outputBody.querySelectorAll(".jargon-mark, .term-pill");
    interactiveElements.forEach(el => {
      const term = el.getAttribute("data-term");
      const def = el.getAttribute("data-def");
      const analogy = el.getAttribute("data-analogy");

      el.addEventListener("mouseenter", () => showPopover(el, term, def, analogy));
      el.addEventListener("mouseleave", hidePopover);
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        showPopover(el, term, def, analogy);
      });
    });
  }

  const STOP_WORDS = new Set([
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "up", "about", "into", "over", "after", "is", "are", "was", "were",
    "be", "been", "being", "have", "has", "had", "this", "that", "these", "those",
    "it", "its", "causes", "causing", "reduces", "reducing", "increases", "increasing",
    "overall", "heavy", "load", "across", "under", "due", "because", "severe", "suffers",
    "requiring", "requires", "experience", "experiences", "via", "using"
  ]);

  function cleanTermName(rawTerm) {
    if (!rawTerm) return "";
    let words = rawTerm.trim().split(/\s+/);
    while (words.length > 1 && STOP_WORDS.has(words[0].toLowerCase())) {
      words.shift();
    }
    // Limit to at most the last 3 words
    if (words.length > 3) {
      words = words.slice(-3);
    }
    return words.join(" ");
  }

  // Parse "term (definition)" pairs and merge with SQLite memory glossary
  function parseGlossaryAndMap(text, dbGlossary) {
    if (!text) return { cleanText: "", termsList: [] };

    // Strip any lingering HTML tags from input text
    const sanitizedInput = text.replace(/<[^>]*>/g, "");
    const termsMap = new Map();

    // 1. Populate termsMap FIRST from SQLite memory glossary (exact clean terms from backend!)
    if (dbGlossary && typeof dbGlossary === "object") {
      Object.keys(dbGlossary).forEach(key => {
        const entry = dbGlossary[key];
        if (entry && (entry.definition || entry.analogy)) {
          const cleanK = cleanTermName(key);
          const k = (cleanK || key).toLowerCase();
          termsMap.set(k, {
            term: cleanK || key,
            definition: entry.definition || "",
            analogy: entry.analogy || ""
          });
        }
      });
    }

    // 2. Parse inline parentheticals from draft only for terms not already in termsMap
    const pattern = /([A-Za-z][A-Za-z\s\-]{1,40}?)\s*\(((?:[^()]+|\([^()]*\)){8,})\)/g;
    let match;
    while ((match = pattern.exec(sanitizedInput)) !== null) {
      const rawTerm = match[1].trim();
      const definition = match[2].trim();
      const term = cleanTermName(rawTerm);
      const key = term.toLowerCase();

      if (term.length >= 2 && definition.length > 5) {
        if (!termsMap.has(key)) {
          termsMap.set(key, { term, definition, analogy: "" });
        }
      }
    }

    const termsList = Array.from(termsMap.values());

    // 3. Clean raw text to get pure plainText (strip all parentheticals & Note on lines)
    let plainText = sanitizedInput
      .replace(/\s*\((?:[^()]+|\([^()]*\)){10,}\)/g, "")
      .replace(/\n\nNote on [^:]+:.+/gs, "")
      .replace(/\s{2,}/g, " ")
      .trim();

    // 4. Non-overlapping character interval highlighting
    const matches = [];
    termsList.forEach(t => {
      if (!t.term || t.term.length < 2) return;
      const escaped = t.term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const regex = new RegExp(`\\b${escaped}\\b`, "gi");
      let m;
      while ((m = regex.exec(plainText)) !== null) {
        matches.push({
          start: m.index,
          end: m.index + m[0].length,
          matchedText: m[0],
          termObj: t
        });
      }
    });

    // Sort matches by start index ASC, then length DESC
    matches.sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));

    // Keep non-overlapping matches only
    const validMatches = [];
    let lastEnd = 0;
    for (const m of matches) {
      if (m.start >= lastEnd) {
        validMatches.push(m);
        lastEnd = m.end;
      }
    }

    // Single-pass slice builder
    let cleanText = "";
    let currentIdx = 0;
    for (const m of validMatches) {
      cleanText += escapeHtml(plainText.slice(currentIdx, m.start));
      cleanText += `<mark class="jargon-mark" data-term="${escapeHtml(m.termObj.term)}" data-def="${escapeHtml(m.termObj.definition)}" data-analogy="${escapeHtml(m.termObj.analogy || "")}">${escapeHtml(m.matchedText)}</mark>`;
      currentIdx = m.end;
    }
    cleanText += escapeHtml(plainText.slice(currentIdx));

    return { cleanText, termsList };
  }

  // 5. Render Step-by-Step Trajectory
  function renderTrajectory(history) {
    if (!history || history.length === 0) {
      trajectoryTimeline.innerHTML = `<div class="placeholder-text">No step trace recorded.</div>`;
      return;
    }

    let html = "";
    history.forEach((entry, idx) => {
      const step = entry.step || "step";
      const iteration = entry.iteration !== undefined ? entry.iteration : "?";
      const badgeClass = `badge-${step}`;

      let detailsStr = "";
      const copy = { ...entry };
      delete copy.timestamp;
      delete copy.step;

      detailsStr = JSON.stringify(copy, null, 2);

      html += `
        <div class="timeline-step">
          <div class="step-header">
            <span class="step-title">
              <span class="badge ${badgeClass}">[${step.toUpperCase()}]</span>
              Iteration ${iteration}
            </span>
            <span class="step-time">${entry.timestamp || ""}</span>
          </div>
          <div class="step-details">${escapeHtml(detailsStr)}</div>
        </div>
      `;
    });

    trajectoryTimeline.innerHTML = html;
  }

  // 6. SQLite Memory Inspector
  async function loadMemoryStore() {
    const sessionId = sessionIdInput.value.trim() || "demo_session_1";
    const query = memorySearchInput.value.trim();
    let url = `/api/memory?session_id=${encodeURIComponent(sessionId)}`;
    if (query) url += `&query=${encodeURIComponent(query)}`;

    try {
      const res = await fetch(url);
      const data = await res.json();
      if (data.results) {
        renderMemoryArray(data.results);
      } else {
        renderMemoryGrid(data.glossary || {});
      }
    } catch (err) {
      console.error("Failed to load memory store", err);
    }
  }

  function renderMemoryGrid(glossary) {
    const keys = Object.keys(glossary);
    if (keys.length === 0) {
      memoryGrid.innerHTML = `<div class="placeholder-text">No stored terms found for session.</div>`;
      return;
    }

    let html = "";
    keys.forEach(term => {
      const item = glossary[term];
      html += `
        <div class="memory-card">
          <div class="term-name">${escapeHtml(term)}</div>
          <div class="term-defn">${escapeHtml(item.definition || "(no definition)")}</div>
          ${item.analogy ? `<div class="term-defn" style="font-style:italic;">Analogy: ${escapeHtml(item.analogy)}</div>` : ""}
          <div class="term-meta">First seen: iteration ${item.iteration_first_seen}</div>
        </div>
      `;
    });
    memoryGrid.innerHTML = html;
  }

  function renderMemoryArray(arr) {
    if (!arr || arr.length === 0) {
      memoryGrid.innerHTML = `<div class="placeholder-text">No memory items match your search.</div>`;
      return;
    }

    let html = "";
    arr.forEach(item => {
      html += `
        <div class="memory-card">
          <div class="term-name">${escapeHtml(item.term)} <span style="font-size:11px; color:#10B981;">(Matched in ${item.match_in})</span></div>
          <div class="term-defn">${escapeHtml(item.definition || "(no definition)")}</div>
          ${item.analogy ? `<div class="term-defn" style="font-style:italic;">Analogy: ${escapeHtml(item.analogy)}</div>` : ""}
          <div class="term-meta">First seen: iteration ${item.iteration_first_seen}</div>
        </div>
      `;
    });
    memoryGrid.innerHTML = html;
  }

  btnRefreshMemory.addEventListener("click", loadMemoryStore);
  memorySearchInput.addEventListener("input", loadMemoryStore);

  // 7. Load History Runs
  async function loadRunHistory() {
    try {
      const res = await fetch("/api/history");
      const data = await res.json();
      const runs = data.recent_runs || [];

      if (runs.length === 0) {
        historyList.innerHTML = `<div class="placeholder-text">No JSON traces found in outputs/ yet.</div>`;
        return;
      }

      let html = "";
      runs.forEach(r => {
        html += `
          <div class="timeline-step">
            <div class="step-header">
              <span class="step-title">📄 ${escapeHtml(r.filename)}</span>
              <span class="metric-pill">Iters: ${r.iterations} | Score: ${r.readability}</span>
            </div>
            <div class="step-details">${escapeHtml(r.task)}</div>
          </div>
        `;
      });
      historyList.innerHTML = html;

    } catch (err) {
      console.error("Failed to load trace history", err);
    }
  }

  function updateTelemetry(tokens) {
    telemetryTokens.textContent = `${tokens} / 15,000`;
    const pct = Math.min(100, Math.round((tokens / 15000) * 100));
    tokenProgress.style.width = `${pct}%`;
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
});
