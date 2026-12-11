/* Site DOM adapters for YouTube, X (Twitter), Threads, and the local /demo fixture. */
(function (root) {
  "use strict";

  const X_HOSTS = new Set(["x.com", "www.x.com", "twitter.com", "www.twitter.com"]);
  const THREADS_HOSTS = new Set(["threads.com", "www.threads.com", "threads.net", "www.threads.net"]);

  // X rewrites every link in a post to https://t.co/...; the anchor's text (including the
  // visually hidden part) still holds the real destination, e.g. "https://example.com/page…".
  function expandXLink(a) {
    const href = a.href;
    let host = "";
    try { host = new URL(href).hostname.toLowerCase(); } catch { return href; }
    if (host !== "t.co") return href;
    const shown = (a.textContent || "").replace(/\s+/g, "").replace(/…+$/, "");
    if (!shown || shown.startsWith("@") || shown.startsWith("#")) return href;
    const candidate = /^https?:\/\//i.test(shown) ? shown : `https://${shown}`;
    try {
      const real = new URL(candidate);
      return real.hostname.includes(".") && real.hostname !== "t.co" ? real.href : href;
    } catch {
      return href;
    }
  }

  function collectUrls(container, excludeFn, mapFn) {
    if (!container) return [];
    const out = [];
    const seen = new Set();
    for (const a of container.querySelectorAll("a[href]")) {
      if (excludeFn && excludeFn(a)) continue;
      const href = mapFn ? mapFn(a) : a.href;
      if (typeof href === "string" && /^https?:/.test(href) && href.length <= 2048 && !seen.has(href)) {
        seen.add(href);
        out.push(href);
        if (out.length >= 20) break;
      }
    }
    return out;
  }

  function insertBarBeforeText(node, textNode, bar) {
    if (textNode && textNode.parentElement) {
      textNode.parentElement.insertBefore(bar, textNode);
    } else {
      node.prepend(bar);
    }
  }

  function removeBarsFrom(node, textNode) {
    if (textNode && textNode.parentElement) {
      textNode.parentElement.querySelectorAll(":scope > .ycg-bar").forEach((el) => el.remove());
    }
    node.querySelectorAll(":scope > .ycg-bar").forEach((el) => el.remove());
  }

  const youtubeAdapter = {
    queryNodes(doc) {
      return doc.querySelectorAll("#comments ytd-comment-view-model, #comments ytd-comment-renderer");
    },
    extract(node) {
      if (node.matches("ytd-comment-renderer") && node.querySelector("ytd-comment-view-model")) {
        return null;
      }
      const textNode = node.querySelector("#content-text");
      const text = textNode?.textContent?.trim().slice(0, 2000);
      if (!text) return null;
      const urls = collectUrls(textNode);
      const authorNode = node.querySelector("#author-text");
      const author_name = (authorNode?.textContent || "").trim().slice(0, 200);
      const channel = authorNode?.getAttribute("href") || "";
      const permalink = node.querySelector("#published-time-text a[href]")?.href || "";
      let commentId = "";
      if (permalink) {
        try {
          commentId = new URL(permalink, globalThis.location?.href || "https://www.youtube.com").searchParams.get("lc") || "";
        } catch {
          commentId = "";
        }
      }
      return { textNode, text, urls, author_name, channel, commentId };
    },
    mountBar(node, _textNode, bar) {
      node.prepend(bar);
    },
    clearBar(node) {
      node.querySelectorAll(":scope > .ycg-bar").forEach((el) => el.remove());
    },
    isRelevantMutation(mutation) {
      const el = mutation.target.nodeType === 1 ? mutation.target : mutation.target.parentElement;
      if (el?.closest(".ycg-bar")) return false;
      return Boolean(
        el?.closest("#comments") ||
        [...mutation.addedNodes].some((n) => n.nodeType === 1 && (n.matches?.("#comments") || n.querySelector?.("#comments")))
      );
    },
  };

  const xAdapter = {
    queryNodes(doc) {
      return doc.querySelectorAll('article[data-testid="tweet"]');
    },
    extract(node, targetId) {
      const mainStatusId = targetId.startsWith("x:") ? targetId.slice(2) : targetId;
      let statusLink = null;
      for (const link of node.querySelectorAll('a[href*="/status/"]')) {
        if (link.closest('[data-testid="tweetText"]')) continue;
        if (link.querySelector("time")) {
          statusLink = link;
          break;
        }
        if (!statusLink) statusLink = link;
      }
      const href = statusLink?.getAttribute("href") || statusLink?.href || "";
      const statusMatch = href.match(/\/status\/([A-Za-z0-9_-]+)/);
      const statusId = statusMatch ? statusMatch[1] : "";
      if (statusId && statusId === mainStatusId) {
        return null;
      }

      const textNode = node.querySelector('[data-testid="tweetText"]');
      const text = textNode?.textContent?.trim().slice(0, 2000);
      if (!text) return null;

      const urls = collectUrls(textNode, null, expandXLink);
      const authorBlock = node.querySelector('[data-testid="User-Name"]');
      const author_name = (authorBlock?.textContent || "").trim().slice(0, 200);
      const channelLink = authorBlock?.querySelector('a[href^="/"]');
      const channel = channelLink?.getAttribute("href") || "";
      return { textNode, text, urls, author_name, channel, commentId: statusId };
    },
    mountBar: insertBarBeforeText,
    clearBar: removeBarsFrom,
    isRelevantMutation(mutation) {
      const el = mutation.target.nodeType === 1 ? mutation.target : mutation.target.parentElement;
      if (el?.closest(".ycg-bar")) return false;
      return Boolean(
        el?.closest('article[data-testid="tweet"], [data-testid="primaryColumn"], main, #comments') ||
        [...mutation.addedNodes].some(
          (n) => n.nodeType === 1 && (n.matches?.('article[data-testid="tweet"]') || n.querySelector?.('article[data-testid="tweet"]'))
        )
      );
    },
  };

  const threadsAdapter = {
    queryNodes(doc) {
      return doc.querySelectorAll('div[data-pressable-container="true"]');
    },
    extract(node, targetId) {
      const mainPostId = targetId.startsWith("threads:") ? targetId.slice(8) : targetId;
      let postId = "";
      for (const link of node.querySelectorAll('a[href*="/post/"]')) {
        if (link.closest('div[data-pressable-container="true"]') !== node) continue;
        const m = (link.getAttribute("href") || link.href || "").match(/\/post\/([A-Za-z0-9_-]+)/);
        if (m) {
          postId = m[1];
          break;
        }
      }
      if (!postId || postId === mainPostId) {
        return null;
      }

      let authorLink = null;
      for (const link of node.querySelectorAll('a[href^="/@"]')) {
        if (link.closest('div[data-pressable-container="true"]') !== node) continue;
        const h = link.getAttribute("href") || "";
        if (!h.includes("/post/")) {
          authorLink = link;
          break;
        }
      }
      const channel = authorLink?.getAttribute("href") || "";
      const author_name = (authorLink?.textContent || "").trim().slice(0, 200);

      let textNode = null;
      for (const candidate of node.querySelectorAll('span[dir="auto"], div[dir="auto"]')) {
        if (candidate.closest(".ycg-bar")) continue;
        if (candidate.closest('a[href^="/@"]')) continue;
        if (candidate.closest('a[href*="/post/"]')) continue;
        if (candidate.closest("time") || candidate.closest("button")) continue;
        const roleBtn = candidate.closest('[role="button"]');
        if (roleBtn && roleBtn !== node) continue;
        const t = (candidate.textContent || "").trim();
        if (!t || (author_name && t === author_name)) continue;
        textNode = candidate;
        break;
      }
      const text = textNode?.textContent?.trim().slice(0, 2000);
      if (!text) return null;

      let urls = collectUrls(textNode);
      if (!urls.length) {
        urls = collectUrls(node, (a) => {
          const h = a.getAttribute("href") || "";
          return Boolean(h.startsWith("/@") || h.includes("/post/") || a.querySelector("time") || a.closest(".ycg-bar"));
        });
      }
      return { textNode, text, urls, author_name, channel, commentId: postId };
    },
    mountBar: insertBarBeforeText,
    clearBar: removeBarsFrom,
    isRelevantMutation(mutation) {
      const el = mutation.target.nodeType === 1 ? mutation.target : mutation.target.parentElement;
      if (el?.closest(".ycg-bar")) return false;
      return Boolean(
        el?.closest('div[data-pressable-container="true"], main, #comments') ||
        [...mutation.addedNodes].some(
          (n) =>
            n.nodeType === 1 &&
            (n.matches?.('div[data-pressable-container="true"]') || n.querySelector?.('div[data-pressable-container="true"]'))
        )
      );
    },
  };

  const demoAdapter = {
    queryNodes(doc) {
      return doc.querySelectorAll(
        '#comments ytd-comment-view-model, #comments ytd-comment-renderer, #comments article[data-testid="tweet"], #comments div[data-pressable-container="true"]'
      );
    },
    extract(node) {
      if (node.matches('article[data-testid="tweet"]')) {
        return xAdapter.extract(node, "x:demo_main");
      }
      if (node.matches('div[data-pressable-container="true"]')) {
        return threadsAdapter.extract(node, "threads:demo_main");
      }
      return youtubeAdapter.extract(node, "demo");
    },
    mountBar(node, textNode, bar) {
      if (node.matches("ytd-comment-view-model, ytd-comment-renderer")) {
        youtubeAdapter.mountBar(node, textNode, bar);
      } else {
        insertBarBeforeText(node, textNode, bar);
      }
    },
    clearBar(node, textNode) {
      if (node.matches("ytd-comment-view-model, ytd-comment-renderer")) {
        youtubeAdapter.clearBar(node, textNode);
      } else {
        removeBarsFrom(node, textNode);
      }
    },
    isRelevantMutation: youtubeAdapter.isRelevantMutation,
  };

  function resolveTarget(loc = globalThis.location) {
    if (!loc) return null;
    const host = (loc.hostname || "").toLowerCase();
    const path = loc.pathname || "";

    if (host === "127.0.0.1" || host === "localhost") {
      return { platform: "demo", targetId: "demo", label: "로컬 시연", adapter: demoAdapter };
    }
    if (host === "www.youtube.com" && path === "/watch") {
      const v = new URLSearchParams(loc.search || "").get("v") || "";
      return v ? { platform: "youtube", targetId: v, label: "YouTube", adapter: youtubeAdapter } : null;
    }
    if (X_HOSTS.has(host)) {
      const m = path.match(/^\/[^/]+\/status\/(\d+)/);
      return m ? { platform: "x", targetId: `x:${m[1]}`, label: "X (Twitter)", adapter: xAdapter } : null;
    }
    if (THREADS_HOSTS.has(host)) {
      const m = path.match(/^\/@[^/]+\/post\/([A-Za-z0-9_-]+)/);
      return m ? { platform: "threads", targetId: `threads:${m[1]}`, label: "Threads", adapter: threadsAdapter } : null;
    }
    return null;
  }

  function isAllowedReplyUrl(rawUrl) {
    try {
      const url = new URL(rawUrl);
      if (url.protocol !== "https:") return false;
      const host = url.hostname.toLowerCase();
      if (host === "www.youtube.com") return url.pathname === "/watch";
      if (X_HOSTS.has(host)) return /^\/[^/]+\/status\/\d+/.test(url.pathname);
      if (THREADS_HOSTS.has(host)) return /^\/@[^/]+\/post\/[A-Za-z0-9_-]+/.test(url.pathname);
      return false;
    } catch {
      return false;
    }
  }

  const api = { resolveTarget, isAllowedReplyUrl, expandXLink, youtubeAdapter, xAdapter, threadsAdapter, demoAdapter };
  root.CommentGuardAdapters = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(globalThis);
