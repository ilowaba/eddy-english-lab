# 🎓 Eddy's English Lab · 에디의 영어 연구소

11살 아들(Eddy)과 아빠가 **각자 기기에서 접속해 함께 쓰는 영어 학습 웹앱**입니다.
Eddy는 하루 분량을 **단어 → 어순 조립 → 직독직해** 3단계로 학습하고, 아빠는 다른 기기에서 **진도를 확인**하고 **1:1 테스트**로 직접 채점하며, 원어민 수업에서 배운 단어·문장을 **직접 추가**할 수 있습니다.

- 프론트엔드: Flask 템플릿 1장 + `static/app.js`(바닐라 JS, 외부 라이브러리/CDN 없음) · 모바일 우선 반응형
- 저장소: PostgreSQL(`DATABASE_URL`, Neon/Render) 우선 + 로컬 SQLite 폴백 (`santa-letter-app`과 같은 배포 구성)
- 테스트: `python3 -m unittest -v test_app.py` (42개)

---

## ✨ 주요 기능

| 영역 | 내용 |
|---|---|
| **홈 (역할 선택)** | 👦 Eddy 학습 모드 / 👨 아빠 대시보드(4자리 PIN). 다음에 할 Day를 함께 보여 줘요. |
| **Eddy 학습 모드** | Day 1~5 카드(미시작 / 진행중 / 완료, 단계별 점수), Day별 3단계, 아빠가 남긴 한마디(테스트 결과·다시 연습할 것). |
| **Step 1 · 단어 훈련 (Word Lab)** | 단어 카드(뜻·예문·`en-US` 발음 듣기 Web Speech API) → 객관식 퀴즈(영어→한국어, 한국어→영어 각 1문제씩). |
| **Step 2 · 어순 조립 (Sentence Builder)** | 한국어 뜻 + 문장구조 힌트(자리별 역할 칩)를 보고 섞인 영어 블록을 순서대로 탭. 틀리면 몇 번째 자리가 어떤 역할인지, 지금 놓인 블록이 몇 번째로 가야 하는지 부드럽게 설명. |
| **Step 3 · 직독직해 (Chunk Reading)** | 슬래시(`/`)로 끊은 영어 청크를 앞에서부터 읽고, 뜻 블록을 왼쪽부터 순서대로 연결. 청크를 탭하면 그 청크 발음도 들려요. 틀리면 어느 청크에 어떤 뜻이 와야 하는지 알려 줘요. |
| **즉시 저장** | 각 단계가 끝나면 정답률(점), 맞힌/전체 개수, 오답 목록, 완료 시각이 바로 서버 DB에 저장돼요. |
| **아빠 대시보드 (PIN 보호)** | Day별 완료 상태, 영역별 점수·시도 횟수, 최근 학습일, **오답 노트**(틀린 단어·문장 + 아들 답), 평균 점수. |
| **아빠 1:1 테스트** | 완료한 Day(또는 전체 복습)에서 문제를 뽑아 하나씩 보여 주고, 아빠가 **⭕ 통과 / ❌ 다시 연습**을 눌러 즉시 저장. 정답 보기(청크·구조 힌트·문법), 진행 중 이어 하기, 완료 테스트 다시 보기, 삭제, 마지막에 **아빠 한마디** 저장 → Eddy 화면에 표시. |
| **학습 세트 추가** | 새 Day 만들기, 단어/문장 추가·수정·삭제. 문장은 블록/청크를 자동으로 나눠 주고, 비워 두면 단어별 블록·문장 전체 1청크로 자동 구성. |
| **설정** | 아빠 PIN 변경(기본 PIN 사용 중이면 경고), 로그아웃. |

### 🔑 기본 PIN

- 아빠 대시보드 기본 PIN은 **`1234`** 이에요. (로그인 화면에는 표시되지 않아요.)
- 처음 로그인하면 설정 탭에 “아직 기본 PIN을 쓰고 있어요” 경고가 떠요. **⚙️ 설정 → PIN 바꾸기**에서 4자리 숫자로 바꿔 주세요.
- PIN은 PBKDF2-SHA256으로 해시해 DB에 저장하고, 로그인 세션 토큰은 SHA-256 해시로 저장하며 30일 후 만료돼요. 로그인 시도는 IP당 5분에 30회로 제한돼요.

---

## 📚 기본 커리큘럼 (Day 1~5, pre-seed)

| Day | 주제 | 단어 | 문장 |
|---|---|---|---|
| Day 1 🌅 | 나의 하루 · My Day | usually, breakfast, brush, homework, shower, always | 4 |
| Day 2 🏫 | 학교생활 · School Life | classroom, subject, favorite, library, borrow, together | 4 |
| Day 3 ⚽ | 취미와 놀이 · Hobbies & Fun | hobby, practice, weekend, draw, soccer, interesting | 4 |
| Day 4 👨‍👩‍👧‍👦 | 우리 가족 · My Family | family, older, kind, cook, visit, grandparents | 4 |
| Day 5 🍔 | 맛있는 음식 · Yummy Food | delicious, hungry, order, menu, spicy, thirsty | 4 |

