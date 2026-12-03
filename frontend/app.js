/* Ship-Assist chat UI. Vanilla JS, no build step.
 * Query params:
 *   ?api=http://localhost:8000   point at another backend origin
 *   ?mock=1                      canned responses in the API contract shape (no backend needed)
 */
(function () {
  "use strict";

  const params = new URLSearchParams(location.search);
  const MOCK = params.get("mock") === "1";
  const API = (params.get("api") || "").replace(/\/+$/, "");
  const GATE = 0.8;
  const SESSION_KEY = "shipassist.session";

  const $ = (sel) => document.querySelector(sel);
  const els = {
    chat: $("#chat"),
    empty: $("#empty"),
    messages: $("#messages"),
    typing: $("#typing"),
    form: $("#composer"),
    input: $("#input"),
    send: $("#send"),
    demoFloat: $("#demo-float"),
    demoBtn: $("#demo-btn"),
    demoMenu: $("#demo-menu"),
    demoList: $("#demo-list"),
    statusDot: $("#status .status-dot"),
    statusLabel: $("#status .status-label"),
    statusModels: $("#status-models"),
    newChat: $("#new-chat-btn"),
    deckBtn: $("#deck-btn"),
    deck: $("#deck"),
    deckFrame: $("#deck-frame"),
    deckClose: $("#deck-close"),
    deckNewTab: $("#deck-newtab"),
    mockFlag: $("#mock-flag"),
  };

  let pending = false;

  /* ---------- Session id (storage may be unavailable) ---------- */

  function newId() {
    try {
      if (crypto && crypto.randomUUID) return crypto.randomUUID();
    } catch (_) { /* fall through */ }
    return "s-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
  }
  function storeGet(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  }
  function storeSet(key, value) {
    try { localStorage.setItem(key, value); } catch (_) { /* private mode etc. */ }
  }
  let sessionId = storeGet(SESSION_KEY) || newId();
  storeSet(SESSION_KEY, sessionId);

  /* ---------- HTTP ---------- */

  async function request(path, options) {
    if (MOCK) return mockRequest(path, options);
    const res = await fetch(API + path, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options && options.headers) },
    });
    if (!res.ok) {
      let detail = "";
      try { const j = await res.json(); detail = j.detail || j.error || ""; } catch (_) { /* ignore */ }
      const err = new Error(typeof detail === "string" && detail ? detail : "Server replied " + res.status);
      err.status = res.status;
      throw err;
    }
    return res.json();
  }

  const api = {
    health: () => request("/api/health", { method: "GET" }),
    orders: () => request("/api/orders/sample", { method: "GET" }),
    chat: (message) => request("/api/chat", { method: "POST", body: JSON.stringify({ session_id: sessionId, message }) }),
    reset: (id) => request("/api/reset", { method: "POST", body: JSON.stringify({ session_id: id }) }),
  };

  /* ---------- Safe mini-markdown ---------- */

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function inline(s) {
    // s is already escaped
    return s
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/__([^_]+)__/g, "<strong>$1</strong>")
      .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
  }
  function renderMarkdown(text) {
    const lines = escapeHtml(text || "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let para = [];
    let list = null; // { type: 'ul'|'ol', items: [] }
    const flushPara = () => {
      if (para.length) { out.push("<p>" + para.map(inline).join("<br>") + "</p>"); para = []; }
    };
    const flushList = () => {
      if (list) {
        out.push("<" + list.type + ">" + list.items.map((i) => "<li>" + inline(i) + "</li>").join("") + "</" + list.type + ">");
        list = null;
      }
    };
    for (const raw of lines) {
      const line = raw.trimEnd();
      const ul = /^\s*[-*•]\s+(.*)$/.exec(line);
      const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
      const heading = /^\s*#{1,6}\s+(.*)$/.exec(line);
      if (ul || ol) {
        flushPara();
        const type = ul ? "ul" : "ol";
        if (!list || list.type !== type) { flushList(); list = { type, items: [] }; }
        list.items.push((ul || ol)[1]);
      } else if (!line.trim()) {
        flushPara(); flushList();
      } else if (heading) {
        flushPara(); flushList();
        out.push("<p><strong>" + inline(heading[1]) + "</strong></p>");
      } else {
        flushList();
        para.push(line);
      }
    }
    flushPara(); flushList();
    return out.join("");
  }

  /* ---------- DOM helpers ---------- */

  function h(tag, attrs, children) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k === "html") el.innerHTML = v;
        else el.setAttribute(k, v === true ? "" : v);
      }
    }
    for (const c of [].concat(children || [])) {
      if (c == null || c === false) continue;
      el.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return el;
  }
  function icon(name) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#i-" + name);
    svg.append(use);
    return svg;
  }

  const ROUTES = {
    llm1: { label: "Fast LLM", cls: "route-llm1" },
    llm2: { label: "Frontier LLM", cls: "route-llm2" },
    human: { label: "Human agent", cls: "route-human" },
    rule: { label: "Safety filter", cls: "route-rule" },
    fallback: { label: "Order details + offer of help", cls: "route-rule" },
    action: { label: "Done by the order system", cls: "route-llm1" },
  };
  const routeOf = (r) => (r.model_name === "guardrail" ? ROUTES.rule : r.route === "fallback" && r.model_name !== "order data" ? { label: "No confident answer", cls: "route-rule" } : ROUTES[r.route]) || { label: humanize(r.route) || "Unknown", cls: "route-llm1" };

  // What an answer drew on, in plain words, read off the backend trace.
  function referred(r) {
    const steps = new Map((Array.isArray(r.trace) ? r.trace : []).map((t) => [t.step, t.detail || ""]));
    const out = [];
    if (steps.has("policy_rag")) out.push("Policy RAG");
    if ((steps.get("order_lookup") || "").startsWith("order ")) out.push("Order lookup");
    if (steps.has("guardrail_engine")) out.push("Policy rules");
    if (steps.has("order_system")) out.push("Order system action");
    if ((r.memory || {}).summarised) out.push("Summary LLM");
    if ((steps.get("intent_llm3_fallback") || "").includes("→")) out.push("Intent helper LLM");
    if (steps.has("semantic_cache")) out.push("Cached answer");
    if (steps.has("llm1_answer")) out.push("Fast LLM");
    if (steps.has("llm2_answer")) out.push(steps.has("cascade") ? "Frontier LLM (second try)" : "Frontier LLM");
    if (r.model_name === "guardrail") out.push("Safety filter");
    return out;
  }
  const pct = (x) => Math.round(Math.max(0, Math.min(1, Number(x) || 0)) * 100) + "%";
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
  const humanize = (s) => String(s || "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();

  function meter(value, large) {
    const v = Math.max(0, Math.min(1, Number(value) || 0));
    const low = v < GATE;
    const fill = h("span", { class: "meter-fill" });
    fill.style.transform = "scaleX(" + v + ")";
    return h("span", {
      class: "meter" + (large ? " meter-lg" : "") + (low ? " is-low" : ""),
      role: "img",
      "aria-label": "Confidence " + pct(v) + (low ? ", below" : ", at or above") + " the 80% gate",
    }, [
      h("span", { class: "meter-track", "aria-hidden": "true" }, [fill, h("span", { class: "meter-gate" })]),
      h("span", { class: "meter-value", "aria-hidden": "true", text: pct(v) }),
    ]);
  }

  function scrollToEnd() {
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
    requestAnimationFrame(() => els.chat.scrollTo({ top: els.chat.scrollHeight, behavior }));
  }

  let demoReady = false;
  function setEmpty(isEmpty) {
    els.empty.hidden = !isEmpty;
    // the demo-order button is a starting point only: gone once the chat starts, back on New chat
    if (els.demoFloat) els.demoFloat.hidden = !(isEmpty && demoReady);
    if (!isEmpty) closeDemo();
  }

  /* ---------- Message rendering ---------- */

  function addUser(text) {
    setEmpty(false);
    const li = h("li", { class: "msg msg-user" }, [
      h("span", { class: "sr-only", text: "You said:" }),
      h("div", { class: "bubble", text: text }),
    ]);
    els.messages.append(li);
    scrollToEnd();
    return li;
  }

  function whyStrip(r) {
    const route = routeOf(r);
    const intent = r.intent || {};
    const citations = Array.isArray(r.citations) ? r.citations : [];
    const trace = Array.isArray(r.trace) ? r.trace : [];
    const tk = r.tokens;
    const saved = tk && tk.baseline ? Math.max(0, Math.round(100 * (1 - (tk.used || 0) / tk.baseline))) : null;

    const summaryBits = [
      h("span", { class: "why-toggle" }, [h("span", { class: "why-label", text: "Why this answer" }), icon("chevron")]),
    ];

    const rows = [];
    const row = (term, ...dd) => rows.push(h("dt", { text: term }), h("dd", null, dd));

    row("Answered by", h("span", { class: "route " + route.cls, text: route.label }));
    const refs = referred(r);
    if (refs.length) row("Referred", h("div", { class: "chips" }, refs.map((x) => h("span", { class: "ref-chip", text: x }))));
    if (intent.label && intent.label !== "prompt_injection") {
      row("Topic", h("strong", { text: humanize(intent.label) }),
        typeof intent.confidence === "number" ? h("span", { class: "sub", text: " · " + pct(intent.confidence) + " sure" }) : null);
    }
    const low = (Number(r.confidence) || 0) < GATE;
    row("Confidence", meter(r.confidence, true),
      h("span", { class: "gate-note", text: low ? "below 0.8, so a person takes over" : "passes the 0.8 gate" }));
    if (citations.length) {
      row("Policy", h("div", { class: "chips" }, citations.map((c) =>
        h("span", { class: "cite", title: c.title || c.id }, [h("b", { text: c.id }), c.title ? h("span", { text: c.title }) : null]))));
    }
    if (tk && tk.baseline) {
      row("Tokens", h("span", { class: "tokens-note" }, [
        h("b", { text: (tk.used || 0).toLocaleString("en-IN") }),
        (tk.used ? (tk.measured ? " used" : " used (est.)") : " used, no model call") + " vs " + tk.baseline.toLocaleString("en-IN") + " for a naive design · ",
        h("span", { class: "tokens-saved", text: saved + "% saved" }),
      ]));
    }

    const body = [h("dl", { class: "why-grid" }, rows)];
    if (trace.length) {
      const total = r.latency_ms || trace.reduce((a2, t) => a2 + (Number(t.ms) || 0), 0);
      body.push(h("details", { class: "trace" }, [
        h("summary", null, [icon("chevron"), "Technical trace · " + trace.length + " steps", h("span", { class: "ms-total", text: total + " ms" })]),
        h("ol", { class: "trace-list" }, trace.map((t) => h("li", null, [
          h("span", { class: "trace-step", text: humanize(t.step) }),
          h("span", { class: "trace-detail", text: t.detail || "" }),
          h("span", { class: "trace-ms", text: (Number(t.ms) || 0) + " ms" }),
        ]))),
      ]));
    }

    return h("details", { class: "why" }, [
      h("summary", { "aria-label": "Why this answer: " + route.label + ", confidence " + pct(r.confidence) }, summaryBits),
      h("div", { class: "why-body" }, body),
    ]);
  }

  function addBot(r) {
    setEmpty(false);
    const handoff = r.escalated || r.route === "human";
    const card = h("div", { class: "card" });
    card.append(h("div", { class: "reply", html: renderMarkdown(r.reply) }));
    card.append(whyStrip(r));

    const li = h("li", { class: "msg msg-bot" + (handoff ? " msg-handoff" : "") }, [
      h("div", { class: "msg-head" }, [
        h("span", { class: "avatar", "aria-hidden": "true" }, icon(handoff ? "person" : "box")),
        h("span", { class: "who", text: "Ship-Assist" }),
        r.latency_ms ? h("span", { text: "· " + (r.latency_ms / 1000).toFixed(1) + " s" }) : null,
      ]),
      card,
    ]);
    els.messages.append(li);
    scrollToEnd();
  }

  function addError(message, err, userLi) {
    const offline = err && (err.name === "TypeError" || /fetch|network/i.test(err.message || ""));
    const retry = h("button", { type: "button", class: "btn btn-outline" }, [icon("retry"), "Retry"]);
    const li = h("li", { class: "msg msg-error" }, [
      h("div", { class: "card", role: "alert" }, [
        icon("alert"),
        h("div", { class: "err-text" }, [
          offline ? "Couldn’t reach Ship-Assist." : "Ship-Assist couldn’t answer that.",
          h("span", { text: offline ? "Check that the server is running, then retry. Your message is kept." : (err && err.message ? err.message + ". " : "") + "Retry to send it again." }),
        ]),
        retry,
      ]),
    ]);
    retry.addEventListener("click", () => {
      if (pending) return;
      const isLast = li.nextElementSibling === null;
      li.remove();
      if (isLast && userLi && userLi.isConnected) {
        send(message, { retry: true }); // user bubble is already right above
      } else {
        if (userLi) userLi.remove(); // conversation moved on: re-post at the end
        send(message);
      }
    });
    els.messages.append(li);
    scrollToEnd();
    retry.focus({ preventScroll: true });
  }

  /* ---------- Sending ---------- */

  function setPending(on) {
    pending = on;
    els.typing.hidden = !on;
    els.chat.setAttribute("aria-busy", on ? "true" : "false");
    updateSend();
    if (on) scrollToEnd();
  }
  function updateSend() {
    els.send.disabled = pending || !els.input.value.trim();
  }

  async function send(text, opts) {
    const message = String(text || "").trim();
    if (!message || pending) return;
    const userLi = opts && opts.retry ? els.messages.lastElementChild : addUser(message);
    setPending(true);
    try {
      const r = await api.chat(message);
      addBot(r);
    } catch (err) {
      addError(message, err, userLi);
    } finally {
      setPending(false);
    }
  }

  function autosize() {
    els.input.style.height = "auto";
    els.input.style.height = Math.min(els.input.scrollHeight, 152) + "px";
  }

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = els.input.value;
    if (!text.trim() || pending) return;
    els.input.value = "";
    autosize();
    updateSend();
    send(text);
  });
  els.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      els.form.requestSubmit ? els.form.requestSubmit() : els.form.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  });
  els.input.addEventListener("input", () => { autosize(); updateSend(); });

  document.querySelectorAll(".starter").forEach((b) =>
    b.addEventListener("click", () => send(b.dataset.prompt || b.textContent)));

  function insertAtCaret(text) {
    const el = els.input;
    const start = el.selectionStart ?? el.value.length;
    const end = el.selectionEnd ?? el.value.length;
    const before = el.value.slice(0, start);
    const after = el.value.slice(end);
    const pre = before && !/\s$/.test(before) ? " " : "";
    const post = after && !/^\s/.test(after) ? " " : (after ? "" : " ");
    el.value = before + pre + text + post + after;
    const caret = (before + pre + text + post).length;
    el.focus();
    el.setSelectionRange(caret, caret);
    autosize();
    updateSend();
  }

  /* ---------- Header: health ---------- */

  async function loadHealth() {
    if (MOCK) els.mockFlag.hidden = false;
    try {
      const hlt = await api.health();
      const live = hlt.mode === "live";
      els.statusDot.dataset.state = MOCK ? "mock" : live ? "live" : "offline";
      els.statusLabel.textContent = MOCK ? "Mock mode" : live ? "Live" : "Offline mode";
      els.statusModels.textContent = "";
      const title = MOCK
        ? "Canned demo responses, no backend calls"
        : live
          ? "Fast and frontier LLMs are online"
          : "No model keys configured: answers come from the rules engine and policy retrieval only";
      els.statusDot.parentElement.title = title;
    } catch (_) {
      els.statusDot.dataset.state = "down";
      els.statusLabel.textContent = "Server unreachable";
      els.statusModels.textContent = "";
      els.statusDot.parentElement.title = "GET /api/health failed. Messages will show a retry.";
    }
  }

  /* ---------- Demo orders ---------- */

  function closeDemo() {
    if (!els.demoMenu || els.demoMenu.hidden) return;
    els.demoMenu.hidden = true;
    els.demoBtn.setAttribute("aria-expanded", "false");
  }
  function openDemo() {
    els.demoMenu.hidden = false;
    els.demoBtn.setAttribute("aria-expanded", "true");
    const first = els.demoList.querySelector("button");
    if (first) first.focus();
  }

  async function loadOrders() {
    try {
      const list = await api.orders();
      if (!Array.isArray(list) || !list.length) return;
      els.demoList.replaceChildren(...list.slice(0, 8).map((o) => {
        const short = o.order_id.slice(0, 8);
        const b = h("button", { type: "button", class: "demo-item", role: "menuitem", title: o.lesson || "" }, [
          h("span", { class: "demo-top" }, [h("b", { class: "demo-id", text: short }), h("span", { class: "demo-expect", text: o.expect || "" })]),
          h("span", { class: "demo-scenario", text: o.scenario || humanize(o.status) }),
          h("span", { class: "demo-meta", text: [o.product_category, o.item_price != null ? inr(o.item_price) : null].filter(Boolean).join(" · ") }),
        ]);
        // drops a realistic question about that order (full id inside) into the composer, ready to send or edit
        b.addEventListener("click", () => {
          els.input.value = (o.try || "Order " + short).replace(short, o.order_id);
          els.input.dispatchEvent(new Event("input", { bubbles: true }));
          closeDemo();
          els.input.focus();
        });
        return b;
      }));
      demoReady = true;
      setEmpty(!els.messages.children.length);
    } catch (_) {
      demoReady = false;
    }
  }
  if (els.demoBtn) {
    els.demoBtn.addEventListener("click", () => (els.demoMenu.hidden ? openDemo() : closeDemo()));
    document.addEventListener("click", (e) => { if (!els.demoFloat.contains(e.target)) closeDemo(); });
    els.demoFloat.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { closeDemo(); els.demoBtn.focus(); }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const items = [...els.demoList.querySelectorAll("button")];
        const i = items.indexOf(document.activeElement);
        if (i === -1) return;
        e.preventDefault();
        items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
      }
    });
  }

  /* ---------- New chat ---------- */

  els.newChat.addEventListener("click", async () => {
    const old = sessionId;
    sessionId = newId();
    storeSet(SESSION_KEY, sessionId);
    els.messages.replaceChildren();
    setPending(false);
    setEmpty(true);
    els.input.value = "";
    autosize();
    updateSend();
    els.input.focus();
    try { await api.reset(old); } catch (_) { /* new id already isolates the conversation */ }
  });

  /* ---------- Deck overlay ---------- */

  const deckUrl = API ? API + "/deck" : location.protocol === "file:" ? "../deck/index.html" : "/deck";
  els.deckNewTab.href = deckUrl;
  let lastFocus = null;

  function openDeck() {
    lastFocus = document.activeElement;
    if (els.deckFrame.getAttribute("src") !== deckUrl) els.deckFrame.setAttribute("src", deckUrl);
    if (typeof els.deck.showModal === "function") els.deck.showModal();
    else els.deck.setAttribute("open", "");
    els.deckClose.focus();
  }
  function closeDeck() {
    if (els.deck.open && typeof els.deck.close === "function") els.deck.close();
    else els.deck.removeAttribute("open");
  }
  els.deckBtn.addEventListener("click", openDeck);
  els.deckClose.addEventListener("click", closeDeck);
  els.deck.addEventListener("close", () => { if (lastFocus) lastFocus.focus(); });
  // Esc pressed while focus is inside the iframe never reaches the dialog; listen there too when same-origin.
  els.deckFrame.addEventListener("load", () => {
    try {
      els.deckFrame.contentWindow.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDeck(); });
    } catch (_) { /* cross-origin: native dialog Esc still works once focus leaves the frame */ }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && els.deck.open) closeDeck(); });

  /* ---------- Mock backend (contract shape) ---------- */

  const MOCK_ORDERS = [
    { order_id: "SZ-10482", product_category: "Mobile", item_price: 18999, status: "in_transit" },
    { order_id: "SZ-20917", product_category: "LifeStyle", item_price: 1299, status: "delivered" },
    { order_id: "SZ-31254", product_category: "Home", item_price: 7450, status: "delayed" },
    { order_id: "SZ-44031", product_category: "Electronics", item_price: 32990, status: "delivered" },
    { order_id: "SZ-58620", product_category: "Books", item_price: 499, status: "processing" },
  ];
  let mockTurns = 0;

  function mockReply(msg) {
    const m = msg.toLowerCase();
    mockTurns += 1;
    const memory = { summarised: mockTurns > 4, summary: mockTurns > 4 ? "Customer asked about order SZ-31254 (Home, delayed 4 days); goodwill credit already offered." : null, turns: mockTurns };
    const base = { escalated: false, ticket_id: null, compensation: null, memory };
    const trace = (steps) => steps.map(([step, detail, ms]) => ({ step, detail, ms }));

    if (/human|agent|person|representative/.test(m)) {
      return { ...base, route: "human", model_name: "handoff", escalated: true, ticket_id: "TCK-" + (7000 + mockTurns),
        reply: "Of course. I’ve passed this conversation to a Shopzilla support agent with everything you’ve told me so far, so you won’t need to repeat yourself.\n\nTypical first response is **within 2 hours** between 9 am and 9 pm.",
        intent: { label: "request_human", category: "escalation", confidence: 0.97, complexity: "simple", signals: ["explicit human request"] },
        confidence: 0.95, citations: [{ id: "ESC-1.1", title: "Customer asks for a human", score: 0.91 }, { id: "BOT-1.2", title: "Never block a handoff", score: 0.77 }],
        trace: trace([["classify", "intent=request_human (0.97)", 38], ["policy", "ESC-1.1 forces L3", 4], ["ticket", "created TCK queue=general", 21]]), latency_ms: 71 };
    }
    if (/refund|money back/.test(m)) {
      return { ...base, route: "human", model_name: "handoff", escalated: true, ticket_id: "TCK-" + (8100 + mockTurns),
        reply: "I can’t issue refunds myself, but I’ve opened a ticket with our refunds team. Here’s what to expect:\n\n- **UPI / wallet:** 1–3 business days after the pickup quality check\n- **Card / netbanking:** 5–7 business days\n- **Cash on delivery:** 7–10 days by bank transfer, once an agent verifies your bank details\n\nAn agent will confirm the amount and the method with you in this chat.",
        intent: { label: "refund_request", category: "refund", confidence: 0.93, complexity: "simple", signals: ["refund keyword"] },
        confidence: 0.88, citations: [{ id: "REF-1.1", title: "Bot never executes refunds", score: 0.94 }, { id: "REF-2.1", title: "Refund timelines by payment method", score: 0.89 }],
        trace: trace([["classify", "intent=refund_request (0.93)", 41], ["retrieve", "top-3 clauses, best 0.94", 63], ["guardrail", "refund ⇒ human (REF-1.1)", 2], ["llm1", "drafted policy explainer", 412], ["ticket", "refund queue", 18]]), latency_ms: 536 };
    }
    if (/damage|broken|cracked/.test(m)) {
      return { ...base, route: "llm2", model_name: "openai/gpt-oss-120b",
        compensation: { amount: 200, type: "SuperCoins" },
        reply: "I’m sorry your item arrived damaged. Here’s how we’ll fix it:\n\n1. Share two photos of the item and the outer box.\n2. I’ll book a **free replacement pickup** within the 7-day window for electronics.\n3. The replacement ships as soon as the pickup passes inspection.\n\nI’ve also added **₹200 in SuperCoins** to your account for the trouble.",
        intent: { label: "damaged_item", category: "returns", confidence: 0.86, complexity: "complex", signals: ["damage", "negative sentiment"] },
        confidence: 0.84, citations: [{ id: "RET-1.2", title: "Electronics: replacement only, 7 days", score: 0.88 }, { id: "CMP-1.1", title: "Goodwill cap ₹200 or 10%", score: 0.81 }, { id: "TONE-1.1", title: "Apologise once, then act", score: 0.64 }],
        trace: trace([["classify", "intent=damaged_item, complex", 44], ["route", "L2 → frontier", 1], ["retrieve", "3 clauses", 58], ["llm2", "answer drafted", 1820], ["guardrail", "compensation ₹200 within cap", 3], ["verify", "confidence 0.84 ≥ 0.8", 310]]), latency_ms: 2236 };
    }
    if (/cancel/.test(m)) {
      return { ...base, route: "llm1", model_name: "openai/gpt-oss-20b",
        reply: "I can help with that. Orders can be cancelled free of charge **until they’re shipped**. Which order would you like to cancel? You can tap one of the demo orders below to add its ID.",
        intent: { label: "cancel_order", category: "cancellation", confidence: 0.91, complexity: "simple", signals: ["cancel keyword", "no order id"] },
        confidence: 0.9, citations: [{ id: "CAN-1.1", title: "Free cancellation before dispatch", score: 0.9 }],
        trace: trace([["classify", "intent=cancel_order (0.91)", 36], ["retrieve", "CAN-1.1", 49], ["llm1", "asked for order id", 286]]), latency_ms: 371 };
    }
    if (/sz-31254|late|delay/.test(m)) {
      return { ...base, route: "llm1", model_name: "openai/gpt-oss-20b", compensation: { amount: 200, type: "SuperCoins" },
        reply: "Order **SZ-31254** (Home) is running **4 days late**. The courier now shows delivery by **Tuesday**.\n\nBecause it’s 3–6 days late, I’ve added ₹200 in SuperCoins as an apology. If it hasn’t arrived by then, tell me and I’ll offer a cancellation with a full refund.",
        intent: { label: "delivery_delay", category: "orders", confidence: 0.74, complexity: "simple", signals: ["order id present", "delay"] },
        confidence: 0.72, citations: [{ id: "ORD-3.2", title: "Delay compensation bands", score: 0.86 }, { id: "CMP-1.1", title: "Goodwill cap ₹200 or 10%", score: 0.8 }],
        trace: trace([["classify", "intent=delivery_delay (0.74)", 40], ["lookup", "SZ-31254 delayed 4d", 6], ["retrieve", "2 clauses", 52], ["llm1", "answer drafted", 301], ["verify", "0.72 < 0.8 gate, kept (L1 info)", 210]]), latency_ms: 609 };
    }
    // default: tracking
    const id = (msg.match(/SZ-\d{5}/i) || [])[0];
    return { ...base, route: "llm1", model_name: "openai/gpt-oss-20b",
      reply: id
        ? "Order **" + id.toUpperCase() + "** is in transit and should reach you by **Friday**. You’ll get an SMS when it’s out for delivery."
        : "Happy to check. Could you share your **order ID**? It starts with SZ- and is in your order confirmation. You can also tap a demo order below.",
      intent: { label: "order_status", category: "orders", confidence: 0.89, complexity: "simple", signals: id ? ["order id present"] : ["no order id"] },
      confidence: id ? 0.92 : 0.86, citations: [{ id: "ORD-1.1", title: "Sharing tracking status", score: 0.83 }],
      trace: trace([["classify", "intent=order_status (0.89)", 35], ["lookup", id ? id + " found" : "no id in message", 4], ["llm1", "answer drafted", 244]]), latency_ms: 283 };
  }

  function mockRequest(path, options) {
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const body = options && options.body ? JSON.parse(options.body) : {};
    if (path === "/api/health") return wait(150).then(() => ({ groq: true, frontier: true, frontier_model: "openai/gpt-oss-120b", llm1_model: "openai/gpt-oss-20b", mode: "live" }));
    if (path === "/api/orders/sample") return wait(120).then(() => MOCK_ORDERS);
    if (path === "/api/reset") { mockTurns = 0; return wait(80).then(() => ({ ok: true })); }
    if (path === "/api/chat") {
      if (/\bfail\b/i.test(body.message || "") && !mockRequest.failedOnce) {
        mockRequest.failedOnce = true;
        return wait(500).then(() => { throw new TypeError("Failed to fetch"); });
      }
      return wait(700 + Math.random() * 500).then(() => mockReply(body.message || ""));
    }
    return Promise.reject(new Error("Unknown mock path " + path));
  }

  /* ---------- Boot ---------- */

  const narrow = matchMedia("(max-width: 480px)");
  const setPlaceholder = () => {
    els.input.placeholder = narrow.matches ? "Describe the issue, include order ID" : "Describe the issue, include order ID";
  };
  setPlaceholder();
  // the demo-order button floats just under the header, whatever height the header wraps to
  const topbar = document.querySelector(".topbar");
  const syncTopbar = () => document.documentElement.style.setProperty("--topbar-h", (topbar ? topbar.offsetHeight : 55) + "px");
  syncTopbar();
  addEventListener("resize", syncTopbar);
  if (narrow.addEventListener) narrow.addEventListener("change", setPlaceholder);

  // "Try in chat" links from the How-it-works page arrive as ?q=<message>: prefill, don't auto-send
  try {
    const q = new URLSearchParams(location.search).get("q");
    if (q) {
      els.input.value = q.slice(0, 2000);
      els.input.dispatchEvent(new Event("input", { bubbles: true }));
      els.input.focus();
      history.replaceState(null, "", location.pathname);
    }
  } catch (_) { /* no prefill */ }

  loadHealth();
  loadOrders();
  updateSend();
  els.input.focus({ preventScroll: true });
})();
