"""Korean/English signals adapted from Chang's standalone core; scores are not probabilities."""
import re
import unicodedata
from urllib.parse import urlsplit, parse_qs


def normalize_text(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    return re.sub(r'\s+', ' ', re.sub(r'[\u200b-\u200f\u202a-\u202e\u2060\ufeff]', '', text)).strip()


# ---------------------------------------------------------------------------
# Obfuscation-resistant views. normalize_text() stays unchanged because it is
# also used for hashing, deduplication and LSH. The views below are used only
# for rule matching, and every rule is still checked on the plain text first.
# ---------------------------------------------------------------------------
_INVISIBLE = re.compile(r'[­͏ᅟᅠ᠎​-‏‪-‮⁠-⁤ㅤ︀-️﻿ﾠ]')
_URL = re.compile(r'(?:https?://|www\.)\S+')
# Cyrillic/Greek letters that look like Latin ones (after casefold).
_HOMOGLYPHS = {
    'а': 'a', 'в': 'b', 'е': 'e', 'ё': 'e', 'з': '3', 'к': 'k', 'м': 'm', 'н': 'h', 'о': 'o',
    'р': 'p', 'с': 'c', 'т': 't', 'у': 'y', 'х': 'x', 'ѕ': 's', 'і': 'i', 'ї': 'i', 'ј': 'j',
    'ԁ': 'd', 'ԛ': 'q', 'ԝ': 'w', 'ӏ': 'l', 'һ': 'h', 'ɡ': 'g', 'ь': 'b', 'г': 'r', 'п': 'n',
    'α': 'a', 'β': 'b', 'ε': 'e', 'η': 'n', 'ι': 'i', 'κ': 'k', 'ν': 'v', 'ο': 'o', 'ρ': 'p',
    'τ': 't', 'υ': 'u', 'χ': 'x', 'ω': 'w', 'γ': 'y', 'μ': 'u', 'ϲ': 'c', 'ɑ': 'a', 'ı': 'i',
}
_LATIN = re.compile(r'[a-z]')
# Leet substitutions are applied only inside a token that also has Latin letters,
# so plain numbers ("15", "$500", "2026") are never rewritten.
_LEET = {'0': 'o', '3': 'e', '4': 'a', '5': 's', '7': 't', '$': 's', '@': 'a', '|': 'l', '!': 'i', '€': 'e'}
_LEET_TOKEN = re.compile(r'[a-z0-9$@|!€]+')
# Three or more single letters/leet characters separated by one space or one
# separator ("g u a r a n t e e d", "c.a.s.i.n.o"); two or more spaces end a word.
_SPACED = re.compile(r'(?<![a-z0-9$@])[a-z0-9$@](?:(?: |[._\-*·~+/])[a-z0-9$@](?![a-z0-9])){2,}')


def _is_symbol(ch):
    return unicodedata.category(ch) in ('So', 'Sk', 'Cs', 'Co', 'Cn', 'Mn', 'Me')


def _map_homoglyphs(token):
    # Only mixed-script tokens: whole Russian/Greek words are real words, not disguises.
    if _LATIN.search(token):
        return ''.join(_HOMOGLYPHS.get(ch, ch) for ch in token)
    return token


def _deleet(token, one):
    core = token.strip('!').lstrip('@')
    if not core or not _LATIN.search(core) or core.isalpha():
        return token
    start = token.index(core)
    table = dict(_LEET, **{'1': one})
    return token[:start] + ''.join(table.get(ch, ch) for ch in core) + token[start + len(core):]


def deobfuscate(text):
    """Return extra lower-case views of text with common evasion undone.

    Handles emoji/symbol insertion, Cyrillic/Greek look-alikes, accents and
    combining marks, letter-by-letter spacing, and leet digits/symbols. '1' is
    ambiguous (te1egram vs pr0f1t), so two views are returned (1→l and 1→i).
    """
    s = unicodedata.normalize('NFKC', text).casefold()
    s = _URL.sub(' ', _INVISIBLE.sub('', s))
    s = unicodedata.normalize('NFC', ''.join(ch for ch in unicodedata.normalize('NFD', s) if not _is_symbol(ch)))
    s = re.sub(r'\S+', lambda m: _map_homoglyphs(m.group()), s)
    s = _SPACED.sub(lambda m: re.sub(r'[ ._\-*·~+/]', '', m.group()), s)
    views = []
    for one in ('l', 'i'):
        view = _LEET_TOKEN.sub(lambda m: _deleet(m.group(), one), s)
        view = re.sub(r'\s+', ' ', view).strip()
        if view not in views:
            views.append(view)
    return views


def _compact(text):
    return re.sub(r'[\s.\-_*·~,|/\\()\[\]]+', '', text)


# Long, unambiguous English keywords checked with all non-letters removed, so a
# word split by emoji or spacing ("tele💰gram", "g u a r a n t e e d p r o f i t")
# is still found. Only used on de-obfuscated views.
_GLUED_EN = {
    'contact': r'telegram|whatsapp',
    'money': r'guaranteedprofit|guaranteedreturn|passiveincome|bitcoin',
    'self_promo': r'freerobux|freegiftcards?|freefollowers',
    'gambling': r'casino|sportsbook|onlyfans',
    'phishing': r'seedphrase|verifyyouraccount',
}


def language_of(text):
    ko = bool(re.search(r'[가-힣ㄱ-ㅎㅏ-ㅣ]', text))
    en = bool(re.search(r'[a-zA-Z]', re.sub(r'https?://\S+', '', text)))
    return 'mixed' if ko and en else 'ko' if ko else 'en' if en else 'other'


# English phrases use word boundaries; Korean also checks compact forms for spacing evasion.
SIGNALS = {
    'contact': (1.5, r'텔레그램|텔그|카카오톡|카톡|오픈채팅|위챗|디엠',
                r'\b(?:telegram|whatsapp|wechat|discord|dm me|message me|contact me|text me)\b', '외부 연락처 유도'),
    'money': (1.0, r'고수익|수익보장|원금보장|부업|수익인증|수익공개|리딩방|코인|투자|돈벌|수익률|에어드랍|무료코인|급등주',
              r'\b(?:make money|earn \$?\d+|passive income|crypto|bitcoin|forex|investment|guaranteed (?:profit|returns?)|get rich|work from home|airdrop|free usdt|crypto giveaway)\b', '수익·투자 홍보'),
    'cta': (.75, r'클릭|문의|입장|참여|연락|신청|가입|방문|프로필링크',
            r'\b(?:click|join|contact|visit|sign ?up|register|apply now|check (?:it )?out|link in (?:bio|profile))\b', '행동 유도'),
    'profile': (1.5, r'프로필.{0,6}(?:링크|확인|클릭)|바이오\s*(?:에\s*(?:있는\s*)?|의\s*)?(?:링크|url)|소개란.{0,6}링크',
                r'\b(?:link (?:in|on) (?:my )?(?:bio|profile)|(?:my|the) profile link|check my (?:bio|profile))\b', '프로필 링크 유도'),
    'self_promo': (3.0, r'맞구독|선구독|맞팔|내채널|제채널|구독.{0,4}(?:부탁|해주)|'
                   r'(?:무료|공짜|무상)(?:로)?.{0,6}(?:로벅스|기프트카드|상품권|문상|구글카드|팔로워|구독자|다이아|캐시)|'
                   r'(?:로벅스|기프트카드|상품권|문상|구글카드|팔로워|구독자|다이아)(?:를|을)?.{0,8}(?:무료|공짜|생성기|무한|지급|뿌림|뿌립니다|나눔|드립니다)',
                   r'\b(?:check out (?:my|our)|subscribe (?:to )?(?:my|me|our)|sub ?4 ?sub|(?:plz|please|pls) (?:sub|subscribe|follow)|my (?:new )?(?:channel|video|mixtape)|free (?:followers|robux|gift ?cards?))\b', '채널·상품 홍보'),
    'phishing': (2.0, r'비밀번호|계정인증|계정확인|계정정지|지갑연결|개인정보입력|당첨|경품',
                 r"\b(?:password|verify your (?:account|identity)|account (?:suspended|locked|verification)|seed phrase|claim your (?:prize|reward)|you(?:'ve| have)? won)\b", '계정·인증정보·경품 사칭'),
    'gambling': (3.0, r'토토|카지노|바카라|꽁머니|성인사이트|야동',
                 r'\b(?:casino|betting|sportsbook|jackpot|porn|xxx|onlyfans|escort|nsfw)\b', '도박·성인 광고'),
}


PLATFORM_HOSTS = {
    'youtube': frozenset({'youtube.com', 'youtu.be', 'm.youtube.com'}),
    'x': frozenset({'x.com', 'twitter.com', 'mobile.x.com', 'mobile.twitter.com'}),
    'threads': frozenset({'threads.com', 'threads.net'}),
}
INTERNAL_HOSTS = frozenset().union(*PLATFORM_HOSTS.values())


def platform_of(video=''):
    """'x:<id>' / 'threads:<id>' / a YouTube video id; '' or the local demo means any platform."""
    if video.startswith('x:'):
        return 'x'
    if video.startswith('threads:'):
        return 'threads'
    return None if video in ('', 'demo') else 'youtube'


def internal_hosts(video=''):
    # Only the current platform's own links are navigation. A YouTube comment that points to
    # an X or Threads account (or the reverse) is promotion and stays external.
    platform = platform_of(video)
    return PLATFORM_HOSTS[platform] if platform else INTERNAL_HOSTS


def relevant_urls(urls, video=''):
    """Internal timestamp/mention/hashtag/self-post links are navigation, not promotional evidence."""
    out = []
    own = internal_hosts(video)
    for url in urls:
        parsed = urlsplit(url)
        host = parsed.hostname.removeprefix('www.') if parsed.hostname else ''
        path = parsed.path or '/'
        if host not in own:
            pass
        elif host in ('youtube.com', 'm.youtube.com', 'youtu.be'):
            target = path[1:] if host == 'youtu.be' else parse_qs(parsed.query).get('v', [''])[0]
            if (path.startswith(('/hashtag/', '/@', '/channel/'))
                    or (video and target == video) or (path == '/' and not target)):
                continue
        elif host in ('x.com', 'twitter.com', 'mobile.x.com', 'mobile.twitter.com'):
            x_target = video[2:] if video.startswith('x:') else ''
            if (path in ('/', '/home') or path.startswith(('/hashtag/', '/search', '/i/'))
                    or re.fullmatch(r'/[A-Za-z0-9_]{1,30}/?', path)
                    or (x_target and re.search(rf'/status/{re.escape(x_target)}(?:/|$)', path))):
                continue
        elif host in ('threads.com', 'threads.net'):
            th_target = video[8:] if video.startswith('threads:') else ''
            if (path == '/' or path.startswith(('/search', '/tag/'))
                    or re.fullmatch(r'/@[A-Za-z0-9_.]{1,40}/?', path)
                    or (th_target and re.search(rf'/post/{re.escape(th_target)}(?:/|$)', path))):
                continue
        out.append(url)
    return out


def score_rules(text, urls=(), video=''):
    norm = normalize_text(text)
    compact = _compact(norm)
    extra = [v for v in deobfuscate(text) if v != norm]
    views, compacts = [norm, *extra], [compact, *(_compact(v) for v in extra)]
    glued = [re.sub(r'[^a-z]', '', v) for v in extra]

    def found(pattern, korean=False):
        return any(re.search(pattern, v) for v in (compacts if korean else views))

    hits, revealed = {}, []
    for name, (weight, ko, en, label) in SIGNALS.items():
        if re.search(ko, compact) or re.search(en, norm):
            hits[name] = (weight, label)
        elif (found(ko, True) or found(en)
              or (name in _GLUED_EN and any(re.search(_GLUED_EN[name], g) for g in glued))):
            hits[name] = (weight, label)
            revealed.append(name)
    if revealed:
        # Hiding a keyword is itself evidence; the reason tells the reviewer why.
        hits['obfuscated'] = (.5, '난독화(이모지·닮은꼴 문자·숫자 치환·띄어쓰기) 해제 후 탐지')
    own = internal_hosts(video)
    external = [u for u in urls if (urlsplit(u).hostname or '').removeprefix('www.') not in own]
    if external:
        hits['link'] = (.5, '외부 링크 포함')
    hosts = {(urlsplit(u).hostname or '').removeprefix('www.') for u in external}
    if hosts & {'bit.ly', 'tinyurl.com', 'han.gl', 'me2.do', 't.co', 'linktr.ee', 'vo.la', 'url.kr'}:
        hits['shortener'] = (1.5, '단축 URL·링크 모음')
    if hosts & {'t.me', 'open.kakao.com', 'wa.me', 'discord.gg'}:
        hits['messenger'] = (2.0, '메신저 초대 링크')
    combo = 0
    if 'contact' in hits and 'money' in hits:
        combo += 1.5
    if 'contact' in hits and 'cta' in hits:
        combo += .5
    if 'money' in hits and 'cta' in hits:
        combo += .5
    if 'phishing' in hits and external:
        combo += 1.0
    score = sum(weight for weight, _ in hits.values()) + combo
    reasons = [label for _, label in sorted(hits.values(), reverse=True)]
    # Scores surface candidates; they cannot alone justify hiding a comment.
    solicitation = found(
        r'(?:문의|연락|입장|가입|참여|신청|클릭)(?:해?주세요|하세요|바랍니다|해요|하기|환영)|'
        r'(?:보내|송금|입금)(?:주세요|세요)|'
        r'\b(?:join (?:our|my|us|the)|contact (?:me|us)|(?:dm|message|text) me|'
        r'click (?:here|the link)|sign up|claim your|send (?:me|us)|visit (?:my|our))\b')
    # Compact forms only for Korean. Never remove English word boundaries.
    solicitation = solicitation or found(
        r'(?:문의|연락|입장|가입|참여|신청|클릭)(?:해?주세요|하세요|바랍니다|해요|하기|환영)', True)
    promise = (found(r'수익보장|원금보장|고정수익|하루\d+만원|월\d+만원', True)
               or found(r'\b(?:guaranteed (?:profit|returns?)|get rich|earn \$?\d+)\b')
               or any(re.search(r'guaranteed(?:profit|return)', g) for g in glued))
    destination = bool(external or {'contact', 'profile', 'messenger'} & hits.keys())
    money_offer = promise and solicitation and destination
    gambling_offer = ('gambling' in hits and solicitation and destination and found(
        r'꽁머니|가입보너스|무료포인트|입금|충전|\b(?:bonus|free credit|deposit)\b'))
    secret_request = bool(external and solicitation and found(
        r'(?:인증번호|보안코드|시드구문|복구구문).{0,15}(?:보내|전송|입력)|'
        r'\b(?:send|share|enter)\b.{0,35}\b(?:seed phrase|recovery phrase|verification code)\b'))
    # Reporting/criticising an advert is not the same as placing that advert.
    # A warning with an actual offer stays reviewable, rather than becoming a whitelist.
    discussion = found(
        r'(?:광고|홍보|댓글|사이트|투자|사기).*(?:막을|막아|막는|막아요|막았습니다|차단|열받|조심|주의|싫|피해|비판|신고)|'
        r'(?:조심|주의|싫|신고|차단).*(?:광고|홍보|댓글|사이트|사기)|'
        r'\b(?:beware|watch out|warning|report|avoid)\b.{0,80}\b(?:scams?|spam|ads?|guaranteed profits?)\b|'
        r'\b(?:scam|spam|ads?)\b.{0,50}\b(?:annoying|dangerous|report|avoid)\b')
    strong_evidence = bool(money_offer or gambling_offer or secret_request) and not discussion
    return {'score': round(score, 2), 'signals': list(hits), 'reasons': reasons,
            'strong_evidence': strong_evidence, 'discussion': discussion,
            'solicitation': solicitation, 'destination': destination, 'deobfuscated': revealed}


def classify(text, urls, matches, video=''):
    rules = score_rules(text, urls, video)
    # Similarity cannot create its own future spam evidence. Short reactions are excluded.
    norm = normalize_text(text)
    is_long = len(norm) >= 20
    outreach = bool(rules['solicitation'] and rules['destination'] and not rules['discussion'])
    similar = is_long and any(m['verdict'] == 'spam' and m['similarity'] >= .72 for m in matches)
    promo_flood = is_long and outreach and (
        similar or sum(1 for m in matches if m.get('promo') and m['similarity'] >= .72) >= 2
    )
    if rules['strong_evidence'] or promo_flood:
        verdict = 'spam'
    elif rules['discussion'] and not (rules['solicitation'] and rules['destination']):
        verdict = 'safe'
    elif rules['score'] >= 1.5 or similar and rules['score'] >= .75 or urls and 'cta' in rules['signals']:
        verdict = 'review'
    else:
        verdict = 'safe'
    reason = ' · '.join(rules['reasons'][:3]) if verdict != 'safe' else '현재 근거 없음 · 안전을 보장하는 판정은 아닙니다.'
    if rules['deobfuscated'] and verdict != 'safe':
        reason = '난독화 해제 후 탐지 · ' + reason
    if promo_flood and not rules['strong_evidence']:
        reason = '반복·유사 홍보 유도 도배 감지 · ' + reason
    elif similar and verdict == 'review':
        reason = '이전에 의심한 댓글과 유사하지만 자동 접기 근거는 부족합니다. ' + reason
    return verdict, reason, rules
