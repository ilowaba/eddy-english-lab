"""Eddy's English Lab — Flask application.

11살 Eddy가 혼자서도 할 수 있는 세 단계 영어 학습(단어 → 어순 조립 → 직독직해)과,
아빠가 다른 기기에서 진도·오답을 확인하고 1:1 테스트를 채점하는 대시보드를 제공한다.

Run locally:   python app.py
Production:    gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT --timeout 120 app:app
"""
from __future__ import annotations

import json
import logging
import os
import random
import re
import threading
import time
from collections import defaultdict, deque

from flask import Flask, current_app, jsonify, render_template, request, Response

from db import (
    STEP_NAMES,
    Database,
    to_iso,
    utcnow,
)
from security import (
    hash_pin,
    hash_token,
    new_session_token,
    session_expiry,
    verify_pin,
)
from seed_data import SEED_DAYS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("eddy_app")

PIN_PATTERN = re.compile(r"^\d{4}$")


# ---------------------------------------------------------------------------
# Tiny .env loader (no external dependency)
# ---------------------------------------------------------------------------

def load_env_file(path: str) -> None:
    """Load KEY=VALUE lines from a .env file without overriding real env vars."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        log.warning("Could not read .env file at %s", path)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def default_database_path() -> str:
    """Where the SQLite database file lives by default.

    An explicit DATABASE_PATH always wins. On Render (RENDER env var set) the
    app directory sits on a container overlay filesystem, so default to the
    writable /tmp instead.
    """
    explicit = (os.environ.get("DATABASE_PATH") or "").strip()
    if explicit:
        return explicit
    if _env_bool("RENDER", False):
        return "/tmp/eddy.db"
    return os.path.join(BASE_DIR, "eddy.db")


def build_default_config() -> dict:
    return {
        "DATABASE_URL": (os.environ.get("DATABASE_URL") or "").strip(),
        "DATABASE_PATH": default_database_path(),
        "DAD_DEFAULT_PIN": (os.environ.get("DAD_DEFAULT_PIN") or "1234").strip() or "1234",
        "KID_NAME": (os.environ.get("KID_NAME") or "Eddy").strip() or "Eddy",
        "SESSION_DAYS": 30,
        "RATE_LIMIT_ENABLED": _env_bool("RATE_LIMIT_ENABLED", True),
        "RATE_LIMIT_LOGIN_PER_5MIN": int(_env_float("RATE_LIMIT_LOGIN_PER_5MIN", 30)),
        "RATE_LIMIT_RESULTS_PER_MINUTE": int(_env_float("RATE_LIMIT_RESULTS_PER_MINUTE", 240)),
        "MAX_NOTE_LENGTH": 500,
        "MAX_WRONG_ITEMS": 200,
    }


# ---------------------------------------------------------------------------
# Simple in-memory sliding-window rate limiter
# ---------------------------------------------------------------------------

class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = int(max_requests)
        self.window_seconds = int(window_seconds)
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.max_requests <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[key]
            cutoff = now - self.window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            if len(self._hits) > 5000:
                for k in [k for k, v in self._hits.items() if not v]:
                    self._hits.pop(k, None)
            return True


# ---------------------------------------------------------------------------
# API errors & helpers
# ---------------------------------------------------------------------------

class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def get_db() -> Database:
    return current_app.extensions["db"]


def client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def rate_limited(limit_kind: str) -> bool:
    if not current_app.config.get("RATE_LIMIT_ENABLED"):
        return False
    limiter: SlidingWindowLimiter = current_app.extensions["limiters"][limit_kind]
    return not limiter.allow(f"{limit_kind}:{client_ip()}")


def json_body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def error_response(status: int, code: str, message: str):
    return jsonify({"ok": False, "error": code, "message": message}), status


def parse_int(value) -> int:
    if isinstance(value, bool):
        raise ValueError("bool is not an int")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
        return int(value.strip())
    raise ValueError("not an integer")


def _text(value) -> str:
    if value is None or isinstance(value, (dict, list, bool)):
        return ""
    return str(value).strip()


def require_text(data: dict, key: str, label: str, max_len: int, required: bool = True) -> str:
    text = _text(data.get(key))
    if required and not text:
        raise ApiError(400, "VALIDATION", f"{label} 칸을 채워 주세요.")
    if len(text) > max_len:
        raise ApiError(400, "VALIDATION", f"{label}은(는) {max_len}자까지 쓸 수 있어요.")
    return text


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().lower()


def sanitize_wrong_items(raw, max_items: int = 200) -> list[dict]:
    if not isinstance(raw, list):
        return []
    allowed_keys = (
        "type", "item_id", "en", "ko", "sentence", "korean",
        "direction", "given", "prompt", "correct", "attempts",
    )
    cleaned: list[dict] = []
    for item in raw[: max_items]:
        if not isinstance(item, dict):
            continue
        clean: dict = {}
        for key in allowed_keys:
            if key not in item:
                continue
            value = item[key]
            if isinstance(value, bool) or value is None:
                continue
            if key in ("item_id", "attempts"):
                try:
                    clean[key] = int(value)
                except (TypeError, ValueError):
                    continue
            elif isinstance(value, (int, float)):
                clean[key] = value
            elif isinstance(value, str):
                text = value.strip()
                if text:
                    clean[key] = text[:300]
        if clean:
            cleaned.append(clean)
    return cleaned


def sanitize_details(raw) -> dict:
    if not isinstance(raw, dict):
        return {}
    try:
        text = json.dumps(raw, ensure_ascii=False)
    except (TypeError, ValueError):
        return {}
    if len(text) > 4000:
        return {}
    return json.loads(text)


def normalize_chunks(raw, sentence: str, korean: str) -> list[dict]:
    """Validate and clean chunk data; default to a single whole-sentence chunk."""
    if raw is None:
        raw_list: list = []
    elif isinstance(raw, str):
        raw_list = []
        for part in re.split(r"\n|\s+/\s+", raw):
            part = part.strip()
            if not part:
                continue
            match = re.match(r"^(.+?)\s*(?:=|→|=>|::)\s*(.+)$", part)
            if match:
                raw_list.append({"en": match.group(1).strip(), "ko": match.group(2).strip()})
            else:
                raw_list.append({"en": part, "ko": ""})
    elif isinstance(raw, list):
        raw_list = raw
    else:
        raise ApiError(400, "VALIDATION", "청크 형식이 올바르지 않아요.")

    cleaned: list[dict] = []
    for item in raw_list[:30]:
        if isinstance(item, dict):
            en = _text(item.get("en"))
            ko = _text(item.get("ko"))
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            en, ko = _text(item[0]), _text(item[1])
        else:
            continue
        if not en and not ko:
            continue
        if not en or not ko:
            raise ApiError(400, "VALIDATION", "청크마다 영어와 한국어 뜻을 모두 넣어 주세요.")
        if len(en) > 200 or len(ko) > 200:
            raise ApiError(400, "VALIDATION", "청크 하나는 200자까지 쓸 수 있어요.")
        cleaned.append({"en": en, "ko": ko})

    if not cleaned:
        return [{"en": sentence, "ko": korean}]

    joined = " ".join(c["en"] for c in cleaned)
    if _norm(joined) != _norm(sentence):
        raise ApiError(
            400, "VALIDATION",
            f"직독직해 청크를 모두 이으면 '{joined}'인데, 영어 문장은 '{sentence}'예요. 똑같이 맞춰 주세요.",
        )
    return cleaned


def normalize_word_blocks(raw, sentence: str) -> list[str]:
    """Validate and clean word blocks; default to splitting the sentence by spaces."""
    if raw is None:
        raw_list: list = []
    elif isinstance(raw, str):
        raw_list = raw.split("/")
    elif isinstance(raw, list):
        raw_list = raw
    else:
        raise ApiError(400, "VALIDATION", "어순 블록 형식이 올바르지 않아요.")

    blocks: list[str] = []
    for item in raw_list[:60]:
        if isinstance(item, (dict, list, bool)):
            continue
        text = _text(item)
        if not text:
            continue
        if len(text) > 100:
            raise ApiError(400, "VALIDATION", "어순 블록 하나는 100자까지 쓸 수 있어요.")
        blocks.append(text)

    if not blocks:
        blocks = sentence.split()

    joined = " ".join(blocks)
    if _norm(joined) != _norm(sentence):
        raise ApiError(
            400, "VALIDATION",
            f"어순 블록을 모두 이으면 '{joined}'인데, 영어 문장은 '{sentence}'예요. 똑같이 맞춰 주세요.",
        )
    return blocks


def parse_sentence_payload(data: dict, existing: dict | None = None) -> dict:
    existing = existing or {}

    def pick(key: str, default=""):
        if key in data:
            return data.get(key)
        return existing.get(key, default)

    sentence = _text(pick("sentence", ""))
    korean = _text(pick("korean", ""))
    if not sentence:
        raise ApiError(400, "VALIDATION", "영어 문장 칸을 채워 주세요.")
    if not korean:
        raise ApiError(400, "VALIDATION", "한국어 뜻 칸을 채워 주세요.")
    if len(sentence) > 300:
        raise ApiError(400, "VALIDATION", "영어 문장은 300자까지 쓸 수 있어요.")
    if len(korean) > 300:
        raise ApiError(400, "VALIDATION", "한국어 뜻은 300자까지 쓸 수 있어요.")

    structure_hint = _text(pick("structure_hint", ""))
    grammar_point = _text(pick("grammar_point", ""))
    if len(structure_hint) > 300:
        raise ApiError(400, "VALIDATION", "문장구조 힌트는 300자까지 쓸 수 있어요.")
    if len(grammar_point) > 500:
        raise ApiError(400, "VALIDATION", "문법 한 줄 설명은 500자까지 쓸 수 있어요.")

    raw_chunks = data.get("chunks") if "chunks" in data else existing.get("chunks")
    raw_blocks = data.get("word_blocks") if "word_blocks" in data else existing.get("word_blocks")

    return {
        "sentence": sentence,
        "korean": korean,
        "structure_hint": structure_hint,
        "grammar_point": grammar_point,
        "chunks": normalize_chunks(raw_chunks, sentence, korean),
        "word_blocks": normalize_word_blocks(raw_blocks, sentence),
    }


# ---------------------------------------------------------------------------
# Payload builders
# ---------------------------------------------------------------------------

def _group_by_day(items: list[dict]) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = defaultdict(list)
    for item in items:
        grouped[int(item["day_id"])].append(item)
    return grouped


def build_day_payload(
    day: dict,
    words_by_day: dict[int, list[dict]],
    sentences_by_day: dict[int, list[dict]],
    latest: dict[tuple[int, str], dict],
    full: bool = False,
) -> dict:
    day_id = int(day["id"])
    steps: dict = {}
    last_studied = None
    for step in STEP_NAMES:
        result = latest.get((day_id, step))
        if result:
            if full:
                steps[step] = result
            else:
                steps[step] = {
                    "score": result["score"],
                    "correct_count": result["correct_count"],
                    "total_count": result["total_count"],
                    "completed_at": result["completed_at"],
                    "attempts": result.get("attempts", 1),
                }
            if last_studied is None or result["completed_at"] > last_studied:
                last_studied = result["completed_at"]
        else:
            steps[step] = None

    done = sum(1 for step in STEP_NAMES if steps[step])
    if done == len(STEP_NAMES):
        status = "completed"
    elif done > 0:
        status = "in_progress"
    else:
        status = "not_started"

    payload = {
        "id": day_id,
        "day_number": day["day_number"],
        "title": day["title"],
        "subtitle": day.get("subtitle") or "",
        "emoji": day.get("emoji") or "📘",
        "description": day.get("description") or "",
        "word_count": len(words_by_day.get(day_id, [])),
        "sentence_count": len(sentences_by_day.get(day_id, [])),
        "status": status,
        "last_studied": last_studied,
        "steps": steps,
    }
    if full:
        payload["words"] = words_by_day.get(day_id, [])
        payload["sentences"] = sentences_by_day.get(day_id, [])
    return payload


def test_view(test: dict) -> dict:
    items = test.get("items", [])
    return {
        "id": test["id"],
        "day_id": test.get("day_id"),
        "scope_label": test["scope_label"],
        "status": test["status"],
        "dad_note": test.get("dad_note") or "",
        "created_at": test["created_at"],
        "completed_at": test.get("completed_at"),
        "items": [
            {
                "id": item["id"],
                "item_type": item["item_type"],
                "source_id": item.get("source_id"),
                "prompt": item["prompt"],
                "prompt_sub": item.get("prompt_sub") or "",
                "answer": item["answer"],
                "answer_sub": item.get("answer_sub") or "",
                "detail": item.get("detail") or {},
                "sort_order": item.get("sort_order", 0),
                "result": item.get("result"),
                "graded_at": item.get("graded_at"),
            }
            for item in items
        ],
        "counts": {
            "total": len(items),
            "pass": sum(1 for i in items if i.get("result") == "pass"),
            "retry": sum(1 for i in items if i.get("result") == "retry"),
            "ungraded": sum(1 for i in items if i.get("result") is None),
        },
    }


def test_summary_row(test: dict) -> dict:
    return {
        "id": test["id"],
        "day_id": test.get("day_id"),
        "scope_label": test["scope_label"],
        "status": test["status"],
        "dad_note": test.get("dad_note") or "",
        "created_at": test["created_at"],
        "completed_at": test.get("completed_at"),
        "total_items": test.get("total_items", 0),
        "pass_count": test.get("pass_count", 0),
        "retry_count": test.get("retry_count", 0),
        "ungraded_count": test.get("ungraded_count", 0),
    }


def build_test_pool(
    days: list[dict],
    words_by_day: dict[int, list[dict]],
    sentences_by_day: dict[int, list[dict]],
) -> list[dict]:
    pool: list[dict] = []
    for day in days:
        day_id = int(day["id"])
        for index, word in enumerate(words_by_day.get(day_id, [])):
            detail = {
                "example": word.get("example") or "",
                "example_ko": word.get("example_ko") or "",
            }
            if index % 2 == 0:
                pool.append({
                    "item_type": "word",
                    "source_id": word["id"],
                    "prompt": word["en"],
                    "prompt_sub": "뜻은 무엇일까요?",
                    "answer": word["ko"],
                    "answer_sub": word.get("example") or "",
                    "detail": detail,
                })
            else:
                pool.append({
                    "item_type": "word",
                    "source_id": word["id"],
                    "prompt": word["ko"],
                    "prompt_sub": "영어 단어는 무엇일까요?",
                    "answer": word["en"],
                    "answer_sub": word.get("example") or "",
                    "detail": detail,
                })
        for sentence in sentences_by_day.get(day_id, []):
            pool.append({
                "item_type": "sentence",
                "source_id": sentence["id"],
                "prompt": sentence["korean"],
                "prompt_sub": "영어 문장으로 말해 보세요",
                "answer": sentence["sentence"],
                "answer_sub": sentence.get("structure_hint") or "",
                "detail": {
                    "structure_hint": sentence.get("structure_hint") or "",
                    "grammar_point": sentence.get("grammar_point") or "",
                    "chunks": sentence.get("chunks") or [],
                    "korean": sentence.get("korean") or "",
                },
            })
    return pool


# ---------------------------------------------------------------------------
# App factory & routes
# ---------------------------------------------------------------------------

def create_app(config: dict | None = None) -> Flask:
    load_env_file(os.path.join(BASE_DIR, ".env"))

    flask_app = Flask(__name__)
    flask_app.config.update(build_default_config())
    if config:
        flask_app.config.update(config)
    flask_app.json.ensure_ascii = False

    db = Database(flask_app.config["DATABASE_PATH"], url=flask_app.config.get("DATABASE_URL"))
    db.init()
    db.seed_if_needed(
        SEED_DAYS,
        default_pin=flask_app.config["DAD_DEFAULT_PIN"],
        kid_name=flask_app.config["KID_NAME"],
    )
    flask_app.extensions["db"] = db
    flask_app.extensions["limiters"] = {
        "login": SlidingWindowLimiter(flask_app.config["RATE_LIMIT_LOGIN_PER_5MIN"], 300),
        "result": SlidingWindowLimiter(flask_app.config["RATE_LIMIT_RESULTS_PER_MINUTE"], 60),
    }

    register_routes(flask_app)
    return flask_app


def require_dad():
    """Return ``(auth_info, error_response)`` for a dad-protected request."""
    token = (request.headers.get("X-Dad-Token") or "").strip()
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if not token:
        return None, error_response(401, "UNAUTHORIZED", "PIN을 다시 입력해 주세요.")
    token_hash = hash_token(token)
    db = get_db()
    session = db.get_session(token_hash)
    if not session or session["expires_at"] <= to_iso(utcnow()):
        if session:
            db.delete_session(token_hash)
        return None, error_response(401, "UNAUTHORIZED", "PIN 확인이 만료됐어요. 다시 입력해 주세요.")
    return {"token_hash": token_hash, "session": session}, None


def register_routes(flask_app: Flask) -> None:

    @flask_app.after_request
    def add_security_headers(response: Response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @flask_app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return error_response(exc.status, exc.code, exc.message)

    @flask_app.get("/")
    def index():
        return render_template("index.html")

    # -- health ------------------------------------------------------------

    @flask_app.get("/api/health")
    def health():
        return jsonify({
            "ok": True,
            "app": "Eddy's English Lab",
            "database": get_db().backend,
            "server_time": to_iso(utcnow()),
        })

    # -- Eddy (public) -----------------------------------------------------

    @flask_app.get("/api/curriculum")
    def curriculum():
        db = get_db()
        days = db.list_days()
        words_by_day = _group_by_day(db.list_words())
        sentences_by_day = _group_by_day(db.list_sentences())
        latest = db.latest_results()
        return jsonify({
            "ok": True,
            "kid_name": current_app.config["KID_NAME"],
            "days": [
                build_day_payload(day, words_by_day, sentences_by_day, latest)
                for day in days
            ],
            "server_time": to_iso(utcnow()),
        })

    @flask_app.get("/api/days/<int:day_id>")
    def day_detail(day_id: int):
        db = get_db()
        day = db.get_day(day_id)
        if not day:
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
        words = db.list_words(day_id)
        sentences = db.list_sentences(day_id)
        latest = db.latest_results(day_id)
        payload = build_day_payload(
            day,
            {day_id: words},
            {day_id: sentences},
            latest,
            full=True,
        )
        payload["words"] = words
        payload["sentences"] = sentences
        return jsonify({"ok": True, "day": payload})

    @flask_app.post("/api/days/<int:day_id>/steps/<step>/results")
    def record_step_result(day_id: int, step: str):
        if step not in STEP_NAMES:
            raise ApiError(404, "UNKNOWN_STEP", "알 수 없는 학습 단계예요.")
        if rate_limited("result"):
            raise ApiError(429, "RATE_LIMITED", "잠시 쉬었다가 다시 저장해 주세요.")
        db = get_db()
        day = db.get_day(day_id)
        if not day:
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")

        data = json_body()
        try:
            total_count = parse_int(data.get("total_count"))
            correct_count = parse_int(data.get("correct_count"))
        except (TypeError, ValueError):
            raise ApiError(400, "VALIDATION", "점수 정보가 올바르지 않아요.")
        if total_count < 1 or total_count > 200:
            raise ApiError(400, "VALIDATION", "문제 수는 1~200 사이여야 해요.")
        if correct_count < 0 or correct_count > total_count:
            raise ApiError(400, "VALIDATION", "맞힌 개수가 문제 수와 맞지 않아요.")

        wrong_items = sanitize_wrong_items(
            data.get("wrong_items"), max_items=current_app.config["MAX_WRONG_ITEMS"]
        )
        details = sanitize_details(data.get("details"))
        score = round(correct_count / total_count * 100)

        result = db.add_step_result(
            day_id,
            step,
            correct_count=correct_count,
            total_count=total_count,
            score=score,
            wrong_items=wrong_items,
            details=details,
        )

        words_by_day = _group_by_day(db.list_words())
        sentences_by_day = _group_by_day(db.list_sentences())
        latest = db.latest_results()
        day_payload = build_day_payload(day, words_by_day, sentences_by_day, latest)

        return jsonify({
            "ok": True,
            "result": result,
            "day_status": {"status": day_payload["status"], "steps": day_payload["steps"]},
        }), 201

    @flask_app.get("/api/feedback")
    def kid_feedback():
        db = get_db()
        tests = db.list_tests(limit=40)
        out = []
        for row in tests:
            if row["status"] != "completed":
                continue
            test = db.get_test(row["id"])
            if not test:
                continue
            retry_items = [
                {
                    "item_type": item["item_type"],
                    "prompt": item["prompt"],
                    "prompt_sub": item.get("prompt_sub") or "",
                    "answer": item["answer"],
                    "answer_sub": item.get("answer_sub") or "",
                }
                for item in test["items"]
                if item["result"] == "retry"
            ]
            out.append({
                "id": test["id"],
                "day_id": test.get("day_id"),
                "scope_label": test["scope_label"],
                "completed_at": test["completed_at"],
                "dad_note": test.get("dad_note") or "",
                "pass_count": test["pass_count"],
                "retry_count": test["retry_count"],
                "total_graded": test["pass_count"] + test["retry_count"],
                "retry_items": retry_items,
            })
            if len(out) >= 8:
                break
        return jsonify({"ok": True, "tests": out})

    # -- dad auth ----------------------------------------------------------

    @flask_app.post("/api/dad/login")
    def dad_login():
        if rate_limited("login"):
            raise ApiError(429, "RATE_LIMITED", "시도가 너무 많아요. 잠시 뒤에 다시 해 주세요.")
        data = json_body()
        pin = _text(data.get("pin"))
        if not PIN_PATTERN.match(pin):
            raise ApiError(400, "VALIDATION", "PIN은 4자리 숫자예요.")
        db = get_db()
        stored = db.get_setting("dad_pin")
        if not verify_pin(pin, stored):
            raise ApiError(401, "INVALID_PIN", "PIN이 맞지 않아요. 다시 입력해 주세요.")
        token = new_session_token()
        expires_at = session_expiry(current_app.config["SESSION_DAYS"])
        db.create_session(hash_token(token), expires_at)
        return jsonify({
            "ok": True,
            "token": token,
            "expires_at": expires_at,
            "pin_is_default": verify_pin("1234", stored),
        })

    @flask_app.post("/api/dad/logout")
    def dad_logout():
        auth, err = require_dad()
        if err:
            return err
        get_db().delete_session(auth["token_hash"])
        return jsonify({"ok": True})

    @flask_app.post("/api/dad/pin")
    def dad_change_pin():
        auth, err = require_dad()
        if err:
            return err
        data = json_body()
        current_pin = _text(data.get("current_pin"))
        new_pin = _text(data.get("new_pin"))
        if not PIN_PATTERN.match(current_pin):
            raise ApiError(400, "VALIDATION", "지금 PIN은 4자리 숫자예요.")
        if not PIN_PATTERN.match(new_pin):
            raise ApiError(400, "VALIDATION", "새 PIN은 4자리 숫자로 정해 주세요.")
        db = get_db()
        stored = db.get_setting("dad_pin")
        if not verify_pin(current_pin, stored):
            raise ApiError(400, "WRONG_PIN", "지금 PIN이 맞지 않아요.")
        if verify_pin(new_pin, stored):
            raise ApiError(400, "VALIDATION", "지금 쓰는 PIN과 다른 PIN으로 바꿔 주세요.")
        db.set_setting("dad_pin", hash_pin(new_pin))
        db.delete_sessions_except(auth["token_hash"])
        return jsonify({"ok": True})

    # -- dad dashboard -----------------------------------------------------

    @flask_app.get("/api/dad/overview")
    def dad_overview():
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        days = db.list_days()
        words_by_day = _group_by_day(db.list_words())
        sentences_by_day = _group_by_day(db.list_sentences())
        latest = db.latest_results()
        day_payloads = [
            build_day_payload(day, words_by_day, sentences_by_day, latest, full=True)
            for day in days
        ]

        all_scores: list[int] = []
        last_studied = None
        for payload in day_payloads:
            for step in STEP_NAMES:
                result = payload["steps"][step]
                if result:
                    all_scores.append(int(result["score"]))
            if payload["last_studied"] and (last_studied is None or payload["last_studied"] > last_studied):
                last_studied = payload["last_studied"]

        summary = {
            "total_days": len(day_payloads),
            "completed_days": sum(1 for d in day_payloads if d["status"] == "completed"),
            "in_progress_days": sum(1 for d in day_payloads if d["status"] == "in_progress"),
            "not_started_days": sum(1 for d in day_payloads if d["status"] == "not_started"),
            "average_score": round(sum(all_scores) / len(all_scores)) if all_scores else None,
            "last_studied": last_studied,
            "pin_is_default": verify_pin("1234", db.get_setting("dad_pin")),
            "kid_name": current_app.config["KID_NAME"],
        }
        tests = [test_summary_row(t) for t in db.list_tests(limit=30)]
        return jsonify({"ok": True, "summary": summary, "days": day_payloads, "tests": tests})

    # -- dad: curriculum management ----------------------------------------

    @flask_app.post("/api/dad/days")
    def dad_create_day():
        auth, err = require_dad()
        if err:
            return err
        data = json_body()
        title = require_text(data, "title", "Day 제목", 60)
        subtitle = require_text(data, "subtitle", "영어 부제", 60, required=False)
        emoji = require_text(data, "emoji", "이모지", 8, required=False) or "📘"
        description = require_text(data, "description", "설명", 300, required=False)
        day = get_db().create_day(
            title=title, subtitle=subtitle, emoji=emoji, description=description
        )
        return jsonify({"ok": True, "day": day}), 201

    @flask_app.patch("/api/dad/days/<int:day_id>")
    def dad_update_day(day_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        if not db.get_day(day_id):
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
        data = json_body()
        fields = {}
        if "title" in data:
            fields["title"] = require_text(data, "title", "Day 제목", 60)
        if "subtitle" in data:
            fields["subtitle"] = require_text(data, "subtitle", "영어 부제", 60, required=False)
        if "emoji" in data:
            fields["emoji"] = require_text(data, "emoji", "이모지", 8, required=False) or "📘"
        if "description" in data:
            fields["description"] = require_text(data, "description", "설명", 300, required=False)
        day = db.update_day(day_id, **fields)
        return jsonify({"ok": True, "day": day})

    @flask_app.delete("/api/dad/days/<int:day_id>")
    def dad_delete_day(day_id: int):
        auth, err = require_dad()
        if err:
            return err
        if not get_db().delete_day(day_id):
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
        return jsonify({"ok": True})

    @flask_app.post("/api/dad/days/<int:day_id>/words")
    def dad_create_word(day_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        if not db.get_day(day_id):
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
        data = json_body()
        word = db.create_word(
            day_id,
            en=require_text(data, "en", "영어 단어", 60),
            ko=require_text(data, "ko", "한국어 뜻", 80),
            example=require_text(data, "example", "예문", 200, required=False),
            example_ko=require_text(data, "example_ko", "예문 뜻", 200, required=False),
        )
        return jsonify({"ok": True, "word": word}), 201

    @flask_app.patch("/api/dad/words/<int:word_id>")
    def dad_update_word(word_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        if not db.get_word(word_id):
            raise ApiError(404, "WORD_NOT_FOUND", "그 단어를 찾을 수 없어요.")
        data = json_body()
        fields = {}
        if "en" in data:
            fields["en"] = require_text(data, "en", "영어 단어", 60)
        if "ko" in data:
            fields["ko"] = require_text(data, "ko", "한국어 뜻", 80)
        if "example" in data:
            fields["example"] = require_text(data, "example", "예문", 200, required=False)
        if "example_ko" in data:
            fields["example_ko"] = require_text(data, "example_ko", "예문 뜻", 200, required=False)
        word = db.update_word(word_id, **fields)
        return jsonify({"ok": True, "word": word})

    @flask_app.delete("/api/dad/words/<int:word_id>")
    def dad_delete_word(word_id: int):
        auth, err = require_dad()
        if err:
            return err
        if not get_db().delete_word(word_id):
            raise ApiError(404, "WORD_NOT_FOUND", "그 단어를 찾을 수 없어요.")
        return jsonify({"ok": True})

    @flask_app.post("/api/dad/days/<int:day_id>/sentences")
    def dad_create_sentence(day_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        if not db.get_day(day_id):
            raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
        fields = parse_sentence_payload(json_body())
        sentence = db.create_sentence(day_id, **fields)
        return jsonify({"ok": True, "sentence": sentence}), 201

    @flask_app.patch("/api/dad/sentences/<int:sentence_id>")
    def dad_update_sentence(sentence_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        existing = db.get_sentence(sentence_id)
        if not existing:
            raise ApiError(404, "SENTENCE_NOT_FOUND", "그 문장을 찾을 수 없어요.")
        fields = parse_sentence_payload(json_body(), existing=existing)
        sentence = db.update_sentence(sentence_id, **fields)
        return jsonify({"ok": True, "sentence": sentence})

    @flask_app.delete("/api/dad/sentences/<int:sentence_id>")
    def dad_delete_sentence(sentence_id: int):
        auth, err = require_dad()
        if err:
            return err
        if not get_db().delete_sentence(sentence_id):
            raise ApiError(404, "SENTENCE_NOT_FOUND", "그 문장을 찾을 수 없어요.")
        return jsonify({"ok": True})

    # -- dad: 1:1 test sessions --------------------------------------------

    @flask_app.post("/api/dad/tests")
    def dad_create_test():
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        data = json_body()

        raw_day = data.get("day_id")
        day_id = None
        days: list[dict]
        if raw_day in (None, "", "all"):
            day_id = None
            days = db.list_days()
            scope_label = "전체 복습"
        else:
            try:
                day_id = parse_int(raw_day)
            except ValueError:
                raise ApiError(400, "VALIDATION", "Day 정보가 올바르지 않아요.")
            day = db.get_day(day_id)
            if not day:
                raise ApiError(404, "DAY_NOT_FOUND", "그 Day를 찾을 수 없어요.")
            days = [day]
            scope_label = f"Day {day['day_number']} · {day['title']}"

        if not days:
            raise ApiError(400, "EMPTY", "테스트로 낼 학습 세트가 아직 없어요.")

        words_by_day = _group_by_day(db.list_words())
        sentences_by_day = _group_by_day(db.list_sentences())
        pool = build_test_pool(days, words_by_day, sentences_by_day)
        if not pool:
            raise ApiError(400, "EMPTY", "테스트로 낼 단어나 문장이 없어요.")

        raw_count = data.get("count")
        count = None
        if raw_count not in (None, ""):
            try:
                count = parse_int(raw_count)
            except ValueError:
                raise ApiError(400, "VALIDATION", "문항 수가 올바르지 않아요.")
            if count < 1 or count > 100:
                raise ApiError(400, "VALIDATION", "문항 수는 1~100 사이로 정해 주세요.")

        shuffle = data.get("shuffle")
        if shuffle is None:
            shuffle = True
        elif isinstance(shuffle, str):
            shuffle = shuffle.strip().lower() in ("1", "true", "yes", "on")
        else:
            shuffle = bool(shuffle)

        if day_id is not None:
            effective_count = count if count is not None else len(pool)
        else:
            effective_count = count if count is not None else 10
        effective_count = max(1, min(effective_count, len(pool)))

        if shuffle:
            items = random.sample(pool, effective_count)
        else:
            items = pool[:effective_count]

        test = db.create_test(day_id=day_id, scope_label=scope_label, items=items)
        return jsonify({"ok": True, "test": test_view(test)}), 201

    @flask_app.get("/api/dad/tests/<int:test_id>")
    def dad_get_test(test_id: int):
        auth, err = require_dad()
        if err:
            return err
        test = get_db().get_test(test_id)
        if not test:
            raise ApiError(404, "TEST_NOT_FOUND", "그 테스트를 찾을 수 없어요.")
        return jsonify({"ok": True, "test": test_view(test)})

    @flask_app.patch("/api/dad/tests/<int:test_id>")
    def dad_update_test_note(test_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        test = db.get_test(test_id)
        if not test:
            raise ApiError(404, "TEST_NOT_FOUND", "그 테스트를 찾을 수 없어요.")
        data = json_body()
        if "dad_note" not in data:
            raise ApiError(400, "VALIDATION", "저장할 한마디가 없어요.")
        note = require_text(data, "dad_note", "아빠 한마디", current_app.config["MAX_NOTE_LENGTH"], required=False)
        db.update_test_note(test_id, note)
        return jsonify({"ok": True, "test": test_view(db.get_test(test_id))})

    @flask_app.patch("/api/dad/tests/<int:test_id>/items/<int:item_id>")
    def dad_grade_test_item(test_id: int, item_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        test = db.get_test(test_id)
        if not test:
            raise ApiError(404, "TEST_NOT_FOUND", "그 테스트를 찾을 수 없어요.")
        if test["status"] != "in_progress":
            raise ApiError(409, "TEST_COMPLETED", "이미 마친 테스트예요.")
        data = json_body()
        result = data.get("result")
        if result not in ("pass", "retry", None):
            raise ApiError(400, "VALIDATION", "채점 값은 pass 또는 retry여야 해요.")
        if not db.grade_test_item(test_id, item_id, result):
            raise ApiError(404, "ITEM_NOT_FOUND", "그 문제를 찾을 수 없어요.")
        return jsonify({"ok": True, "test": test_view(db.get_test(test_id))})

    @flask_app.post("/api/dad/tests/<int:test_id>/finish")
    def dad_finish_test(test_id: int):
        auth, err = require_dad()
        if err:
            return err
        db = get_db()
        test = db.get_test(test_id)
        if not test:
            raise ApiError(404, "TEST_NOT_FOUND", "그 테스트를 찾을 수 없어요.")
        data = json_body()
        note = None
        if "dad_note" in data:
            note = require_text(data, "dad_note", "아빠 한마디", current_app.config["MAX_NOTE_LENGTH"], required=False)
        updated = db.finish_test(test_id, note)
        return jsonify({"ok": True, "test": test_view(updated)})

    @flask_app.delete("/api/dad/tests/<int:test_id>")
    def dad_delete_test(test_id: int):
        auth, err = require_dad()
        if err:
            return err
        if not get_db().delete_test(test_id):
            raise ApiError(404, "TEST_NOT_FOUND", "그 테스트를 찾을 수 없어요.")
        return jsonify({"ok": True})

    # -- JSON error handlers ----------------------------------------------

    @flask_app.errorhandler(404)
    def not_found(_error):
        if request.path.startswith("/api/"):
            return error_response(404, "NOT_FOUND", "요청한 곳을 찾을 수 없어요.")
        return render_template("index.html"), 404

    @flask_app.errorhandler(405)
    def method_not_allowed(_error):
        if request.path.startswith("/api/"):
            return error_response(405, "METHOD_NOT_ALLOWED", "허용되지 않는 요청 방식이에요.")
        return "Method not allowed", 405

    @flask_app.errorhandler(413)
    def too_large(_error):
        return error_response(413, "TOO_LARGE", "보낸 내용이 너무 커요.")

    @flask_app.errorhandler(500)
    def server_error(_error):
        if request.path.startswith("/api/"):
            return error_response(500, "SERVER_ERROR", "서버에 문제가 생겼어요. 다시 시도해 주세요.")
        return "Something went wrong", 500


# ---------------------------------------------------------------------------
# WSGI entry point
# ---------------------------------------------------------------------------

app = create_app()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    port = int(os.environ.get("PORT", "5000"))
    debug = _env_bool("FLASK_DEBUG", False)
    app.run(host="0.0.0.0", port=port, debug=debug, use_reloader=False)
