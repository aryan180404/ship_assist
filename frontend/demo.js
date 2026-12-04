/* Ship-Assist demo conversation: plays one long scripted chat about one order against /api/chat in
   one fresh session, tags each reply with the path it took, then shows ONE summary for the whole
   thread (who answered, how it worked, tokens). */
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
    subject: $("thread-subject"),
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

  /* ---------- path: what each reply took (route tag + "How it worked") ---------- */

  const steps = (d) => new Set((Array.isArray(d.trace) ? d.trace : []).map((s) => s && s.step));
  const usedTokens = (d) => +((d.tokens || {}).used) || 0;
  const ranSummary = (d) => !!((d.memory || {}).new_summary_this_turn) || steps(d).has("memory_llm3");
  const ranRag = (d) => steps(d).has("policy_rag");

  // One key per kind of path, ignoring the Summary LLM (it runs alongside, not instead).
  function pathKey(d) {
    const st = steps(d);
    const model = String(d.model_name || "").toLowerCase();
    if (model === "guardrail" || model === "safety filter") return "guard";
    switch (d.route) {
      case "action": return model === "quick reply" || st.has("quick_reply") ? "quick" : "order";
      case "llm1": return ranRag(d) ? "llm1-rag" : "llm1";
      case "llm2": return st.has("cascade") ? "cascade" : ranRag(d) ? "llm2-rag" : "llm2";
      case "human": return "human";
      case "fallback": return "fallback";
      default: return "other";
    }
  }
  const TAGS = {
    guard: "Safety filter", quick: "Quick reply", order: "Order system",
    "llm1-rag": "Fast LLM · RAG", llm1: "Fast LLM",
    cascade: "Fast LLM → Frontier LLM · RAG", "llm2-rag": "Frontier LLM · RAG", llm2: "Frontier LLM",
    human: "Customer care", fallback: "Verified facts · offered help", other: "Ship-Assist",
  };
  function routeTag(d) {
    const k = pathKey(d);
    let t = TAGS[k];
    if (k === "cascade" && !ranRag(d)) t = "Fast LLM → Frontier LLM";
    if (k === "human" && d.ticket_id) t += " · ticket";
    if (!usedTokens(d) && (k === "quick" || k === "order" || k === "guard" || k === "human")) t += " · 0 tokens";
    if (ranSummary(d)) t += " + Summary LLM";
    return t;
  }
  const dotFor = (d) => (d.route in ROUTES ? d.route : "fallback");

  const SIGNALS = {
    anger: "frustration", repeat_contact: "a repeat problem", multi_intent: "several questions at once",
    high_value: "a high-value order", long_message: "a long message", legal_threat: "a legal threat",
    comp_above_cap: "a large compensation ask", historical_risk: "a risky history",
  };
  const ORDER_ACTS = [
    [/^photo_request/, "asked for a photo"], [/^replacement/, "booked the replacement"],
    [/^exchange/, "booked an exchange"], [/^cancel/, "cancelled the order"],
    [/^reschedule_pickup/, "moved the pickup"], [/^reschedule/, "moved the delivery"],
    [/^address/, "changed the address"], [/^investigation/, "opened a check with the warehouse"],
    [/^(status|track)/, "looked up the pickup and tracking"], [/^refund/, "checked the refund"],
  ];
  function listWords(xs) {
    if (xs.length < 2) return xs.join("");
    return xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1];
  }
  const firstLine = (d) => String(d.path || "").split("\n")[0].trim();
  const range = (a, b) => (a === b ? "Message " + a : "Messages " + a + "–" + b);

  // Builds the plain-words timeline from the real responses.
  function buildStory(rs) {
    const groups = [];
    rs.forEach((d, i) => {
      const k = pathKey(d);
      const last = groups[groups.length - 1];
      if (last && last.key === k) last.items.push({ d, n: i + 1 });
      else groups.push({ key: k, items: [{ d, n: i + 1 }] });
    });
    const seenClauses = new Set();
    let ragNamed = false;
    const summaryAt = rs.map((d, i) => (ranSummary(d) ? i + 1 : 0)).filter(Boolean);
    const out = [];

    groups.forEach((g) => {
      const a = g.items[0].n, b = g.items[g.items.length - 1].n;
      const ds = g.items.map((x) => x.d);
      const zero = ds.every((d) => !usedTokens(d));
      let lead = "", text = "";
      const rag = () => {
        const titles = [];
        ds.forEach((d) => {
          if (!ranRag(d)) return;
          (Array.isArray(d.citations) ? d.citations : []).forEach((c) => {
            if (!c || !c.title) return;
            const id = c.id || c.title;
            if (!seenClauses.has(id)) { seenClauses.add(id); titles.push(c.title); }
          });
        });
        const again = ragNamed;
        const name = ragNamed ? "RAG" : "RAG (company policy search)";
        ragNamed = true;
        return titles.length
          ? name + " pulled the right policy clauses (" + titles.join(", ") + ")"
          : name + " pulled the relevant policy clauses" + (again ? " again" : "");
      };
      const reasons = () => {
        const r = [];
        ds.forEach((d) => ((d.intent || {}).signals || []).forEach((s) => {
          if (SIGNALS[s] && !r.includes(SIGNALS[s])) r.push(SIGNALS[s]);
        }));
        return r;
      };
      switch (g.key) {
        case "llm1-rag":
          lead = ds.length > 1 ? "Policy questions" : "A policy question";
          text = rag() + " and the Fast LLM answered in plain words.";
          break;
        case "llm1":
          lead = ds.length > 1 ? "Simple questions" : "A simple question";
          text = "The Fast LLM answered in plain words.";
          break;
        case "llm2-rag": case "llm2": case "cascade": {
          const r = reasons();
          lead = "Escalated";
          text = g.key === "cascade"
            ? "The Fast LLM’s draft wasn’t good enough, so the Frontier LLM rewrote it."
            : (r.length ? cap(listWords(r)) + (r.length > 1 ? " were" : " was") + " detected"
                        : "It was flagged as tricky") + ", so it went to the Frontier LLM.";
          if (ds.some(ranRag)) text += " " + rag() + " for it to work from.";
          break;
        }
        case "order": {
          const acts = [];
          ds.forEach((d) => (Array.isArray(d.trace) ? d.trace : []).forEach((s) => {
            if (!s || s.step !== "order_system") return;
            const det = String(s.detail || "").trim();
            const hit = ORDER_ACTS.find(([re]) => re.test(det));
            const v = hit ? hit[1] : null;
            if (v && !acts.includes(v)) acts.push(v);
          }));
          lead = "Order actions";
          text = "The order system " + (acts.length ? acts.join(", then ") : "handled it from the order’s own data") + ". " +
            (zero ? "No AI model, 0 tokens." : "A small model only helped read the message.");
          break;
        }
        case "quick":
          lead = "Small talk";
          text = "A quick reply written by code" + (zero ? ". No AI model, 0 tokens." : ".");
          break;
        case "human": {
          const comp = ds.some((d) => /compens/i.test(((d.intent || {}).label || "") + " " + ((d.intent || {}).category || "")) || d.compensation);
          lead = "Handed over";
          text = (comp ? "Compensation needs a person" : "This needs a person") +
            ", so customer care took over" + (ds.some((d) => d.ticket_id) ? " with a ticket." : ".");
          break;
        }
        case "fallback":
          lead = "No sure answer";
          text = "It shared only verified facts and offered customer care, instead of guessing.";
          break;
        case "guard":
          lead = "Blocked";
          text = "The safety filter stopped an attempt to change the assistant’s rules. No AI model used.";
          break;
        default:
          lead = "Answered";
          text = firstLine(ds[0]) || "Ship-Assist answered.";
      }
      out.push({ when: range(a, b), lead, text, route: dotFor(ds[0]) });
      if (summaryAt.length && summaryAt[0] >= a && summaryAt[0] <= b) {
        const later = summaryAt.slice(1);
        out.push({
          when: "From message " + summaryAt[0], lead: "", route: "summary",
          text: "The chat got long, so the Summary LLM folded earlier messages into a short summary and kept the last two word for word" +
            (later.length ? ". It refreshed the summary at message" + (later.length > 1 ? "s " : " ") + listWords(later.map(String)) + "." : "."),
        });
      }
    });
    return out;
  }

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
    const tag = el("p", "route-tag", '<span class="rdot rdot-' + dotFor(data) + '" aria-hidden="true"></span><span></span>');
    tag.lastChild.textContent = routeTag(data);
    tag.setAttribute("aria-label", "Path: " + routeTag(data));
    if (data.path) tag.title = String(data.path);
    li.append(head, card, tag);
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

  function renderSubject(o) {
    if (!o || !(o.order_id || o.item)) { els.subject.hidden = true; return; }
    const parts = [o.order_id ? "Order " + o.order_id : "", o.item || "", o.title || ""].filter(Boolean);
    els.subject.innerHTML = icon("i-box") + "<span></span>";
    els.subject.lastChild.textContent = parts.join(" · ");
    els.subject.hidden = false;
  }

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

    // How it worked: the path in plain words, from the real responses
    const howBox = el("div", "summary-block how-block");
    howBox.appendChild(el("h3", "", "How it worked"));
    const how = el("ol", "how-list");
    buildStory(rs).forEach((st) => {
      const li = el("li", "how-item how-" + st.route);
      li.innerHTML = '<span class="how-num" aria-hidden="true"></span><p><b></b> <span></span></p>';
      li.querySelector("b").textContent = st.when + " ·" + (st.lead ? " " + st.lead + "." : "");
      li.querySelector("p span").textContent = st.text;
      how.appendChild(li);
    });
    howBox.appendChild(how);
    s.appendChild(howBox);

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
      b.setAttribute("aria-label", "Message " + (i + 1) + ": " + routeTag(r) + ". " + text);
      b.title = (i + 1) + " · " + routeTag(r) + (text ? " · " + text : "");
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
        state.script = { title: sc.title || "", messages: msgs, order: sc.order || null };
        renderSubject(state.script.order);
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
  // One contract-shaped reply. `steps` are trace step names; `mem` = [summarised, new_summary_this_turn].
  function mk(route, model, reply, used, baseline, steps, o) {
    o = o || {};
    const mem = o.mem || [false, false];
    const t = tok(used, baseline);
    const first = {
      action: model === "quick reply" ? "A quick reply written by code: no AI model needed."
        : "Handled by the order system from the order's own data and tracking: no AI model needed.",
      llm1: "Policy search found the relevant clauses and the fast LLM answered, passing the 0.8 confidence check.",
      llm2: steps.includes("cascade") ? "The fast LLM's draft wasn't good enough, so the frontier LLM rewrote it from the policy."
        : "Flagged as tricky, so it went straight to the frontier LLM, with only the relevant policy clauses.",
      human: "This needs a person, so customer care got the chat with a ticket: no AI model used.",
    }[route] + (mem[1] ? " The summary LLM also shortened the earlier chat." : "");
    return {
      reply, route, model_name: model, tokens: t,
      intent: { label: o.label || "", category: o.category || "", confidence: 0.9, complexity: "simple", signals: o.signals || [] },
      citations: o.cites || [], ticket_id: o.ticket || null, awaiting: o.awaiting || null, escalated: route === "human",
      memory: { summarised: mem[0], new_summary_this_turn: mem[1], summary: mem[0] ? "Phone (order 2) arrived cracked; replacement booked." : "", turns: 0 },
      trace: steps.map((step) => ({ step, detail: (o.detail && o.detail[step]) || "", ms: 4 })),
      path: first + "\n" + (used ? "Used " + used.toLocaleString("en-IN") : "Used 0") + " tokens instead of ~" +
        baseline.toLocaleString("en-IN") + " for a naive design (" + Math.round(t.saved_pct) + "% saved).",
    };
  }
  const BASE = ["pii_redaction", "injection_filter", "order_lookup", "intent_classifier", "guardrail_engine"];
  const RAG = [...BASE, "policy_rag"];
  var MOCK_SCRIPT = {
    title: "One order, one long chat",
    order: { order_id: "2", item: "Phone (128 GB)", title: "Arrived damaged" },
    messages: [
      { text: "Hi, my order 2 arrived with a cracked screen. Can I still return it?", attachment: null },
      { text: "Would I get a new phone or my money back?", attachment: null },
      { text: "A new phone, please.", attachment: null },
      { text: "Here is the photo.", attachment: { kind: "photo", name: "cracked-screen.jpg" } },
      { text: "When will the courier pick up the broken one?", attachment: null },
      { text: "Will the replacement reach me before Monday? I need it for work.", attachment: null },
      { text: "This is the second time a phone from you has come broken. I’m honestly fed up.", attachment: null },
      { text: "Will the new one be checked before it ships?", attachment: null },
      { text: "Can I get something for all this trouble?", attachment: null },
      { text: "Thank you, that’s all!", attachment: null },
    ],
  };
  var MOCK_REPLIES = [
    mk("llm1", "fast-model", "I’m sorry your phone arrived damaged. Yes, you can: mobiles can be returned or replaced within **7 days** of delivery, and a phone that arrives damaged is always covered. Yours was delivered on **26 Nov**, so you’re well within the window.",
      642, 15620, [...RAG, "router", "llm1_answer", "confidence_gate"],
      { label: "Return policy", category: "Returns", cites: [{ id: "4.1", title: "Return windows by product category" }, { id: "3.7", title: "Damaged or defective product on delivery" }] }),
    mk("llm1", "fast-model", "Your choice. For a phone that arrived damaged we can send a **free replacement** of the same model, or give you a **full refund of ₹18,999** to your card once the old one is collected.",
      598, 15910, [...RAG, "router", "llm1_answer", "confidence_gate"],
      { label: "Replacement or refund", category: "Returns", cites: [{ id: "4.4", title: "Exchange and replacement" }] }),
    mk("action", "order system", "Of course. Could you send a **photo of the cracked screen**? Once I have it, I’ll book the replacement straight away.",
      0, 16140, [...BASE, "order_system"], { awaiting: "photo", detail: { order_system: "photo_request" } }),
    mk("action", "order system", "Thank you for the photo, and I’m really sorry about this. I’ve booked a **free replacement**: the new phone ships as soon as the courier collects the damaged one. Your replacement ID is **RPL-48213**.",
      0, 16390, ["pii_redaction", "injection_filter", "photo", "order_system"], { detail: { order_system: "replacement → RPL-48213" } }),
    mk("action", "order system", "Ekart will collect the damaged phone from your Koramangala address on **30 Nov**, between **10 am and 6 pm**. Please keep it in its box if you still have it.",
      0, 16610, [...BASE, "order_system"], { detail: { order_system: "status" } }),
    mk("llm1", "fast-model", "The replacement ships from our Bengaluru warehouse the day the old phone is collected, and delivery inside the city usually takes **1 to 2 days**, so it should reach you by **2 Dec**. I can’t promise Monday, but you’ll get a tracking link the moment it ships.",
      911, 16880, [...RAG, "memory_llm3", "router", "llm1_answer", "confidence_gate"],
      { label: "Delivery time", category: "Delivery", mem: [true, true], cites: [{ id: "4.3", title: "Reverse pickup enquiry" }] }),
    mk("llm2", "frontier-model", "I completely understand, and I’m sorry. Getting a broken phone twice is not okay. I’ve noted on your replacement that this is a **repeat problem**, so it gets an extra check before it leaves the warehouse, and I’ve flagged your account so this is treated as a priority.",
      1486, 17130, [...RAG, "router", "llm2_answer", "confidence_gate"],
      { label: "Complaint", category: "Delivery", mem: [true, false], signals: ["anger", "repeat_contact"], cites: [{ id: "2.4", title: "Handling angry or upset customers" }] }),
    mk("llm2", "frontier-model", "Yes. Every replacement phone is powered on and checked for screen and body damage at the warehouse before it’s packed, and the courier checks the box on delivery. If anything looks wrong, you can refuse it at the door.",
      2104, 17380, [...RAG, "router", "llm1_answer", "cascade", "llm2_answer", "confidence_gate"],
      { label: "Quality check", category: "Returns", mem: [true, false], cites: [{ id: "4.7", title: "Pickup quality check and rejected returns" }] }),
    mk("human", "support agent", "I understand, this has been a lot of trouble. Compensation is decided by our customer care team, so I’ve passed this chat to them with everything you’ve told me. Your ticket is **TKT-20931** and they usually reply **within 2 hours**.",
      0, 17620, [...BASE, "router"], { label: "Compensation request", category: "Compensation", ticket: "TKT-20931", mem: [true, false] }),
    mk("action", "quick reply", "You’re welcome! I hope the new phone reaches you soon. Take care.",
      0, 17840, ["pii_redaction", "injection_filter", "quick_reply"], { mem: [true, false] }),
  ];

  /* ---------- start ---------- */

  if (MOCK) els.mockFlag.hidden = false;
  reset();
  if (INSTANT || params.get("autoplay") === "1") run();
})();
