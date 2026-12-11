import re
import threading
import time
from collections import OrderedDict, deque
from .algorithms import DGIM, FlajoletMartin, MinHashLSH, extract_urls, shingles
from .opencode import OpenCodeAgent
from .rules import classify, language_of, relevant_urls
from .profiles import avatar_url, name_signals


def heuristic(text, urls, matches):
    verdict, reason, _ = classify(text, urls, matches)
    return verdict, reason


class Session:
    def __init__(self):
        self.results = OrderedDict()
        self.personal_inputs = OrderedDict()
        self.index = MinHashLSH()
        self.dgim = DGIM()
        self.fm_urls, self.fm_accounts = FlajoletMartin(), FlajoletMartin()
        self.total = self.spam = self.review = self.agent_calls = 0
        self.account_observations = 0
        self.history = deque(maxlen=60)
        self.languages = dict(ko=0, en=0, mixed=0, other=0)
        self.started = self.touched = time.monotonic()

    def stats(self):
        return {'total': self.total, 'spam': self.spam, 'review': self.review,
                'safe': self.total - self.spam - self.review,
                'window': min(self.total, self.dgim.window),
                'recent_spam_estimate': round(self.dgim.estimate(), 1),
                'unique_spam_urls_estimate': self.fm_urls.estimate(),
                'unique_spam_accounts_estimate': self.fm_accounts.estimate() if self.account_observations else None,
                'agent_calls': self.agent_calls, 'languages': dict(self.languages), 'lsh_records': len(self.index.records),
                'lsh_comparisons': self.index.comparisons, 'history': list(self.history)}


