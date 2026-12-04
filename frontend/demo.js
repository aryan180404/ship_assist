/* Ship-Assist demo conversation: plays a scripted customer chat against /api/chat in one fresh
   session, then shows ONE summary for the whole conversation (routes + tokens). */
(() => {
  "use strict";

  const params = new URLSearchParams(location.search);
  const MOCK = params.get("mock") === "1" || params.get("mock") === "instant";
  const INSTANT = MOCK && (params.get("instant") === "1" || params.get("mock") === "instant"); // finished state at once
  const MOCK_FAIL_AT = MOCK ? parseInt(params.get("fail") || "", 10) : NaN; // 1-based, fails once
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const ROUTES = {
    action:   { label: "Order system", note: "live order data and rules" },
    llm1:     { label: "Fast LLM", note: "small, quick model" },
    llm2:     { label: "Frontier LLM", note: "large model for harder questions" },
    fallback: { label: "Offered help", note: "verified facts plus an offer of help" },
    human:    { label: "Customer care", note: "passed to a person" },
  };
  const ROUTE_ORDER = ["action", "llm1", "llm2", "fallback", "human"];

  const $ = (id) => document.getElementById(id);
  const els = {
    play: $("play-btn"), playLabel: $("play-label"), progress: $("progress"),
    messages: $("messages"), typing: $("typing"), summary: $("summary"), mockFlag: $("mock-flag"),
  };

  const state = { script: null, session: "", idx: 0, results: [], running: false, userShown: -1, mockFailed: false };

  /* ---------- helpers ---------- */

  const sleep = (ms) => (INSTANT ? Promise.resolve() : new Promise((r) => setTimeout(r, ms)));
  const fmt = (n) => Math.round(n || 0).toLocaleString("en-IN");
  const newSession = () => "demo-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
  const words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
  const say = (n) => (n >= 0 && n < words.length ? words[n] : String(n));
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function inline(s) { // s is already escaped
    return s
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/__([^_]+)__/g, "<strong>$1</strong>");
  }
  function renderMarkdown(text) {
    const lines = escapeHtml(text || "").replace(/\r\n?/g, "\n").split("\n");
    const out = [];
    let para = [];
    let list = null;
    const flushPara = () => { if (para.length) { out.push("<p>" + para.map(inline).join("<br>") + "</p>"); para = []; } };
    const flushList = () => {
      if (list) { out.push("<" + list.type + ">" + list.items.map((i) => "<li>" + inline(i) + "</li>").join("") + "</" + list.type + ">"); list = null; }
    };
    for (const raw of lines) {
      const line = raw.trimEnd();
      const ul = /^\s*[-*•]\s+(.*)$/.exec(line);
      const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
      if (ul || ol) {
        flushPara();
        const type = ul ? "ul" : "ol";
        if (!list || list.type !== type) { flushList(); list = { type, items: [] }; }
        list.items.push((ul || ol)[1]);
      } else if (!line.trim()) { flushPara(); flushList(); }
      else { flushList(); para.push(line.replace(/^\s*#{1,6}\s+/, "")); }
    }
    flushPara(); flushList();
    return out.join("");
  }

  function el(tag, cls, html) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }
  const icon = (id) => '<svg class="icon" aria-hidden="true"><use href="#' + id + '"/></svg>';

  function reveal(node) {
    if (INSTANT) return;
    const rect = node.getBoundingClientRect();
    if (rect.bottom > window.innerHeight - 24 || rect.top < 0) {
      node.scrollIntoView({ block: "end", behavior: reduceMotion ? "auto" : "smooth" });
    }
  }

  /* ---------- API (live or mock) ---------- */

  class ApiError extends Error {
    constructor(kind, status) { super(kind); this.kind = kind; this.status = status; }
  }

  async function request(url, opts) {
    let res;
    try {
      res = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
    } catch (_) {
      throw new ApiError("network", 0);
    }
    if (res.status === 429) throw new ApiError("rate", 429);
    if (!res.ok) throw new ApiError(res.status === 404 ? "missing" : "server", res.status);
    try { return await res.json(); } catch (_) { throw new ApiError("server", res.status); }
  }

  const api = MOCK ? {
    script: async () => { await sleep(150); return MOCK_SCRIPT; },
    chat: async (i) => {
      await sleep(700 + Math.random() * 500);
      if (i + 1 === MOCK_FAIL_AT && !state.mockFailed) { state.mockFailed = true; throw new ApiError("rate", 429); }
      return MOCK_REPLIES[i] || MOCK_REPLIES[MOCK_REPLIES.length - 1];
    },
  } : {
    script: () => request("/api/demo-script"),
    chat: (i, item) => {
      const body = { session_id: state.session, message: (item.text || "").trim() || "Here is the photo." };
      if (item.attachment) body.attachment = item.attachment;
      return request("/api/chat", { method: "POST", body: JSON.stringify(body) });
    },
  };

  /* ---------- rendering ---------- */

  function renderUser(i, item) {
    const li = el("li", "msg msg-user");
    li.id = "m-" + (i + 1);
    li.dataset.n = i + 1;
    const bubble = el("div", "bubble");
    if (item.attachment) {
      const tile = el("div", "photo-tile", icon("i-photo") + "<span></span>");
      tile.querySelector("span").textContent = item.attachment.name || "photo.jpg";
      tile.setAttribute("aria-label", "Photo attached: " + (item.attachment.name || "photo"));
      tile.setAttribute("role", "img");
      bubble.appendChild(tile);
    }
    if ((item.text || "").trim()) bubble.appendChild(document.createTextNode(item.text));
    li.appendChild(bubble);
    els.messages.appendChild(li);
    reveal(li);
  }

  function renderBot(i, data) {
    const human = data.route === "human";
    const li = el("li", "msg msg-bot" + (human ? " msg-handoff" : ""));
    li.id = "r-" + (i + 1);
    const head = el("div", "msg-head",
      '<span class="avatar">' + icon(human ? "i-person" : "i-box") + '</span><span class="who"></span>');
    head.querySelector(".who").textContent = human ? "Ship-Assist · passed to customer care" : "Ship-Assist";
    const card = el("div", "card");
    const reply = el("div", "reply", renderMarkdown(data.reply || "Sorry, I didn’t get a reply for that one."));
    card.appendChild(reply);
    li.append(head, card);
    els.messages.appendChild(li);
    reveal(li);
  }

  function renderError(err) {
    clearError();
    const rate = err && err.kind === "rate";
    const missing = err && err.kind === "missing" && !state.script;
    const server = err && (err.kind === "server" || err.kind === "missing") && !missing;
    const title = rate
      ? "The assistant is getting a lot of messages right now."
      : missing ? "The demo script isn’t available on this server yet."
      : server ? "Something went wrong on our side."
      : "We couldn’t reach the assistant.";
    const hint = rate
      ? "Give it a few seconds, then retry. The conversation picks up where it stopped."
      : missing ? "Try again in a minute, or start your own chat from the home page."
      : server ? "Give it a moment, then retry. The conversation picks up where it stopped."
      : "Check your connection, then retry. The conversation picks up where it stopped.";
    const li = el("li", "msg msg-error");
    li.id = "demo-error";
    li.setAttribute("role", "alert");
    const card = el("div", "card",
      icon("i-alert") + '<div class="err-text"><strong></strong><span></span></div>' +
      '<button type="button" class="btn btn-outline btn-retry">' + icon("i-retry") + "<span>Retry</span></button>");
    card.querySelector("strong").textContent = title;
    card.querySelector(".err-text span").textContent = hint;
    card.querySelector(".btn-retry").addEventListener("click", () => { clearError(); run(); });
    li.appendChild(card);
    els.messages.appendChild(li);
    reveal(li);
    card.querySelector(".btn-retry").focus({ preventScroll: true });
  }
  function clearError() { const e = $("demo-error"); if (e) e.remove(); }

  function setProgress(text) { els.progress.textContent = text; }
  function setTyping(on) {
    els.typing.hidden = !on;
    if (on) reveal(els.typing);
  }

  /* ---------- summary ---------- */

  function renderSummary() {
    const rs = state.results;
    const n = rs.length;
    const counts = Object.fromEntries(ROUTE_ORDER.map((k) => [k, 0]));
    let used = 0, baseline = 0, zero = 0;
    rs.forEach((r) => {
      if (r.route in counts) counts[r.route] += 1;
      const t = r.tokens || {};
      used += +t.used || 0;
      baseline += +t.baseline || 0;
      if (!(+t.used)) zero += 1;
    });
    const savedPct = baseline > 0 ? Math.max(0, 100 * (1 - used / baseline)) : 0;
    const pctText = savedPct >= 99.95 || savedPct === 0 ? Math.round(savedPct) + "%" : savedPct.toFixed(1) + "%";
    const usedW = baseline > 0 ? Math.max(used > 0 ? 0.6 : 0, (100 * used) / baseline) : 0;

    const lead = zero === n
      ? "Every reply came straight from the system, without calling an AI model."
      : cap(say(zero)) + " of the " + say(n) + " replies used no AI tokens at all. " +
        (n - zero === 1 ? "The other one used " : "The other " + say(n - zero) + " used ") + fmt(used) + " tokens" +
        (n - zero === 1 ? "." : " between them.");

    const s = els.summary;
    s.innerHTML = "";
    s.appendChild(el("h2", "summary-title", "How the " + escapeHtml(say(n)) + " messages were handled"));
    s.lastChild.id = "summary-title";
    s.appendChild(el("p", "summary-lead", escapeHtml(lead)));

    // Route breakdown
    const grid = el("div", "summary-grid");
    const routesBox = el("div", "summary-block");
    routesBox.appendChild(el("h3", "", "Who answered"));
    const ul = el("ul", "route-list");
    ROUTE_ORDER.forEach((k) => {
      const li = el("li", "route-row" + (counts[k] ? "" : " is-zero"));
      li.innerHTML = '<span class="rdot rdot-' + k + '" aria-hidden="true"></span>' +
        '<span class="route-name">' + ROUTES[k].label + '</span>' +
        '<span class="route-note">' + ROUTES[k].note + '</span>' +
        '<span class="route-count">' + counts[k] + "</span>";
      ul.appendChild(li);
    });
    routesBox.appendChild(ul);

    // Tokens
    const tokBox = el("div", "summary-block");
    tokBox.appendChild(el("h3", "", "Tokens"));
    tokBox.appendChild(el("p", "saved-line",
      '<span class="saved-pct">' + pctText + '</span> <span class="saved-word">fewer tokens than a naive design</span>'));
    const bars = el("div", "bars");
    bars.innerHTML =
      '<div class="bar-row"><div class="bar-label"><span>Ship-Assist</span><b>' + fmt(used) + '</b></div>' +
      '<div class="bar-track" aria-hidden="true"><span class="bar-fill bar-used" style="--w:' + usedW.toFixed(2) + '%"></span></div></div>' +
      '<div class="bar-row"><div class="bar-label"><span>Naive design</span><b>' + fmt(baseline) + '</b></div>' +
      '<div class="bar-track" aria-hidden="true"><span class="bar-fill bar-base" style="--w:' + (baseline > 0 ? 100 : 0) + '%"></span></div></div>';
    tokBox.appendChild(bars);
    tokBox.appendChild(el("p", "bars-note",
      "Naive design: every message sent to the Frontier LLM with the whole policy and the full chat history."));
    grid.append(routesBox, tokBox);
    s.appendChild(grid);

    // Per-message route strip
    const stripBox = el("div", "summary-block strip-block");
    stripBox.appendChild(el("h3", "", "Message by message"));
    const strip = el("ol", "route-strip");
    rs.forEach((r, i) => {
      const k = r.route in ROUTES ? r.route : "fallback";
      const li = el("li");
      const b = el("button", "strip-chip chip-" + k, String(i + 1));
      b.type = "button";
      const text = (state.script.messages[i] && state.script.messages[i].text) || "";
      b.setAttribute("aria-label", "Message " + (i + 1) + ": " + ROUTES[k].label + ". " + text);
      b.title = (i + 1) + " · " + ROUTES[k].label + (text ? " · " + text : "");
      b.addEventListener("click", () => jumpTo(i + 1));
      li.appendChild(b);
      strip.appendChild(li);
    });
    stripBox.appendChild(strip);
    stripBox.appendChild(el("p", "strip-note", "Tap a number to jump to that message."));
    s.appendChild(stripBox);

    s.hidden = false;
    requestAnimationFrame(() => s.classList.add("is-in"));
    if (!INSTANT) s.scrollIntoView({ block: "start", behavior: reduceMotion ? "auto" : "smooth" });
    s.focus({ preventScroll: true });
  }

  function jumpTo(n) {
    const node = $("m-" + n);
    if (!node) return;
    node.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    [node, $("r-" + n)].forEach((x) => {
      if (!x) return;
      x.classList.remove("is-flash");
      void x.offsetWidth;
      x.classList.add("is-flash");
      setTimeout(() => x.classList.remove("is-flash"), 1600);
    });
  }

  /* ---------- playback ---------- */

  function reset() {
    state.session = newSession();
    state.idx = 0;
    state.results = [];
    state.userShown = -1;
    els.messages.innerHTML = "";
    els.summary.hidden = true;
    els.summary.classList.remove("is-in");
    els.summary.innerHTML = "";
  }

  async function run() {
    if (state.running) return;
    state.running = true;
    els.play.disabled = true;
    els.playLabel.textContent = "Playing…";
    try {
      if (!state.script) {
        setProgress("Loading the conversation…");
        const sc = await api.script();
        const msgs = Array.isArray(sc && sc.messages) ? sc.messages.filter((m) => m && (m.text || m.attachment)) : [];
        if (!msgs.length) throw new ApiError("server", 0);
        state.script = { title: sc.title || "", messages: msgs };
      }
      const total = state.script.messages.length;
      while (state.idx < total) {
        const i = state.idx;
        const item = state.script.messages[i];
        if (state.userShown < i) {
          if (i > 0) await sleep(650);
          renderUser(i, item);
          state.userShown = i;
        }
        setProgress("Message " + (i + 1) + " of " + total);
        await sleep(250);
        setTyping(true);
        const data = await api.chat(i, item);
        setTyping(false);
        state.results.push(data || {});
        renderBot(i, data || {});
        state.idx += 1;
      }
      setProgress("All " + say(total) + " messages answered.");
      renderSummary();
      els.playLabel.textContent = "Play again";
      els.play.dataset.done = "1";
    } catch (err) {
      setTyping(false);
      setProgress(state.script ? "Paused at message " + (state.idx + 1) + "." : "");
      renderError(err);
      els.playLabel.textContent = state.idx > 0 ? "Paused" : "Play the conversation";
    } finally {
      state.running = false;
      els.play.disabled = !!$("demo-error") && state.idx > 0;
    }
  }

  els.play.addEventListener("click", () => {
    if (state.running) return;
    clearError();
    if (els.play.dataset.done || state.idx === 0) { delete els.play.dataset.done; reset(); }
    run();
  });

  /* ---------- mock fixture (?mock=1): contract-shaped, used only for local checks ---------- */

  function tok(used, baseline) {
    return { used, baseline, saved_pct: Math.round(1000 * (1 - used / baseline)) / 10, measured: true, frontier: 0 };
  }
  var MOCK_SCRIPT = {
    title: "One customer, ten messages",
    messages: [
      { text: "Hi, where is my order 1? It was supposed to come yesterday.", attachment: null },
      { text: "It’s a birthday gift, so I really need it by the weekend. Can you hurry them up?", attachment: null },
      { text: "Also, my order 2 arrived with a cracked screen.", attachment: null },
      { text: "Here you go.", attachment: { kind: "photo", name: "cracked-screen.jpg" } },
      { text: "Can I change the delivery address for order 5 to Andheri West, Mumbai 400053?", attachment: null },
      { text: "I missed the delivery for order 8, can it come tomorrow?", attachment: null },
      { text: "Where is my refund for order 7?", attachment: null },
      { text: "Order 6 is more than a week late. Please just cancel it.", attachment: null },
      { text: "If a refund goes to UPI and the bank holds it, who do I chase, you or the bank?", attachment: null },
      { text: "Thanks. One last thing: I was charged a PayLater fee I don’t recognise. Can a person look at it?", attachment: null },
    ],
  };
  var MOCK_REPLIES = [
    { route: "action", reply: "Your **Bluetooth speaker** (order 1) left the Mumbai hub for Pune on **25 Nov**, and there hasn’t been a scan since. I’ve asked our courier team to check with Delhivery and you’ll get an update by SMS within **24 hours**.", tokens: tok(0, 15620) },
    { route: "llm1", reply: "I understand, a birthday gift can’t be late. I’ve marked the courier check as **urgent** and noted that you need it **before Saturday**. If it isn’t moving by tomorrow evening, I’ll offer you a replacement or a full refund, whichever you prefer.", tokens: tok(612, 15910) },
    { route: "action", reply: "I’m sorry your **phone** arrived damaged. Could you send a **photo of the cracked screen**? Once I have it, I’ll book a free replacement pickup straight away.", tokens: tok(0, 16120) },
    { route: "action", reply: "Thanks, that’s clear. I’ve booked a **free replacement pickup** for **30 Nov** at your Koramangala address. The new phone ships as soon as the old one is collected.", tokens: tok(0, 16380) },
    { route: "action", reply: "Done. Order 5 hasn’t shipped yet, so I’ve changed the delivery address to **Andheri West, Mumbai 400053**. The delivery date stays **2 Dec**.", tokens: tok(0, 16590) },
    { route: "action", reply: "No problem. India Post will try order 8 again **tomorrow, 29 Nov**, between **10 am and 6 pm**. You’ll get a text when it’s out for delivery.", tokens: tok(0, 16790) },
    { route: "action", reply: "Your return for order 7 passed the quality check on **26 Nov**. The refund of **₹1,999** is on its way to your **UPI** account and should arrive by **29 Nov**.", tokens: tok(0, 16980) },
    { route: "action", reply: "I’m sorry, order 6 has been held at the Jaipur hub for a week. I’ve **cancelled it** and started a **full refund of ₹6,999** to your PayLater account.", tokens: tok(0, 17190) },
    { route: "llm2", reply: "Once we’ve sent a refund, it’s with your bank. If it hasn’t arrived **2 working days** after the date we gave, share the reference number from this chat with your bank. If they can’t trace it, tell us and we’ll raise it with our payments team.", tokens: tok(1480, 17460) },
    { route: "human", reply: "That needs a person to look at your account, so I’ve passed this chat to **customer care** with everything you’ve told me. You won’t need to repeat yourself. They usually reply **within 2 hours**.", tokens: tok(0, 17700) },
  ];

  /* ---------- start ---------- */

  if (MOCK) els.mockFlag.hidden = false;
  reset();
  if (INSTANT || params.get("autoplay") === "1") run();
})();
