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
    attachBtn: $("#attach-btn"),
    attachWrap: $(".attach-wrap"),
    photoInput: $("#photo-input"),
    attachPreview: $("#attach-preview"),
    attachThumb: $("#attach-thumb"),
    attachName: $("#attach-name"),
    attachRemove: $("#attach-remove"),
  };
  const PHOTO_ONLY_TEXT = "Here is the photo.";
  let photo = null;          // { name, url } picked but not yet sent; bytes never leave the browser
  const photoUrls = [];      // object URLs shown in bubbles, released on New chat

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
    chat: (message, attachment) => request("/api/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, message, ...(attachment ? { attachment } : {}) }),
    }),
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

  const ROUTE_LINES = {
    action: "Handled by the order system: no AI model needed.",
    llm1: "Answered by the fast AI model.",
    llm2: "Answered by the frontier AI model.",
    fallback: "Shared the verified order details and offered more help.",
    human: "Passed to a customer care person.",
  };
  const humanize = (s) => String(s || "").replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  const num = (n) => Number(n || 0).toLocaleString("en-IN");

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

  function addUser(text, photoInfo) {
    setEmpty(false);
    const bubble = h("div", { class: "bubble" + (photoInfo ? " has-photo" : "") });
    if (photoInfo) {
      const img = h("img", { class: "bubble-photo", src: photoInfo.url, alt: "Your photo: " + photoInfo.name });
      img.addEventListener("load", scrollToEnd, { once: true });   // height is known only once it decodes
      bubble.append(img);
    }
    if (text) bubble.append(h("span", { class: "bubble-text", text }));
    const li = h("li", { class: "msg msg-user" }, [h("span", { class: "sr-only", text: "You said:" }), bubble]);
    els.messages.append(li);
    scrollToEnd();
    return li;
  }

  // "1,804 tokens used · naive design ~15,600 · 88% saved" or "0 tokens · no AI model needed"
  function tokenLine(tk) {
    if (!tk || typeof tk.used !== "number") return null;
    if (!tk.used) return "0 tokens · no AI model needed";
    const bits = [num(tk.used) + " tokens used" + (tk.measured === false ? " (est.)" : "")];
    if (tk.baseline) {
      const saved = typeof tk.saved_pct === "number"
        ? Math.round(tk.saved_pct)
        : Math.max(0, Math.round(100 * (1 - tk.used / tk.baseline)));
      bits.push("naive design ~" + num(tk.baseline), saved + "% saved");
    }
    return bits.join(" · ");
  }

  function whyStrip(r) {
    const trace = Array.isArray(r.trace) ? r.trace : [];
    let lines = String(r.path || "").split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 2);
    if (!lines.length) lines = [ROUTE_LINES[r.route] || "Answered by Ship-Assist."];

    const body = [h("p", { class: "why-path" }, lines.map((l) => h("span", { text: l })))];
    // the backend's second path line usually states the token comparison already; never say it twice
    const tl = lines.some((l) => /\btokens?\b/i.test(l)) ? null : tokenLine(r.tokens);
    if (tl) body.push(h("p", { class: "why-tokens", text: tl }));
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
      h("summary", null, h("span", { class: "why-toggle" }, [h("span", { class: "why-label", text: "Why this answer" }), icon("chevron")])),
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
        r.latency_ms >= 100 ? h("span", { text: "· " + (r.latency_ms / 1000).toFixed(1) + " s" }) : null,
      ]),
      card,
    ]);
    els.messages.append(li);
    setAwaiting(r.awaiting === "photo");
    scrollToEnd();
  }

  function addError(message, sendOpts, err, userLi) {
    const offline = err && (err.name === "TypeError" || /fetch|network/i.test(err.message || ""));
    const retry = h("button", { type: "button", class: "btn btn-outline" }, [icon("retry"), "Try again"]);
    const li = h("li", { class: "msg msg-error" }, [
      h("div", { class: "card", role: "alert" }, [
        icon("alert"),
        h("div", { class: "err-text" }, [
          offline ? "We couldn’t reach support just now." : "Sorry, something went wrong on our side.",
          h("span", { text: offline ? "Check your connection and try again. Your message is saved." : "Please try again in a moment. Your message is saved." }),
        ]),
        retry,
      ]),
    ]);
    retry.addEventListener("click", () => {
      if (pending) return;
      const isLast = li.nextElementSibling === null;
      li.remove();
      if (isLast && userLi && userLi.isConnected) {
        send(message, { ...sendOpts, retry: true }); // user bubble is already right above
      } else {
        if (userLi) userLi.remove(); // conversation moved on: re-post at the end
        send(message, { ...sendOpts, retry: false });
      }
    });
    els.messages.append(li);
    scrollToEnd();
    retry.focus({ preventScroll: true });
  }

  /* ---------- Photo attach (shown locally, never uploaded) ---------- */

  function setAwaiting(on) {
    els.attachWrap.classList.toggle("is-awaiting", !!on);
    els.attachBtn.setAttribute("aria-label", on ? "Add a photo (requested)" : "Add a photo");
  }
  function clearPhoto() {
    if (photo && !photo.sent) URL.revokeObjectURL(photo.url);
    photo = null;
    els.photoInput.value = "";
    els.attachThumb.replaceChildren();          // the <img> only exists while a photo is picked
    els.attachPreview.hidden = true;
    els.attachBtn.setAttribute("aria-pressed", "false");
    updateSend();
  }
  function pickPhoto(file) {
    if (!file || !/^image\//.test(file.type || "")) return;
    clearPhoto();
    photo = { name: file.name || "photo.jpg", url: URL.createObjectURL(file) };
    const img = document.createElement("img");
    img.src = photo.url;
    img.alt = "Photo to send: " + photo.name;
    els.attachThumb.replaceChildren(img);
    els.attachName.textContent = photo.name;
    els.attachPreview.hidden = false;
    els.attachBtn.setAttribute("aria-pressed", "true");
    updateSend();
    els.input.focus();
  }
  els.attachBtn.addEventListener("click", () => els.photoInput.click());
  els.photoInput.addEventListener("change", () => pickPhoto(els.photoInput.files && els.photoInput.files[0]));
  els.attachRemove.addEventListener("click", () => { clearPhoto(); els.attachBtn.focus(); });

  /* ---------- Sending ---------- */

  function setPending(on) {
    pending = on;
    els.typing.hidden = !on;
    els.chat.setAttribute("aria-busy", on ? "true" : "false");
    updateSend();
    if (on) scrollToEnd();
  }
  function updateSend() {
    els.send.disabled = pending || !(els.input.value.trim() || photo);
  }

  // opts: { retry, attachment: {kind,name}, photoInfo: {name,url} }
  async function send(text, opts) {
    opts = opts || {};
    const message = String(text || "").trim();
    if (!message || pending) return;
    const attachment = opts.attachment || null;
    const userLi = opts.retry ? els.messages.lastElementChild : addUser(opts.displayText != null ? opts.displayText : message, opts.photoInfo);
    if (attachment) setAwaiting(false);
    setPending(true);
    try {
      const r = await api.chat(message, attachment);
      addBot(r);
    } catch (err) {
      addError(message, opts, err, userLi);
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
    const text = els.input.value.trim();
    if ((!text && !photo) || pending) return;
    let attachment = null;
    let photoInfo = null;
    if (photo) {
      photoInfo = { name: photo.name, url: photo.url };
      attachment = { kind: "photo", name: photo.name };
      photo.sent = true;                 // the bubble keeps showing it; released on New chat
      photoUrls.push(photo.url);
      clearPhoto();
    }
    els.input.value = "";
    autosize();
    updateSend();
    send(text || PHOTO_ONLY_TEXT, { attachment, photoInfo, displayText: text });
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
      // only the ten scenario orders, ids "1" to "10", in order
      const demos = list
        .filter((o) => /^(?:[1-9]|10)$/.test(String(o.order_id)))
        .sort((a, b) => Number(a.order_id) - Number(b.order_id));
      if (!demos.length) return;
      els.demoList.replaceChildren(...demos.map((o) => {
        const id = String(o.order_id);
        const title = o.title || o.scenario || humanize(o.status);
        const desc = o.description || o.lesson || "";
        const b = h("button", { type: "button", class: "demo-item", role: "menuitem" }, [
          h("span", { class: "demo-scenario", text: "Order " + id + " · " + title }),
          desc ? h("span", { class: "demo-desc", text: desc }) : null,
        ]);
        // drops that scenario's sample question into the composer, ready to send or edit (never auto-sent)
        b.addEventListener("click", () => {
          els.input.value = o.try || "Where is my order " + id + "?";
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
    photoUrls.splice(0).forEach((u) => URL.revokeObjectURL(u));
    clearPhoto();
    setAwaiting(false);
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

  /* ---------- Mock backend (contract v2 shape) ---------- */

  const MOCK_ORDERS = [
    ["1", "Bluetooth speaker", "Left Mumbai, hasn't reached Pune", "No tracking scan for 3 days. The bot shares the last scan and asks the courier team to check with the delivery partner.", "Where is my order 1? It was supposed to come yesterday."],
    ["2", "Phone (128 GB)", "Arrived damaged", "Cracked screen. The bot asks for a photo, then books a free replacement pickup.", "My order 2 arrived with a cracked screen."],
    ["3", "Cotton kurta set", "Out for delivery today", "The bot shares the delivery partner's name and today's time window. Cash on delivery, ₹1,299.", "When will order 3 reach me?"],
    ["4", "Running shoes (UK 9)", "Wrong size delivered", "UK 7 came instead of UK 9. The bot asks for a photo of the label, then books an exchange pickup.", "I ordered size 9 in order 4 but got size 7."],
    ["5", "Mixer grinder", "Not shipped yet", "Still being packed, so the bot can change the delivery address (or cancel it).", "Can I change the delivery address for order 5 to Andheri West, Mumbai 400053?"],
    ["6", "Study table", "8 days late", "Held at the Jaipur hub. The bot apologises and offers to cancel it with a full refund.", "Order 6 is more than a week late."],
    ["7", "Wireless headphones", "Refund in progress", "Return passed the quality check. The bot gives the exact date the money should arrive.", "Where is my refund for order 7?"],
    ["8", "Set of 3 novels", "Missed delivery attempt", "Nobody was home yesterday. The bot reschedules delivery for a day that suits you.", "I missed the delivery for order 8, can it come tomorrow?"],
    ["9", "Kurta (return)", "Return pickup booked", "Pickup is on 29 Nov but you're away. The bot moves it to another day.", "I won't be home on 29 Nov for the order 9 pickup. Can you move it to 1 December?"],
    ["10", "Dinner set (3 boxes)", "One box missing", "Only 2 of 3 boxes arrived. The bot asks for a photo of the package, then opens an investigation.", "Order 10 only had 2 boxes, one is missing."],
  ].map(([order_id, item, title, description, tryMsg]) => ({
    order_id, item, title, description, try: tryMsg, expect: "Order system",
    scenario: title, lesson: description,
  }));
  let mockTurns = 0;
  let mockAwaitingFor = null;

  function mockReply(msg, attachment) {
    const m = msg.toLowerCase();
    mockTurns += 1;
    const base = { escalated: false, ticket_id: null, compensation: null, awaiting: null, memory: { turns: mockTurns } };
    const trace = (steps) => steps.map(([step, detail, ms]) => ({ step, detail, ms }));
    const action = (reply, steps, extra) => ({
      ...base, route: "action", model_name: "order system", confidence: 0.95, reply,
      path: "Answered by the order system from live order data: no AI model needed.\nUsed 0 tokens instead of ~15,600 (100% saved).",
      tokens: { used: 0, baseline: 15600, saved_pct: 100, measured: true, frontier: 0 },
      trace: trace(steps), latency_ms: 40 + mockTurns * 3, ...extra,
    });

    if (attachment && mockAwaitingFor) {
      const id = mockAwaitingFor;
      mockAwaitingFor = null;
      return action(id === "2"
        ? "Thanks, that photo shows the damage clearly. I’ve booked a **free replacement pickup** for order 2 on **Monday, 1 December**. Keep the phone in its box; the courier will bring the new one when they collect it."
        : "Thank you for the photo. I’ve logged it against order " + id + " and booked the next step. You’ll get an SMS with the pickup time.",
        [["photo_received", attachment.name, 2], ["order_system", "replacement pickup booked for order " + id, 18]]);
    }
    if (/human|agent|person|representative/.test(m)) {
      return { ...base, route: "human", model_name: "support agent", escalated: true, ticket_id: "TCK-" + (7000 + mockTurns),
        reply: "Of course. I’ve passed this conversation to our customer care team with everything you’ve told me, so you won’t need to repeat yourself. Someone usually replies **within 2 hours**, between 9 am and 9 pm.",
        path: "Handed to a customer care person because you asked for one.\nUsed 0 tokens instead of ~15,600 (100% saved).",
        tokens: { used: 0, baseline: 15600, saved_pct: 100, measured: true, frontier: 0 },
        confidence: 0.95, trace: trace([["intent", "request_human (0.97)", 31], ["handoff", "ticket created", 21]]), latency_ms: 58 };
    }
    const idMatch = m.match(/(?:order\s*#?|#)\s*(10|[1-9])\b/);
    const id = idMatch ? idMatch[1] : null;
    if (id === "2" || id === "4" || id === "10") {
      mockAwaitingFor = id;
      const what = id === "2" ? "the cracked screen" : id === "4" ? "the size label on the shoes" : "the package you received";
      return action("I’m sorry about that. Could you share a photo of " + what + "? Tap the camera button next to the message box. Once I have it, I’ll set up the fix right away.",
        [["order_lookup", "order " + id + " found", 4], ["order_system", "photo needed before booking", 6]], { awaiting: "photo" });
    }
    if (id === "1") {
      return action("Order 1 (Bluetooth speaker) **left the Mumbai hub for Pune on 25 Nov** and hasn’t had a scan since. I’ve asked our courier team to check with Delhivery today, and you’ll get an update by SMS within 24 hours.",
        [["order_lookup", "order 1 in transit, last scan 25 Nov", 4], ["order_system", "courier check raised", 12]]);
    }
    if (id) {
      return action("Here’s the latest on order " + id + ": everything is on track and I’ve made the change you asked for. You’ll get an SMS confirming it.",
        [["order_lookup", "order " + id + " found", 4], ["order_system", "update applied", 11]]);
    }
    if (/return|refund|policy/.test(m)) {
      return { ...base, route: "llm1", model_name: "openai/gpt-oss-20b", confidence: 0.88,
        reply: "Most items can be returned within **7 days** of delivery. Refunds reach UPI and wallets in 1–3 business days after the pickup passes its check, and cards in 5–7 days. If you share your order number, I can check yours.",
        path: "Answered by the fast AI model using the returns policy.\nUsed 1,804 tokens instead of ~15,600 (88% saved).",
        tokens: { used: 1804, baseline: 15600, saved_pct: 88, measured: true, frontier: 0 },
        trace: trace([["intent", "return_policy (0.91)", 35], ["policy_rag", "RET-1.1, REF-2.1", 52], ["llm1_answer", "drafted", 412]]), latency_ms: 499 };
    }
    return { ...base, route: "fallback", model_name: "order system", confidence: 0.7,
      reply: "Happy to help. Which order is this about? You can say “order 3” or pick one from **Try a demo order**.",
      path: "Asked for the order number before looking anything up.\nUsed 0 tokens instead of ~15,600 (100% saved).",
      tokens: { used: 0, baseline: 15600, saved_pct: 100, measured: true, frontier: 0 },
      trace: trace([["intent", "order_status (0.82)", 30], ["order_lookup", "no order number in message", 2]]), latency_ms: 32 };
  }

  function mockRequest(path, options) {
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const body = options && options.body ? JSON.parse(options.body) : {};
    if (path === "/api/health") return wait(150).then(() => ({ mode: "live" }));
    if (path === "/api/orders/sample") return wait(120).then(() => MOCK_ORDERS);
    if (path === "/api/reset") { mockTurns = 0; mockAwaitingFor = null; return wait(80).then(() => ({ ok: true })); }
    if (path === "/api/chat") {
      if (/\bfail\b/i.test(body.message || "") && !mockRequest.failedOnce) {
        mockRequest.failedOnce = true;
        return wait(500).then(() => { throw new TypeError("Failed to fetch"); });
      }
      return wait(600 + Math.random() * 400).then(() => mockReply(body.message || "", body.attachment || null));
    }
    return Promise.reject(new Error("Unknown mock path " + path));
  }

  /* ---------- Boot ---------- */

  const narrow = matchMedia("(max-width: 480px)");
  const setPlaceholder = () => {
    els.input.placeholder = narrow.matches ? "Type your question" : "Type your question, like “Where is order 3?”";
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
