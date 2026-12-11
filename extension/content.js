(() => {
  "use strict";
  if (globalThis.__commentGuardLoaded) return;
  globalThis.__commentGuardLoaded = true;
  const adapters = globalThis.CommentGuardAdapters;
  const defaults = { enabled: true, autoHide: true, allowOpenCode: false, allowProfileImages: false };
  let config = { ...defaults }, activeTarget = null, video = "", session = "", generation = 0;
  let nodeState = new WeakMap(), results = new Map(), pending = new Map();
  let originals = new Set();
  let scheduled = false, scanning = false, busy = false, retryTimer = null, singleLeft = 0;
  let latencies = [];
  let stats = {}, lastError = "", lastLatency = 0;

  const resolveTarget = () => adapters ? adapters.resolveTarget(location) : null;
  const digest = async value => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",
    new TextEncoder().encode(value)))).map(v => v.toString(16).padStart(2, "0")).join("");
  const send = message => chrome.runtime.sendMessage(message);

  function clearDecorations() {
    document.querySelectorAll(".ycg-bar").forEach(el => el.remove());
    document.querySelectorAll(".ycg-text-hidden").forEach(el => el.classList.remove("ycg-text-hidden"));
  }

  function reset() {
    generation++;
    session = crypto.randomUUID();
    pending.clear(); results.clear(); originals.clear();
    nodeState = new WeakMap(); stats = {}; latencies = []; lastError = "";
    clearTimeout(retryTimer); retryTimer = null; singleLeft = 0;
    clearDecorations();
  }

  function refreshPersonalView() {
    pending.clear();
    results.clear();
    nodeState = new WeakMap();
    clearDecorations();
  }

  function render(node, textNode, id, result, adapter) {
    if (!node.isConnected) return;
    if (adapter?.clearBar) adapter.clearBar(node, textNode);
    else node.querySelectorAll(":scope > .ycg-bar").forEach(el => el.remove());
    textNode.classList.remove("ycg-text-hidden");
    if (!config.enabled) return;
    const bar = document.createElement("div");
    bar.className = "ycg-bar";
    bar.dataset.verdict = result.verdict;
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", "댓글 가드 분석 결과");
    const title = document.createElement("strong");
    title.textContent = result.source === "personal_exact" ? (result.verdict === "spam" ? "내 스팸 라벨" : "내 정상 라벨") :
      result.verdict === "spam" ? "스팸 의심" : result.verdict === "review" ? "검토 필요" : "개인 라벨";
    const reason = document.createElement("span");
    reason.className = "ycg-reason";
    reason.textContent = `${result.language === "en" ? "EN · " : result.language === "mixed" ? "KO+EN · " : ""}${result.reason}`;
    if (result.verdict !== "safe" || result.source === "personal_exact") bar.append(title, reason);
    else bar.classList.add("ycg-personal-controls");
    if (result.verdict === "spam") {
      const toggle = document.createElement("button");
      toggle.type = "button";
      const update = () => {
        const hidden = config.autoHide && !originals.has(id);
        textNode.classList.toggle("ycg-text-hidden", hidden);
        toggle.textContent = hidden ? "원문 보기" : "댓글 접기";
        toggle.setAttribute("aria-expanded", String(!hidden));
      };
      toggle.addEventListener("click", event => {
        event.stopPropagation();
        const hidden = textNode.classList.contains("ycg-text-hidden");
        textNode.classList.toggle("ycg-text-hidden", !hidden);
        if (hidden) originals.add(id); else originals.delete(id);
        toggle.textContent = hidden ? "댓글 접기" : "원문 보기";
        toggle.setAttribute("aria-expanded", String(hidden));
      });
      update(); bar.append(toggle);
    }
    const payload = nodeState.get(node)?.payload || { text: textNode.textContent.trim().slice(0, 2000),
      urls: [...textNode.querySelectorAll("a[href]")].map(a => a.href).filter(url => /^https?:/.test(url) && url.length <= 2048).slice(0, 20) };
    for (const label of ["spam", "normal"]) {
      const feedback = document.createElement("button");
      feedback.type = "button"; feedback.textContent = label === "spam" ? "스팸입니다" : "정상입니다";
      feedback.title = "이 Chrome 프로필의 개인 라벨로 저장합니다. 같은 댓글에 다음부터 적용하며 다른 사용자에게 공유하지 않습니다.";
      feedback.addEventListener("click", async event => {
        if (!event.isTrusted) return;
        event.stopPropagation(); feedback.disabled = true;
        try {
          const response = await send({ type: "SET_PERSONAL_LABEL", text: payload.text, urls: payload.urls || [], label });
          if (!response?.ok) throw new Error(response?.error || "개인 라벨을 저장하지 못했습니다.");
          refreshPersonalView(); schedule();
        } catch (error) { reason.textContent = error.message; if (!reason.parentNode) bar.append(reason); }
        finally { feedback.disabled = false; }
      });
      bar.append(feedback);
    }
    if (result.personal_match?.kind === "exact") {
      const undo = document.createElement("button"); undo.type = "button"; undo.textContent = "등록 취소";
      undo.addEventListener("click", async event => {
        if (!event.isTrusted) return;
        event.stopPropagation(); undo.disabled = true;
        try {
          const response = await send({ type: "DELETE_PERSONAL_LABEL", key: result.personal_match.reference_id });
          if (!response?.ok) throw new Error(response?.error || "취소하지 못했습니다.");
          refreshPersonalView(); schedule();
        } catch (error) { reason.textContent = error.message; undo.disabled = false; }
      });
      bar.append(undo);
    }
    if (adapter?.mountBar) adapter.mountBar(node, textNode, bar);
    else node.prepend(bar);
  }

  function schedule() {
    if (scheduled) return;
    scheduled = true;
    setTimeout(() => { scheduled = false; scan(); }, 300);
  }

  async function scan() {
    if (scanning) return schedule();
    const target = resolveTarget();
    const current = target?.targetId || "";
    if (current !== video || target?.platform !== activeTarget?.platform) {
      activeTarget = target;
      video = current;
      reset();
    } else {
      activeTarget = target;
    }
    if (!config.enabled || !video || !activeTarget?.adapter) return;
    const adapter = activeTarget.adapter;
    scanning = true;
    const epoch = generation;
    try {
      const nodes = adapter.queryNodes(document);
      for (const node of nodes) {
        if (epoch !== generation || !config.enabled) break;
        const extracted = adapter.extract(node, video);
        if (!extracted) continue;
        const { textNode, text, urls, author_name, channel, commentId } = extracted;
        const fingerprint = `${text}\n${channel}\n${urls.join("\n")}\n${author_name}`;
        const previous = nodeState.get(node);
        if (previous?.fingerprint === fingerprint && previous.textNode === textNode) {
          const result = results.get(previous.id);
          if (result && previous.result !== result) {
            render(node, textNode, previous.id, result, adapter); previous.result = result;
          }
          continue;
        }
        const id = await digest(`${video}:${commentId || fingerprint}:${text}:${urls.join("\n")}:${author_name}`);
        const account = channel ? await digest(`${session}:${channel}`) : "";
        if (epoch !== generation || !config.enabled || !node.isConnected) continue;
        // Keep the analysed payload so a personal label is saved with the same text and URLs
        // (e.g. X links already expanded from t.co) that later analyses match against.
        const payload = { id, text, urls, account, video, author_name };
        const item = { node, textNode, id, fingerprint, adapter, payload };
        nodeState.set(node, item);
        if (results.has(id)) {
          render(node, textNode, id, results.get(id), adapter); item.result = results.get(id);
        }
        else if (pending.size < 300) pending.set(id, item);
        else { nodeState.delete(node); continue; }
      }
    } catch { lastError = "댓글을 읽는 중 오류가 발생했습니다. 페이지를 새로고침해 주세요."; }
    finally { scanning = false; drain(); }
  }

  async function drain() {
    if (busy || !pending.size || !config.enabled || retryTimer) return;
    busy = true;
    const epoch = generation;
    const batch = [...pending.values()].filter(item => item.node.isConnected).slice(0, singleLeft > 0 ? 1 : 5);
    // Drop detached nodes so endless navigation cannot grow the queue.
    for (const [id, item] of pending) if (!item.node.isConnected) pending.delete(id);
    if (!batch.length) { busy = false; return; }
    try {
      const started = performance.now();
      const response = await send({ type: "ANALYZE", session, comments: batch.map(item => item.payload) });
      if (epoch !== generation) return;
      if (!response?.ok) {
        const failure = new Error(response?.error || "확장 프로그램을 다시 로드해 주세요.");
        failure.status = response?.status || 0;
        throw failure;
      }
      if (singleLeft > 0) singleLeft--;
      const data = response.data;
      stats = data.stats; lastError = "";
      latencies.push(performance.now() - started);
      if (latencies.length > 200) latencies.shift();
      for (const result of data.results) {
        results.set(result.id, result); pending.delete(result.id);
        lastLatency = result.latency_ms;
      }
      while (results.size > 2000) results.delete(results.keys().next().value);
      for (const item of batch) {
        const current = nodeState.get(item.node);
        if (config.enabled && current?.id === item.id && current.textNode === item.textNode && results.has(item.id)) {
          render(item.node, item.textNode, item.id, results.get(item.id), item.adapter);
          current.result = results.get(item.id);
        }
      }
    } catch (error) {
      if (epoch === generation) {
        lastError = error.message;
        if ([400, 413, 500].includes(error.status)) {
          // The server rejected this content itself; retrying the same batch forever would
          // stall every later comment. Retry one by one, then skip the comment that fails.
          if (batch.length > 1) singleLeft = batch.length;
          else { pending.delete(batch[0].id); if (singleLeft > 0) singleLeft--; }
        } else {
          retryTimer = setTimeout(() => { retryTimer = null; drain(); }, 5000);
        }
      }
    } finally {
      busy = false;
      if (pending.size && !retryTimer && config.enabled) setTimeout(drain, 100);
      schedule();
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, respond) => {
    if (message?.type === "GET_STATUS") {
      const sorted = [...latencies].sort((a, b) => a - b);
      const percentile = p => sorted.length ? sorted[Math.ceil(sorted.length * p) - 1] : null;
      const target = resolveTarget();
      respond({
        latency: { p50: percentile(.5), p95: percentile(.95) },
        video,
        platform: target?.platform || "",
        platformLabel: target?.label || "",
        supported: Boolean(target),
        stats,
        lastError,
        lastLatency,
        queued: pending.size,
        enabled: config.enabled,
      });
    }
    if (message?.type === "RESCAN") {
      reset(); schedule(); respond({ ok: true });
    }
    return false;
  });
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== "local") return;
    let redraw = false;
    for (const key of Object.keys(defaults)) {
      if (changes[key]) { config[key] = changes[key].newValue ?? defaults[key]; redraw = true; }
    }
    const sessionRestart = Boolean(changes.allowOpenCode || changes.allowProfileImages || changes.token || changes.port);
    const personalUpdated = Boolean(changes.personalLabels || changes.personalLabelsRevision);
    if (sessionRestart) reset();
    else if (personalUpdated) refreshPersonalView();
    else if (redraw) {
      clearDecorations(); nodeState = new WeakMap();
    }
    schedule();
  });
  const observer = new MutationObserver(mutations => {
    const adapter = activeTarget?.adapter || resolveTarget()?.adapter;
    if (!adapter) return;
    if (mutations.some(m => adapter.isRelevantMutation(m))) schedule();
  });
  observer.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["src", "srcset", "href"] });
  document.addEventListener("yt-navigate-finish", schedule);
  window.addEventListener("popstate", schedule);
  let lastHref = location.href;
  setInterval(() => {
    if (location.href !== lastHref) {
      lastHref = location.href;
      schedule();
    }
  }, 1000);
  chrome.storage.local.get(Object.keys(defaults)).then(saved => {
    config = { ...defaults, ...saved }; activeTarget = resolveTarget(); video = activeTarget?.targetId || ""; reset(); schedule();
  });
})();