모든 문장은 아래 데이터를 모두 갖고 있어요 (`seed_data.py`):

- `sentence` — 전체 영어 문장
- `korean` — 자연스러운 한국어 해석
- `chunks` — 직독직해용 `[{"en": "I usually", "ko": "나는 보통"}, …]` (이으면 문장과 똑같아요)
- `word_blocks` — 어순 조립용 블록 (이으면 문장과 똑같아요)
- `structure_hint` — 블록 수와 1:1로 맞춘 자리별 역할 (`누가(주어) + 얼마나 자주 + …`)
- `grammar_point` — 11살도 이해하는 한 줄 구조 설명

시드는 DB가 비어 있을 때 딱 한 번만 들어가요(`settings.seeded`). 나중에 Day를 모두 지워도 재시작 때 되살아나지 않아요.

---

## 🚀 로컬 실행

```bash
cd eddy-english-app
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # 선택 — 기본값으로도 바로 동작
python app.py
```

→ http://localhost:5000

같은 Wi-Fi의 다른 기기(아들 폰/아빠 폰)에서 접속하려면 서버 PC의 IP로 `http://<PC-IP>:5000` 을 열면 돼요. 데이터는 같은 SQLite 파일(또는 `DATABASE_URL`의 PostgreSQL)에 저장되어 기기끼리 공유돼요.

---

## ⚙️ 환경 변수 (`.env`)

| 변수 | 기본값 | 설명 |
|---|---|---|
| `PORT` | `5000` | 로컬 실행 포트 |
| `FLASK_DEBUG` | `false` | Flask 디버그 모드 |
| `DATABASE_URL` | *(비어 있음)* | PostgreSQL URL. 설정하면 모든 데이터가 PostgreSQL에 저장(`postgres://`도 자동 정규화). 비우면 SQLite 사용 |
| `DATABASE_PATH` | `./eddy.db` (Render에서는 `/tmp/eddy.db`) | SQLite 파일 경로 |
| `DAD_DEFAULT_PIN` | `1234` | 첫 실행 때 만들 아빠 PIN (4자리) |
| `KID_NAME` | `Eddy` | 아이 화면 인사말에 쓰는 이름 |
| `RATE_LIMIT_ENABLED` | `true` | IP별 메모리 레이트 리밋 |
| `RATE_LIMIT_LOGIN_PER_5MIN` | `30` | PIN 로그인 시도 (5분) |
| `RATE_LIMIT_RESULTS_PER_MINUTE` | `240` | 학습 결과 저장 (1분) |
| `SQLITE_JOURNAL_MODE` | `DELETE` | SQLite 저널 모드 (Render 컨테이너 호환을 위해 DELETE) |

---

## ☁️ Render + Neon PostgreSQL 배포

`santa-letter-app`과 같은 방식으로 배포할 수 있어요. 포함된 파일:

- `requirements.txt` — `Flask`, `gunicorn`, `psycopg[binary]>=3.2,<4`
- `Procfile` — `web: gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT --timeout 120 app:app`
- `render.yaml` — 무료 플랜 Web Service 블루프린트 (`eddy-english-lab`)

절차:

1. 이 폴더를 GitHub 저장소로 올려요.
2. Render → **New → Blueprint**(또는 Web Service 수동 생성 + `Procfile`의 start command)로 배포해요.
3. Neon(또는 Render Postgres)에서 PostgreSQL을 만들고 **Connection string**을 Web Service 환경변수 `DATABASE_URL`에 넣어요.
4. 재배포 후 `GET /api/health` 가 `{"ok": true, "database": "postgresql", ...}` 를 돌려주는지 확인해요.
5. `DATABASE_URL`이 없으면 Render 무료 인스턴스의 `/tmp/eddy.db`를 써서 재시작/재배포 때 데이터가 초기화돼요. (구조와 시드는 자동으로 다시 만들어짐)

> `DATABASE_URL`을 넣으면 아들 기기와 아빠 기기가 같은 진도·테스트·PIN을 실시간으로 공유해요.

---

## 🔌 API 요약

모든 응답은 JSON(한국어 `message`). 아빠 전용 API는 `X-Dad-Token` 헤더(또는 `Authorization: Bearer …`)가 필요하고, 없거나 만료되면 `401 UNAUTHORIZED` 예요.

### 아이(공개)

