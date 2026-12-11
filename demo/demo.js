/* Local fixture adapter. The production extension never loads or uses this shim. */
(() => {
  const $ = id => document.getElementById(id);
  const listeners = [], storageListeners = [];
  const config = { enabled: true, autoHide: true, allowOpenCode: false, token: "" };
  let personalLabels = [];
  try { personalLabels = JSON.parse(localStorage.getItem("demoPersonalLabels") || "[]").filter(PersonalLabels.validRecord); } catch { /* Start an empty demonstration profile. */ }
  const personalChanged = () => {
    localStorage.setItem("demoPersonalLabels", JSON.stringify(personalLabels));
    storageListeners.forEach(callback => callback({ personalLabels: { newValue: personalLabels } }, "local"));
  };
  globalThis.chrome = {
    runtime: {
      onMessage: { addListener: callback => listeners.push(callback) },
      async sendMessage(message) {
        if (message.type === "SET_PERSONAL_LABEL") {
          try {
            const item = await PersonalLabels.record(message.text, message.urls || [], message.label);
            if (personalLabels.length >= PersonalLabels.MAX_LABELS && !personalLabels.some(row => row.key === item.key)) throw new Error("시연 라벨 한도입니다.");
            personalLabels = [...personalLabels.filter(row => row.key !== item.key), item]; personalChanged();
            return { ok: true };
          } catch (error) { return { ok: false, error: error.message }; }
        }
        if (message.type === "DELETE_PERSONAL_LABEL") {
          personalLabels = personalLabels.filter(row => row.key !== message.key); personalChanged(); return { ok: true };
        }
        if (message.type !== "ANALYZE") return;
        if (!config.token) return { ok: false, error: "연결 토큰을 입력해 주세요." };
        try {
          const index = await PersonalLabels.buildIndex(personalLabels);
          const comments = await Promise.all(message.comments.map(async row => {
            const match = PersonalLabels.match(await PersonalLabels.prepare(row.text, row.urls || []), index);
            return { ...row, ...(match ? { personal_match: match } : {}) };
          }));
          const response = await fetch("/api/analyze", { method: "POST",
            headers: { "Content-Type": "application/json", "X-YCSF-Token": config.token },
            body: JSON.stringify({ session: message.session, comments, allow_profile_images: false, allow_opencode: config.allowOpenCode }) });
          const data = await response.json();
          return response.ok ? { ok: true, data } : { ok: false, error: data.error, status: response.status };
        } catch { return { ok: false, error: "로컬 서버 연결이 끊겼습니다." }; }
      }
    },
    storage: { local: { get: async () => ({ ...config }) },
      onChanged: { addListener: callback => storageListeners.push(callback) } }
  };
  const notify = (name, value) => {
    const oldValue = config[name]; config[name] = value;
    storageListeners.forEach(callback => callback({ [name]: { oldValue, newValue: value } }, "local"));
  };

  let sequence = 0;
  let activePlatform = "youtube";

  function addYouTubeComment(text, author = "시청자") {
    const comment = document.createElement("ytd-comment-view-model");
    const account = document.createElement("a"); account.id = "author-text";
    account.href = `/channel/demo-${sequence++}`; account.textContent = author;
    const content = document.createElement("div"); content.id = "content-text"; content.textContent = text;
    comment.append(account, content); $("comments").append(comment);
  }

  function addXReply(text, author = "@demo_user", statusId = null, isParent = false) {
    const article = document.createElement("article");
    article.setAttribute("data-testid", "tweet");
    if (isParent) article.className = "demo-parent-post";
    const user = document.createElement("div"); user.setAttribute("data-testid", "User-Name");
    const link = document.createElement("a"); link.href = `/${author.replace(/^@/, "")}`; link.textContent = author;
    const timeLink = document.createElement("a");
    timeLink.href = `/${author.replace(/^@/, "")}/status/${statusId || `demo_r${sequence++}`}`;
    const t = document.createElement("time"); t.textContent = isParent ? "원본 게시글 (필터 제외)" : "방금 전";
    timeLink.append(t);
    user.append(link, " · ", timeLink);
    const body = document.createElement("div"); body.setAttribute("data-testid", "tweetText"); body.textContent = text;
    article.append(user, body);
    $("comments").append(article);
  }

  function addThreadsReply(text, author = "@demo_threads", postId = null, isParent = false) {
    const box = document.createElement("div");
    box.setAttribute("data-pressable-container", "true");
    if (isParent) box.className = "demo-parent-post";
    const header = document.createElement("div"); header.className = "demo-threads-head";
    const authorLink = document.createElement("a");
    authorLink.href = `/@${author.replace(/^@/, "")}`;
    authorLink.textContent = author;
    const postLink = document.createElement("a");
    postLink.href = `/@${author.replace(/^@/, "")}/post/${postId || `demo_r${sequence++}`}`;
    const t = document.createElement("time"); t.textContent = isParent ? "원본 스레드 (필터 제외)" : "방금 전";
    postLink.append(t);
    header.append(authorLink, " · ", postLink);
    const body = document.createElement("span"); body.setAttribute("dir", "auto"); body.textContent = text;
    box.append(header, body);
    $("comments").append(box);
  }

  function addComment(text, author = "시청자") {
    if (activePlatform === "x") return addXReply(text, author);
    if (activePlatform === "threads") return addThreadsReply(text, author);
    return addYouTubeComment(text, author);
  }

  const SAMPLES = {
    youtube: [
      ["강의 예시가 이해하기 쉬웠습니다. 다음 영상도 기대됩니다.", "알고리즘 공부중"],
      ["계정 인증이 필요합니다. 아래 링크를 클릭하세요 https://phishing.test/login", "샘플 계정 A"],
      ["투자 수익 인증! 프로필 링크 확인 후 텔레그램으로 문의하세요.", "샘플 계정 B"],
      ["관련 자료는 프로필 링크에서 확인할 수 있어요.", "샘플 계정 C"],
      ["노래 너무 좋아요. 매일 듣고 있습니다.", "음악을 좋아하는 사람"],
      ["Guaranteed profit! Join our Telegram and make money today.", "English spam sample"],
      ["Thanks for explaining this. I joined the class yesterday.", "English viewer"],
      ["The related resources are in the link in my profile.", "English review sample"],
    ],
    x: [
      ["오늘 빅데이터 수업 발표 정리본 공유합니다!", "@course_main", "demo_main", true],
      ["발표 자료 정리 너무 깔끔하네요 잘 보고 갑니다.", "@student_a"],
      ["고💰수💰익 원금보장! 텔레그램 문의주세요 https://phishing.test/login", "@bot_x1"],
      ["Guaranteed profit! Claim free USDT airdrop via link in bio 👉 t.me/vip_pump", "@crypto_bot"],
      ["관련 자료는 바이오 링크 확인해 주세요!", "@promo_x2"],
      ["Beware of crypto airdrop scams on Telegram!", "@security_watch"],
    ],
    threads: [
      ["이번 학기 스팸 필터 프로젝트 중간 점검 공유해요.", "@team_threads", "demo_main", true],
      ["UI 깔끔하고 실사용 아이디어가 좋네요!", "@reader_1"],
      ["원금 보장 재택 부업! 카톡 오픈채팅 문의주세요 https://malware.test/download", "@spam_t1"],
      ["무료 로벅스 즉시 지급 생성기 프로필 링크 확인!", "@spam_t2"],
      ["저희 채널도 한번 구경 오세요 맞구독 환영", "@promo_t3"],
      ["성인사이트 홍보 댓글 때문에 열받았는데 필터 잘 잡네요", "@reader_2"],
    ],
  };

  function loadPlatform(platform) {
    activePlatform = platform;
    $("comments").replaceChildren();
    const titles = { youtube: "샘플 동영상의 댓글 (YouTube)", x: "샘플 X 게시글의 답글", threads: "샘플 Threads 글의 답글" };
    if ($("demoPlatformTitle")) $("demoPlatformTitle").textContent = titles[platform] || titles.youtube;
    document.querySelectorAll(".tab-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.platform === platform));
    for (const args of SAMPLES[platform] || SAMPLES.youtube) {
      if (platform === "x") addXReply(...args);
      else if (platform === "threads") addThreadsReply(...args);
      else addYouTubeComment(...args);
    }
    listeners.forEach(callback => callback({ type: "RESCAN" }, {}, () => {}));
  }

  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => loadPlatform(btn.dataset.platform));
  });
  loadPlatform("youtube");

  $("connect").addEventListener("click", () => {
    const token = $("demoToken").value.trim();
    if (token.length < 24) { $("connectionMessage").textContent = "서버 터미널의 토큰을 그대로 붙여 넣어 주세요."; return; }
    notify("token", token); $("connectionMessage").textContent = "연결을 요청했습니다. 아래 분석 결과를 확인해 주세요.";
  });
  $("autoHide").addEventListener("change", () => notify("autoHide", $("autoHide").checked));
  $("allowOpenCode").addEventListener("change", () => notify("allowOpenCode", $("allowOpenCode").checked));
  $("reset").addEventListener("click", () => listeners.forEach(callback => callback({ type: "RESCAN" }, {}, () => {})));
  $("add").addEventListener("click", () => {
    addComment("투자 수익 인증! 프로필 링크 확인 후 텔레그램으로 문의하세요!!", "샘플 계정 D");
    addComment("저도 이 부분이 궁금했는데 설명 감사합니다.", "새 시청자");
  });
  $("custom").addEventListener("submit", event => {
    event.preventDefault(); const text = $("customText").value.trim();
    if (text) { addComment(text, "직접 입력"); $("customText").value = ""; }
  });
  fetch("/api/health").then(r => r.json()).then(data => {
    $("serverStatus").textContent = (data.demo_data ? "시연 목록 사용 중" : `목록 ${data.blocklist_count}건`) +
      (data.opencode_available ? " · OpenCode 사용 가능" : " · OpenCode 미설정");
  }).catch(() => { $("serverStatus").textContent = "서버 연결 필요"; });
  setInterval(() => {
    listeners.forEach(callback => callback({ type: "GET_STATUS" }, {}, info => {
      const stats = info.stats || {};
      for (const key of ["total", "spam", "review", "safe"]) $(key).textContent = stats[key] || 0;
      if (info.lastError) $("connectionMessage").textContent = info.lastError;
      else if (stats.total) $("connectionMessage").textContent = config.allowOpenCode ?
        "연결되었습니다. 서버에서 OpenCode가 활성화된 경우 검토 후보를 OpenCode 및 선택한 모델 제공자로 전송합니다." :
        "연결되었습니다. 댓글은 로컬에서 분석하며 OpenCode 전송은 꺼져 있습니다.";
      $("streamStats").textContent = `DGIM 최근 ${stats.window || 0}개 중 의심 ${stats.recent_spam_estimate || 0}개 추정 · FM 고유 스팸 URL ${stats.unique_spam_urls_estimate || 0}개 추정 · OpenCode 호출 ${stats.agent_calls || 0}회`;
    }));
  }, 600);
})();
