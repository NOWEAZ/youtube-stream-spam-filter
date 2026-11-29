# 난독화 우회 개선 전/후 비교

- 개선 전: `66bcf99`의 `backend/rules.py`, 개선 후: 이 브랜치. 규칙만 사용 (블랙리스트·AI·LSH 없음).
- 문장은 직접 만든 우회 예시입니다 (실제 수집 데이터 아님). 링크는 `.test` 예약 도메인.

| 변형 | 예 | 개선 전 | 개선 후 |
|---|---|---|---|
| 원문 (한국어) | `고수익 보장 텔레그램 문의해주세요 https://promo-club.test/p` | 스팸 의심 | **스팸 의심** |
| 이모지 끼워 넣기 | `고💰수💰익 보💰장 텔💰레💰그💰램 문의해주세요 https://promo-club.test/p` | 검토 필요 | **스팸 의심** ⬆ |
| 한글 자모 섞기 | `고수익 보장 텔ㄹ그램 문의해주세요 https://promo-club.test/p` | 스팸 의심 | **스팸 의심** |
| 한글 띄어 쓰기 | `카 지 노 가입하세요 꽁머니 지급 https://promo-club.test/p` | 스팸 의심 | **스팸 의심** |
| 한국어 무료 로벅스 | `무료 로벅스 즉시 지급 생성기 https://promo-club.test/p` | 통과 | **검토 필요** ⬆ |
| 한국어 무료 로벅스 (링크 없음) | `무료 로벅스 즉시 지급 생성기 프로필 링크 확인` | 검토 필요 | **검토 필요** |
| 한국어 상품권 무료 | `문화상품권 공짜로 뿌립니다 선착순 클릭하세요 https://promo-club.test/p` | 검토 필요 | **검토 필요** |
| 원문 (영어) | `Guaranteed profit! Contact me on telegram https://promo-club` | 스팸 의심 | **스팸 의심** |
| 영어 띄어 쓰기 | `g u a r a n t e e d profit! contact me on t e l e g r a m ht` | 검토 필요 | **스팸 의심** ⬆ |
| 영어 띄어 쓰기 (전부) | `g u a r a n t e e d  p r o f i t ! contact me on telegram ht` | 검토 필요 | **스팸 의심** ⬆ |
| 키릴 문자 섞기 | `Guаrаnteed prоfit! Cоntаct me on telegrаm https://promo-club` | 통과 | **스팸 의심** ⬆ |
| 그리스 문자 섞기 | `Guαranteed prοfit! Contact me on τelegram https://promo-club` | 검토 필요 | **스팸 의심** ⬆ |
| 숫자·기호 치환 (leet) | `Guar4nteed pr0fit! c0ntact me on te1egram https://promo-club` | 통과 | **스팸 의심** ⬆ |
| 숫자·기호 치환 2 | `gu@r@nt33d pr0f1t, dm me on te|egram https://promo-club.test` | 검토 필요 | **스팸 의심** ⬆ |
| 영어 이모지 끼워 넣기 | `Guaran💰teed pro💰fit! contact me on tele💰gram https://promo-c` | 검토 필요 | **스팸 의심** ⬆ |
| 악센트·결합 문자 | `Guarantéed prôfit! Contact me on telégram https://promo-club` | 검토 필요 | **스팸 의심** ⬆ |
| 영어 free robux leet | `fr33 r0bux generator, click here https://promo-club.test/p` | 검토 필요 | **검토 필요** |
| 카지노 기호 치환 | `Join our c@$ino now, free bonus on deposit https://promo-clu` | 검토 필요 | **스팸 의심** ⬆ |
| 여러 방법 혼합 | `💸 G u a r 4 n t e e d  pr0fit 💸 cоntact me on тelegrаm https` | 통과 | **스팸 의심** ⬆ |

## 요약

| 지표 | 개선 전 | 개선 후 |
|---|---|---|
| 우회 스팸 19건 중 스팸 의심 | 4 | 15 |
| 우회 스팸 19건 중 검토 필요 | 11 | 4 |
| 우회 스팸 19건 중 통과 | 4 | 0 |
| 정상 댓글 30건 중 오탐 (통과 아님) | 0 | 0 |
