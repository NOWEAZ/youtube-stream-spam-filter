# 데이터셋 출처 및 정제 기록 (`data/SOURCE.md`)

> **주의:** `data/` 디렉터리 내의 원본 데이터와 공유 스냅샷은 임의로 덮어쓰지 마십시오.
> 아직 외부에서 내려받아 정제하지 않은 데이터셋의 건수는 `(확인 필요)`로 표기합니다.

---

## 1. 시연 및 악성 URL 데이터셋

| 항목 | 시연용 목록 (`data/demo_blocklist.txt`) | URLhaus | PhishTank |
| :--- | :--- | :--- | :--- |
| **출처 (URL)** | RFC 2606 예약 `.test` 도메인 | `https://urlhaus.abuse.ch/downloads/` | `https://phishtank.org/developer_info.php` |
| **수집 시점** | 2026-11-18 | `(확인 필요)` | `(확인 필요)` |
| **라이선스** | 내부 시연·테스트용 | CC0 1.0 Universal (Public Domain) | PhishTank Terms of Use (비상업 연구/방어 목적) |
| **건수** | 2건 (`domain:phishing.test`, `https://malware.test/download`) | `(확인 필요)` | `(확인 필요)` |

* **URL 정규화 및 2단계 조회 규칙 ([backend/algorithms.py](backend/algorithms.py), [backend/blocklist.py](backend/blocklist.py)):**
  * 스킴(`http`/`https`) 및 호스트(`www.`) 변형, 기본 포트(`:80`, `:443`), 추적 파라미터(`utm_*`, `fbclid`, `gclid`, `si`, `feature`, `mc_cid`, `mc_eid`), 말미 슬래시(`/`), 프래그먼트(`#...`)를 일관되게 정규화·매칭합니다.
  * `BloomFilter` 1차 양성 후보에 한해 SQLite(`.local/threats.sqlite3`)에서 2차 정확 일치를 확인합니다.

---

## 2. 팀 공유 AI 초벌 라벨 스냅샷 (`data/ai_labels/pilot-v1.jsonl`)

| 항목 | 내용 |
| :--- | :--- |
| **스냅샷 일자 / ID** | `2026-11-18` / `ai-draft-pilot-v1` |
| **전체 건수** | `22`건 (UCI YouTube Spam Collection `20`건 + 사용자 보고 한국어 오탐 사례 `2`건) |
| **AI 초벌 분포** | `normal: 17`, `spam: 5` (언어: `en: 20`, `ko: 2`) |
| **생성 모델 / 프롬프트** | `minimax-m3.1-flash` / `draft-label-v1` |
| **라이선스 / 출처** | UCI: CC BY 4.0 (`Alberto, T. & Lochter, J., 2015`, DOI `10.24432/C58885`) / 한국어 2건: 프로젝트 오탐 회귀 검증용 |
| **평가 유의사항** | `label_source=ai`, `human_review_status=unreviewed`, `eligible_for_gold_evaluation=false` — 사람 정답이나 최종 성능 평가용이 아닌 비교 파일럿입니다. |

---

## 3. UCI YouTube Spam Collection 분할 규칙 (`scripts/split_uci_dataset.py`)

| 항목 | 내용 |
| :--- | :--- |
| **원본 배치 경로** | `data/uci_spam/` (`Youtube01-Psy.csv` ~ `Youtube05-Shakira.csv`) |
| **원본 건수 / 분할 건수** | `(확인 필요)` |
| **분할 시드** | `SEED = 42` |
| **데이터 유출 방지** | Union-Find로 문자 3-shingle Jaccard 유사도($\ge 0.55$, 12자 미만은 완전 일치) 클러스터를 묶은 뒤, 클러스터 단위로 `reference.csv` / `validation.csv` / `test.csv`에 계층 분할합니다. |