class Engine:
    def __init__(self, blocklist, opencode=None, max_sessions=32):
        self.blocklist = blocklist
        self.opencode = opencode or OpenCodeAgent()
        self.sessions = OrderedDict()
        self.max_sessions = max_sessions
        self.lock = threading.RLock()
        self.agent_times = deque()

    def analyze(self, session_id, comments, allow_opencode=False, allow_profile_images=False):
        with self.lock:
            session = self.sessions.setdefault(session_id, Session())
            self.sessions.move_to_end(session_id)
            while len(self.sessions) > self.max_sessions:
                self.sessions.popitem(last=False)
            session.touched = time.monotonic()
            results, agent_used = [], False
            for comment in comments:
                key = comment['id']
                personal = comment.get('personal_match')
                reanalysis = False
                previous = None
                if key in session.results:
                    if session.personal_inputs.get(key) == personal:
                        results.append(session.results[key])
                        continue
                    reanalysis = True
                    previous = session.results[key]
                start = time.perf_counter()
                text = comment['text'][:2000]
                urls = relevant_urls(extract_urls(text, comment.get('urls', [])), comment.get('video', ''))
                lookups = [{'url': u, **self.blocklist.lookup(u)} for u in urls]
                elements = shingles(text)
                similar, signature = session.index.query(elements)
                verdict, reason, rule = classify(text, urls, similar, comment.get('video', ''))
                outreach = bool(rule['solicitation'] and rule['destination'] and not rule['discussion'])
                independent = rule['strong_evidence']
                source = 'rules'
                if any(item['matched'] for item in lookups):
                    verdict, reason, source = 'spam', '등록된 악성 URL 또는 도메인과 정확히 일치합니다.', 'blocklist'
                    independent = True
                author_signals = name_signals(comment.get('author_name', ''))
                if verdict == 'safe' and author_signals:
                    verdict, reason, source = 'review', '작성자 이름에 홍보·연락 유도 표현이 있습니다. 단독 근거로 접지 않습니다.', 'author_profile'
                personal_applied = False
                if personal:
                    kind, label = personal['kind'], personal['label']
                    if kind == 'exact':
                        verdict = 'spam' if label == 'spam' else 'safe' if label == 'normal' else 'review'
                        reason = '이 Chrome 프로필에서 직접 스팸으로 등록한 동일 댓글입니다.' if label == 'spam' else '이 Chrome 프로필에서 직접 정상으로 등록한 동일 댓글입니다.'
                        if label == 'normal' and source == 'blocklist':
                            reason += ' 단, 등록 악성 URL 일치는 남아 있으므로 주소 안전을 보장하지 않습니다.'
                        source, independent, personal_applied = 'personal_exact', False, True
                    elif kind == 'similar' and source != 'blocklist' and not (verdict == 'spam' and personal.get('reference_label') == 'spam'):
                        verdict, reason = 'review', '내가 라벨링한 댓글과 매우 유사합니다. 새 문구는 직접 확인해 주세요.'
                        source, independent, personal_applied = 'personal_similar', False, True
                    elif kind == 'seed' and source not in ('blocklist', 'author_profile') and (label == 'spam' or verdict == 'safe'):
                        verdict = 'spam' if label == 'spam' else 'safe'
                        reason = '초기 기초 예시와 동일한 댓글입니다. 개인 라벨로 수정할 수 있습니다.'
                        source, personal_applied = 'seed_label', True
                image_url = avatar_url(comment.get('author_avatar', '')) if allow_opencode and allow_profile_images else None
                base_verdict = verdict
                agent = {'status': 'not_needed', 'calls': 0}
                if not personal_applied and (verdict == 'review' or verdict == 'safe' and image_url):
                    agent['status'] = 'disabled'
                    now = time.monotonic()
                    while self.agent_times and now - self.agent_times[0] > 60:
                        self.agent_times.popleft()
                    if allow_opencode and self.opencode.enabled:
                        agent['status'] = 'budget_limited'
                        if not agent_used and session.agent_calls <= 18 and len(self.agent_times) < 6:
                            agent_used = True
                            self.agent_times.append(now)
                            context = {}
                            if author_signals:
                                context['author_signals'] = author_signals
                            if image_url:
                                context['profile_image_url'] = image_url
                            decision, agent = self.opencode.review(text, urls, lookups, similar, **context)
                            session.agent_calls += agent['calls']
                            if decision and not (base_verdict == 'safe' and decision['verdict'] == 'review'):
                                verdict, reason, source = decision['verdict'], decision['reason'], 'opencode'
                                # Model suspicion alone must not hide a comment without solicitation + destination evidence.
                                if verdict == 'spam' and not outreach:
                                    verdict = 'review'
                                    reason = 'AI가 의심했지만 자동 접기 근거가 부족합니다. ' + reason
                if reanalysis:
                    language = previous['language']
                    session.spam += (verdict == 'spam') - (previous['verdict'] == 'spam')
                    session.review += (verdict == 'review') - (previous['verdict'] == 'review')
                else:
                    session.index.add(key, elements, signature, text, 'spam' if independent else 'safe', promo=outreach)
                    language = language_of(text)
                    session.languages[language] += 1
                    session.total += 1
                    session.spam += verdict == 'spam'
                    session.review += verdict == 'review'
                    session.dgim.add(verdict == 'spam')
                    session.history.append(1 if verdict == 'spam' else 0)
                if verdict == 'spam':
                    for url in urls:
                        session.fm_urls.add(url)
                    if comment.get('account'):
                        session.fm_accounts.add(comment['account'])
                        if not reanalysis or previous['verdict'] != 'spam':
                            session.account_observations += 1
                result = {'id': key, 'verdict': verdict, 'reason': reason, 'source': source,
                          'url_matches': sum(item['matched'] for item in lookups),
                          'similar_count': len(similar), 'agent': agent,
                          'language': language, 'score': rule['score'], 'signals': rule['signals'],
                          'author_signals': author_signals,
                          'personal_match': personal if personal_applied else None,
                          'latency_ms': round((time.perf_counter() - start) * 1000, 2)}
                session.results[key] = result
                session.personal_inputs[key] = personal
                while len(session.results) > 3000:
                    evicted_key, _ = session.results.popitem(last=False)
                    session.personal_inputs.pop(evicted_key, None)
                results.append(result)
            return {'results': results, 'stats': session.stats(), 'blocklist_count': self.blocklist.count,
                    'opencode_available': self.opencode.enabled}