| 메서드 · 경로 | 설명 |
|---|---|
| `GET /` | 앱 화면 |
| `GET /api/health` | `{"ok": true, "database": "sqlite" \| "postgresql", "app", "server_time"}` |
| `GET /api/curriculum` | Day 목록 + 상태(미시작/진행중/완료) + 단계별 최근 점수 |
| `GET /api/days/<id>` | Day 상세: 단어·문장(chunks, word_blocks 포함)·단계별 최근 결과 |
| `POST /api/days/<id>/steps/<words\|order\|chunks>/results` | 단계 결과 저장: `{correct_count, total_count, wrong_items[], details}` → `201 {result, day_status}` |
| `GET /api/feedback` | 완료된 아빠 테스트(한마디·통과/다시 연습 수·다시 연습할 것) 최근 8개 |

### 아빠(PIN 보호)

| 메서드 · 경로 | 설명 |
|---|---|
| `POST /api/dad/login` | `{pin}` → `{token, expires_at, pin_is_default}` |
| `POST /api/dad/logout` | 현재 세션 토큰 폐기 |
| `POST /api/dad/pin` | `{current_pin, new_pin}` — PIN 변경(다른 기기 세션은 로그아웃) |
| `GET /api/dad/overview` | 요약 + Day별 단계 결과·오답(wrong_items)·단어·문장 + 테스트 기록 |
| `POST /api/dad/days` / `PATCH` · `DELETE /api/dad/days/<id>` | 새 Day 만들기 / 수정 / 삭제(하위 데이터 함께 삭제) |
| `POST /api/dad/days/<id>/words` · `PATCH`/`DELETE /api/dad/words/<id>` | 단어 추가·수정·삭제 (`en, ko, example, example_ko`) |
| `POST /api/dad/days/<id>/sentences` · `PATCH`/`DELETE /api/dad/sentences/<id>` | 문장 추가·수정·삭제 (`sentence, korean, structure_hint, grammar_point, chunks[], word_blocks[]`) |
| `POST /api/dad/tests` | `{day_id: <id>\|null, count?: 1~100, shuffle?: bool}` → 문제 스냅샷이 담긴 테스트 |
| `GET /api/dad/tests/<id>` · `DELETE /api/dad/tests/<id>` | 테스트 조회 / 삭제 |
| `PATCH /api/dad/tests/<id>/items/<item_id>` | `{result: "pass" \| "retry" \| null}` — 채점 저장 |
| `PATCH /api/dad/tests/<id>` | `{dad_note}` — 아빠 한마디 저장 |
| `POST /api/dad/tests/<id>/finish` | `{dad_note?}` — 테스트 완료 처리 |

**테스트 문항 구성**: 단어는 Day 안 순서대로 `영어→뜻` / `뜻→영어` 를 번갈아 1문제씩, 문장은 `한국어 뜻 → 영어 문장으로 말해 보세요` 1문제씩. Day 하나는 10문제(단어 6 + 문장 4), `전체 복습`은 기본 10문제를 랜덤으로 뽑아요.

### 문장 입력 규칙 (학습 세트 추가)

- `word_blocks`를 비우면 문장을 공백으로 나눠 자동 생성. 직접 넣을 땐 `/` 로 구분(화면의 “단어별로 나누기” 버튼이 자동으로 채워요).
- `chunks`를 비우면 문장 전체를 1청크로 자동 생성. 직접 넣을 땐 `영어 = 한국어 뜻` 한 줄씩(또는 `/` 구분).
- 블록을 이은 글자와 청크를 이은 글자가 `sentence`와 (공백·대소문자 무시) 같지 않으면 친절한 한국어 오류로 거절해요. (`400 VALIDATION`)

---

## 🗄 DB 스키마

SQLite와 PostgreSQL에 같은 테이블·컬럼이 있고, PostgreSQL은 `SERIAL PRIMARY KEY`, SQLite는 `INTEGER PRIMARY KEY AUTOINCREMENT` 를 써요. 시간은 UTC ISO-8601 문자열(`YYYY-MM-DDTHH:MM:SSZ`).

- `settings(key, value, updated_at)` — `seeded`, `dad_pin`(PBKDF2 해시), `kid_name`
- `days(id, day_number, title, subtitle, emoji, description, created_at, updated_at)`
- `words(id, day_id→days, en, ko, example, example_ko, sort_order, created_at, updated_at)`
- `sentences(id, day_id→days, sentence, korean, structure_hint, grammar_point, chunks JSON, word_blocks JSON, sort_order, created_at, updated_at)`
- `step_results(id, day_id→days, step CHECK(words|order|chunks), correct_count, total_count, score, wrong_items JSON, details JSON, completed_at)`
- `tests(id, day_id→days SET NULL, scope_label, status CHECK(in_progress|completed), dad_note, created_at, completed_at)`
- `test_items(id, test_id→tests CASCADE, item_type CHECK(word|sentence), source_id, prompt, prompt_sub, answer, answer_sub, detail JSON, sort_order, result CHECK(pass|retry), graded_at)`
- `dad_sessions(token_hash PK, created_at, expires_at)`

자식 행은 `ON DELETE CASCADE` 로 Day와 함께 정리돼요.

---

## 🧪 테스트

```bash
cd eddy-english-app
python3 -m unittest -v test_app.py
# 또는
python3 -m unittest discover -v
```

네트워크 없이 Flask test client + 임시 SQLite로 돌아가요. 커버 범위:

- 시드 데이터 무결성(Day 1~5, 단어 5~6개·문장 4개, 블록/청크/힌트 정합성)
- HTML/CSS/JS 정적 점검(외부 CDN 없음, 모바일 viewport, 주요 UI 문구·`speechSynthesis` `en-US`·`X-Dad-Token` 존재)
- `/api/health`, 보안 헤더, JSON 404
- 커리큘럼/상세 API, 결과 저장 검증·점수 계산·`wrong_items` 정제·최신 결과·시도 횟수·상태 전이(미시작→진행중→완료)·오답 노트 갱신
- PIN 로그인/로그아웃/변경(다른 세션 무효화), 만료·위조 토큰 401, 로그인 레이트 리밋 429
- 1:1 테스트 생성(문항 수·방향 교대·스냅샷), 채점(pass/retry), 완료 후 채점 409, 한마디, 아이 피드백 API, 빈 Day 400, 전체 랜덤 10문제
- 학습 세트 관리(새 Day, 단어/문장 CRUD, 자동 블록·청크, 정합성 오류 400, Day 삭제 cascade)
- DB 레이어(시드 1회성, 삭제 후 재시드 방지, PIN 해시, 세션, PostgreSQL URL/스키마 점검)
- **PostgreSQL 코드 경로 전체 흐름**(sqlite3 호환 shim으로 `%s` 플레이스홀더·`SERIAL`·`INSERT … RETURNING id`·`ON CONFLICT` SQL을 실제 파서로 실행): 시드 → 결과 저장 → PIN 로그인/변경 → 1:1 테스트 채점·완료 → 아이 피드백 → Day/단어/문장 CRUD·삭제 cascade

실제 브라우저(Playwright/Chromium, 모바일 390×844 + 데스크톱 1280×900)로 Day 1 전체 학습 → 아빠 로그인·진도·오답 확인 → 1:1 테스트 채점·한마디 → 학습 세트 추가·삭제 → PIN 변경 → Eddy 피드백 확인까지 23단계를 통과 확인했어요. 스크린샷은 `/workspace/eddy-english-app-preview/` 에 있어요.

---

## 📁 프로젝트 구조

```
eddy-english-app/
├── app.py              # Flask 앱 팩토리, 라우트, 검증, 레이트 리밋
├── db.py               # SQLite/PostgreSQL 저장소 (Day·단어·문장·결과·테스트·세션·설정)
├── security.py         # PIN PBKDF2 해시, 세션 토큰 해시
├── seed_data.py        # Day 1~5 기본 커리큘럼
├── templates/index.html
├── static/style.css    # Eddy 모드(밝고 큼직) + 아빠 모드(차분한 대시보드), 모바일 우선
├── static/app.js       # 해시 라우터 기반 SPA (단어 카드·퀴즈·어순 조립·직독직해·대시보드·테스트·관리)
├── test_app.py         # unittest 42개
├── requirements.txt
├── Procfile
├── render.yaml
├── .env.example
├── .gitignore
└── README.md
```

---

## 🛠 문제 해결

| 증상 | 해결 |
|---|---|
| 데이터가 재배포 후 사라짐 | Render 무료는 임시 파일시스템이에요. `DATABASE_URL`(Neon/Render Postgres)을 연결하고 `/api/health`에서 `"database": "postgresql"` 인지 확인하세요. |
| PIN을 잊었어요 | 환경변수 `DAD_DEFAULT_PIN`은 **첫 생성 때만** 쓰여요. PIN을 잊었다면 DB의 `settings` 테이블에서 `key='dad_pin'` 행을 지우고 재시작하면 환경변수 값(기본 1234)으로 다시 만들어져요. (학습 기록은 그대로) |
| 소리가 안 나요 | 발음은 브라우저 Web Speech API(`en-US`)를 써요. iOS는 무음 모드에서 TTS가 들리지 않을 수 있으니 벨소리 모드로 확인해 주세요. |
| 첫 접속이 오래 걸려요 | Render 무료 인스턴스는 15분 유휴 후 잠들며 첫 접속에 최대 ~50초가 걸려요. |
| 글자를 못 읽겠어요(엔터가 이상해요) | 학습 세트 폼의 “단어별로 나누기”와 청크 `=` 형식을 쓰면 실수를 줄일 수 있어요. 서버가 정합성을 다시 확인해 친절한 오류를 보여 줘요. |
