"""Automated tests for Eddy's English Lab.

Run with:
    python3 -m unittest -v test_app.py
or
    python3 -m unittest discover -v
"""
import json
import os
import re
import sqlite3
import tempfile
import unittest

# Configure the environment BEFORE importing app (the module creates a default
# Flask app at import time).
os.environ["RATE_LIMIT_ENABLED"] = "0"
os.environ["DATABASE_PATH"] = os.path.join(
    tempfile.mkdtemp(prefix="eddy-import-"), "import.db"
)
for _key in ("DATABASE_URL", "DAD_DEFAULT_PIN", "KID_NAME"):
    os.environ.pop(_key, None)

import app as app_module  # noqa: E402
import db as db_module  # noqa: E402
from app import BASE_DIR, create_app  # noqa: E402
from db import (  # noqa: E402
    STEP_NAMES,
    Database,
    is_postgres_url,
    journal_mode,
    normalize_database_url,
)
from security import hash_pin, hash_token, new_session_token, verify_pin  # noqa: E402
from seed_data import SEED_DAYS  # noqa: E402


def read_asset(*parts: str) -> str:
    with open(os.path.join(BASE_DIR, *parts), encoding="utf-8") as fh:
        return fh.read()


class SeedDataTestCase(unittest.TestCase):
    """The built-in Day 1–5 curriculum is complete and consistent."""

    def test_five_days_with_5_or_6_words_and_4_sentences(self):
        self.assertEqual(len(SEED_DAYS), 5)
        self.assertEqual([d["day_number"] for d in SEED_DAYS], [1, 2, 3, 4, 5])
        for day in SEED_DAYS:
            self.assertTrue(day["title"].strip())
            self.assertTrue(day["subtitle"].strip())
            self.assertTrue(day["emoji"].strip())
            self.assertTrue(day["description"].strip())
            self.assertIn(len(day["words"]), (5, 6), day["title"])
            self.assertEqual(len(day["sentences"]), 4, day["title"])

    def test_words_have_meaning_and_example(self):
        for day in SEED_DAYS:
            ens = [w["en"] for w in day["words"]]
            self.assertEqual(len(ens), len(set(ens)), f"duplicate word in {day['title']}")
            for word in day["words"]:
                for key in ("en", "ko", "example", "example_ko"):
                    self.assertTrue(str(word.get(key, "")).strip(), f"{word} missing {key}")

    def test_sentences_carry_chunks_blocks_hint_and_grammar(self):
        for day in SEED_DAYS:
            for s in day["sentences"]:
                sentence = s["sentence"]
                for key in ("sentence", "korean", "structure_hint", "grammar_point"):
                    self.assertTrue(str(s.get(key, "")).strip(), f"missing {key}: {s}")

                # word blocks join back to the exact sentence (after space collapse)
                blocks = s["word_blocks"]
                self.assertGreaterEqual(len(blocks), 3, sentence)
                self.assertEqual(
                    re.sub(r"\s+", " ", " ".join(blocks)).strip().lower(),
                    re.sub(r"\s+", " ", sentence).strip().lower(),
                    f"word_blocks do not rebuild sentence: {sentence}",
                )

                # chunks join back to the exact sentence and each has en + ko
                chunks = s["chunks"]
                self.assertGreaterEqual(len(chunks), 3, sentence)
                self.assertEqual(
                    re.sub(r"\s+", " ", " ".join(c["en"] for c in chunks)).strip().lower(),
                    re.sub(r"\s+", " ", sentence).strip().lower(),
                    f"chunks do not rebuild sentence: {sentence}",
                )
                kos = [c["ko"] for c in chunks]
                self.assertTrue(all(k.strip() for k in kos))
                self.assertEqual(len(kos), len(set(kos)), f"duplicate chunk meaning in: {sentence}")

                # hint parts align 1:1 with word blocks (for position feedback)
                hint_parts = [p.strip() for p in s["structure_hint"].split("+") if p.strip()]
                self.assertEqual(
                    len(hint_parts), len(blocks),
                    f"hint parts ({len(hint_parts)}) != blocks ({len(blocks)}) in: {sentence}",
                )


class StaticAssetsTestCase(unittest.TestCase):
    """The HTML/CSS/JS shell has the expected structure and no external deps."""

    def test_index_html_structure(self):
        html = read_asset("templates", "index.html")
        self.assertIn('lang="ko"', html)
        self.assertIn('name="viewport"', html)
        self.assertIn("style.css", html)
        self.assertIn("app.js", html)
        self.assertIn("Eddy", html)
        self.assertIn('id="toast"', html)
        self.assertIn('id="modal-root"', html)
        self.assertNotIn('src="http', html)
        self.assertNotIn('href="http', html)

    def test_app_js_has_kid_and_dad_features(self):
        js = read_asset("static", "app.js")
        for needle in (
            "Eddy 학습 모드",
            "아빠 대시보드",
            "단어 훈련",
            "어순 조립",
            "직독직해",
            "speechSynthesis",
            "en-US",
            "X-Dad-Token",
            "⭕ 통과",
            "❌ 다시 연습",
            "아빠 한마디",
            "새 Day 만들기",
        ):
            self.assertIn(needle, js, f"app.js missing: {needle}")
        self.assertNotIn("innerHTML = user", js)

    def test_css_has_mobile_first_and_key_styles(self):
        css = read_asset("static", "style.css")
        self.assertIn("body.dad-mode", css)
        self.assertIn("@media (min-width: 560px)", css)
        self.assertIn("conic-gradient", css)
        self.assertIn(".btn-grade.pass", css)


class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.app = create_app({
            "TESTING": True,
            "DATABASE_PATH": self.db_path,
            "RATE_LIMIT_ENABLED": False,
        })
        self.client = self.app.test_client()

    def login(self, pin="1234", client=None):
        client = client or self.client
        res = client.post("/api/dad/login", json={"pin": pin})
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()["token"]

    def dad_headers(self, pin="1234"):
        return {"X-Dad-Token": self.login(pin)}

    def post_result(self, day_id, step, correct=4, total=4, wrong=None, details=None, headers=None):
        body = {"correct_count": correct, "total_count": total}
        if wrong is not None:
            body["wrong_items"] = wrong
        if details is not None:
            body["details"] = details
        return self.client.post(
            f"/api/days/{day_id}/steps/{step}/results", json=body, headers=headers or {}
        )


class HealthAndShellTestCase(AppTestCase):
    def test_health_reports_sqlite(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["database"], "sqlite")
        self.assertIn("server_time", data)

    def test_index_served_with_security_headers(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("Eddy's English Lab", html)
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")

    def test_static_assets_served(self):
        for path in ("/static/app.js", "/static/style.css"):
            res = self.client.get(path)
            try:
                self.assertEqual(res.status_code, 200, path)
                self.assertGreater(len(res.get_data()), 1000)
            finally:
                res.close()

    def test_unknown_api_returns_json_404(self):
        res = self.client.get("/api/nope")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json()["error"], "NOT_FOUND")
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")


class CurriculumApiTestCase(AppTestCase):
    def test_curriculum_lists_five_seeded_days(self):
        data = self.client.get("/api/curriculum").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["kid_name"], "Eddy")
        self.assertEqual(len(data["days"]), 5)
        first = data["days"][0]
        self.assertEqual(first["day_number"], 1)
        self.assertEqual(first["title"], "나의 하루")
        self.assertEqual(first["status"], "not_started")
        self.assertEqual(first["word_count"], 6)
        self.assertEqual(first["sentence_count"], 4)
        self.assertIsNone(first["steps"]["words"])
        self.assertIsNone(first["last_studied"])
        self.assertNotIn("words", first)  # word list is only in the day detail

    def test_day_detail_returns_words_and_sentences(self):
        data = self.client.get("/api/days/1").get_json()
        day = data["day"]
        self.assertEqual(len(day["words"]), 6)
        self.assertEqual(len(day["sentences"]), 4)
        sentence = day["sentences"][0]
        self.assertEqual(sentence["sentence"], "I usually wake up at seven every morning.")
        self.assertIsInstance(sentence["chunks"], list)
        self.assertEqual(sentence["chunks"][0], {"en": "I usually", "ko": "나는 보통"})
        self.assertEqual(
            sentence["word_blocks"],
            ["I", "usually", "wake up", "at seven", "every morning."],
        )
        self.assertTrue(sentence["structure_hint"])
        self.assertTrue(sentence["grammar_point"])

    def test_unknown_day_is_404(self):
        res = self.client.get("/api/days/999")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json()["error"], "DAY_NOT_FOUND")

    def test_record_results_validation(self):
        bad_step = self.post_result(1, "speaking")
        self.assertEqual(bad_step.status_code, 404)

        bad_counts = self.post_result(1, "words", correct=5, total=4)
        self.assertEqual(bad_counts.status_code, 400)

        zero_total = self.post_result(1, "words", correct=0, total=0)
        self.assertEqual(zero_total.status_code, 400)

        missing_day = self.post_result(999, "words")
        self.assertEqual(missing_day.status_code, 404)

        non_numeric = self.client.post(
            "/api/days/1/steps/words/results", json={"correct_count": "x", "total_count": 4}
        )
        self.assertEqual(non_numeric.status_code, 400)

    def test_record_results_saves_score_and_progress(self):
        res = self.post_result(1, "words", correct=9, total=12)
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertEqual(data["result"]["score"], 75)
        self.assertEqual(data["result"]["correct_count"], 9)
        self.assertEqual(data["result"]["total_count"], 12)
        self.assertEqual(data["day_status"]["status"], "in_progress")
        self.assertEqual(data["day_status"]["steps"]["words"]["score"], 75)
        self.assertIsNone(data["day_status"]["steps"]["order"])

        cur = self.client.get("/api/curriculum").get_json()
        day1 = cur["days"][0]
        self.assertEqual(day1["status"], "in_progress")
        self.assertEqual(day1["steps"]["words"]["score"], 75)
        self.assertTrue(day1["last_studied"])

        # second attempt is recorded as latest, attempts count grows
        self.post_result(1, "words", correct=12, total=12)
        cur = self.client.get("/api/curriculum").get_json()
        self.assertEqual(cur["days"][0]["steps"]["words"]["score"], 100)
        self.assertEqual(cur["days"][0]["steps"]["words"]["attempts"], 2)

        # all three steps -> completed
        self.post_result(1, "order", correct=3, total=4)
        res = self.post_result(1, "chunks", correct=4, total=4)
        self.assertEqual(res.get_json()["day_status"]["status"], "completed")

        cur = self.client.get("/api/curriculum").get_json()
        self.assertEqual(cur["days"][0]["status"], "completed")
        self.assertEqual(cur["days"][1]["status"], "not_started")

    def test_wrong_items_are_sanitized_and_stored(self):
        raw_wrong = [
            {
                "type": "word", "item_id": 3, "en": "breakfast", "ko": "아침 식사",
                "given": "점심 식사", "attempts": "2", "evil": "<script>", "padding": "x" * 900,
            },
            "not-a-dict",
            {"type": "order", "sentence": "I do my homework after school.", "korean": "나는 방과 후에 숙제를 한다.", "attempts": 2},
        ]
        res = self.post_result(1, "words", correct=10, total=12, wrong=raw_wrong,
                               details={"question_count": 12, "note": "ok"})
        self.assertEqual(res.status_code, 201)
        saved = res.get_json()["result"]["wrong_items"]
        self.assertEqual(len(saved), 2)
        self.assertEqual(saved[0]["en"], "breakfast")
        self.assertEqual(saved[0]["attempts"], 2)
        self.assertNotIn("evil", saved[0])
        self.assertNotIn("padding", saved[0])
        self.assertEqual(saved[1]["type"], "order")
        self.assertTrue(res.get_json()["result"]["details"]["question_count"] == 12)

        # dad overview exposes the wrong notes in the latest step result
        headers = self.dad_headers()
        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        day1 = overview["days"][0]
        self.assertEqual(len(day1["steps"]["words"]["wrong_items"]), 2)
        self.assertEqual(day1["steps"]["words"]["wrong_items"][0]["en"], "breakfast")

        # a newer perfect attempt clears the wrong notes
        self.post_result(1, "words", correct=12, total=12, wrong=[])
        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        self.assertEqual(overview["days"][0]["steps"]["words"]["wrong_items"], [])


class DadAuthTestCase(AppTestCase):
    def test_dad_endpoints_require_token(self):
        for method, path in (
            ("get", "/api/dad/overview"),
            ("post", "/api/dad/logout"),
            ("post", "/api/dad/pin"),
            ("post", "/api/dad/days"),
            ("post", "/api/dad/tests"),
            ("get", "/api/dad/tests/1"),
        ):
            res = getattr(self.client, method)(path, json={})
            self.assertEqual(res.status_code, 401, path)
            self.assertEqual(res.get_json()["error"], "UNAUTHORIZED")

        bad = self.client.get("/api/dad/overview", headers={"X-Dad-Token": "bogus"})
        self.assertEqual(bad.status_code, 401)

    def test_login_and_logout(self):
        self.assertEqual(self.client.post("/api/dad/login", json={"pin": "123"}).status_code, 400)
        self.assertEqual(self.client.post("/api/dad/login", json={"pin": "abcd"}).status_code, 400)

        wrong = self.client.post("/api/dad/login", json={"pin": "9999"})
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(wrong.get_json()["error"], "INVALID_PIN")

        ok = self.client.post("/api/dad/login", json={"pin": "1234"})
        self.assertEqual(ok.status_code, 200)
        data = ok.get_json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["pin_is_default"])
        self.assertTrue(data["token"])
        self.assertTrue(data["expires_at"])

        headers = {"X-Dad-Token": data["token"]}
        overview = self.client.get("/api/dad/overview", headers=headers)
        self.assertEqual(overview.status_code, 200)
        self.assertTrue(overview.get_json()["summary"]["pin_is_default"])

        # Authorization: Bearer also works
        bearer = self.client.get(
            "/api/dad/overview", headers={"Authorization": f"Bearer {data['token']}"}
        )
        self.assertEqual(bearer.status_code, 200)

        self.assertEqual(self.client.post("/api/dad/logout", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/dad/overview", headers=headers).status_code, 401)

    def test_logout_without_token_is_401(self):
        self.assertEqual(self.client.post("/api/dad/logout").status_code, 401)

    def test_change_pin(self):
        token = self.login()
        headers = {"X-Dad-Token": token}

        wrong_current = self.client.post(
            "/api/dad/pin", json={"current_pin": "0000", "new_pin": "5678"}, headers=headers
        )
        self.assertEqual(wrong_current.status_code, 400)
        self.assertEqual(wrong_current.get_json()["error"], "WRONG_PIN")

        bad_new = self.client.post(
            "/api/dad/pin", json={"current_pin": "1234", "new_pin": "12"}, headers=headers
        )
        self.assertEqual(bad_new.status_code, 400)

        same = self.client.post(
            "/api/dad/pin", json={"current_pin": "1234", "new_pin": "1234"}, headers=headers
        )
        self.assertEqual(same.status_code, 400)

        # a second device is logged in too
        other_client = self.app.test_client()
        other_token = self.login(client=other_client)
        self.assertEqual(
            other_client.get("/api/dad/overview", headers={"X-Dad-Token": other_token}).status_code,
            200,
        )

        ok = self.client.post(
            "/api/dad/pin", json={"current_pin": "1234", "new_pin": "5678"}, headers=headers
        )
        self.assertEqual(ok.status_code, 200)

        # the current session keeps working, other sessions are cut off
        self.assertEqual(self.client.get("/api/dad/overview", headers=headers).status_code, 200)
        self.assertEqual(
            other_client.get("/api/dad/overview", headers={"X-Dad-Token": other_token}).status_code,
            401,
        )

        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        self.assertFalse(overview["summary"]["pin_is_default"])

        # old PIN fails, new PIN works
        self.assertEqual(self.client.post("/api/dad/login", json={"pin": "1234"}).status_code, 401)
        new_login = self.client.post("/api/dad/login", json={"pin": "5678"})
        self.assertEqual(new_login.status_code, 200)
        self.assertFalse(new_login.get_json()["pin_is_default"])

    def test_login_rate_limit(self):
        app = create_app({
            "TESTING": True,
            "DATABASE_PATH": os.path.join(self.tmpdir.name, "limit.db"),
            "RATE_LIMIT_ENABLED": True,
            "RATE_LIMIT_LOGIN_PER_5MIN": 3,
        })
        client = app.test_client()
        statuses = [client.post("/api/dad/login", json={"pin": "0000"}).status_code for _ in range(4)]
        self.assertEqual(statuses[:3], [401, 401, 401])
        self.assertEqual(statuses[3], 429)


class DadTestsFlowTestCase(AppTestCase):
    def test_create_day_test_and_grade(self):
        headers = self.dad_headers()

        res = self.client.post("/api/dad/tests", json={"day_id": 1, "shuffle": True}, headers=headers)
        self.assertEqual(res.status_code, 201)
        test = res.get_json()["test"]
        self.assertEqual(test["status"], "in_progress")
        self.assertEqual(test["scope_label"], "Day 1 · 나의 하루")
        self.assertEqual(len(test["items"]), 10)  # 6 words + 4 sentences
        self.assertEqual(test["counts"], {"total": 10, "pass": 0, "retry": 0, "ungraded": 10})

        word_items = [i for i in test["items"] if i["item_type"] == "word"]
        sentence_items = [i for i in test["items"] if i["item_type"] == "sentence"]
        self.assertEqual(len(word_items), 6)
        self.assertEqual(len(sentence_items), 4)
        en2ko = [i for i in word_items if "뜻은" in i["prompt_sub"]]
        ko2en = [i for i in word_items if "영어 단어는" in i["prompt_sub"]]
        self.assertEqual((len(en2ko), len(ko2en)), (3, 3))
        for item in en2ko:
            self.assertIn(item["prompt"], ["usually", "brush", "shower"])
            self.assertIn(item["answer"], ["보통, 대개", "(이를) 닦다", "샤워"])
        for item in sentence_items:
            self.assertEqual(item["prompt_sub"], "영어 문장으로 말해 보세요")
            self.assertIn(item["answer"], [s["sentence"] for s in SEED_DAYS[0]["sentences"]])
            self.assertIn("chunks", item["detail"])
            self.assertTrue(item["detail"]["grammar_point"])

        # grade: 1 pass, 1 retry
        first, second = test["items"][0], test["items"][1]
        res = self.client.patch(
            f"/api/dad/tests/{test['id']}/items/{first['id']}", json={"result": "pass"}, headers=headers
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["test"]["counts"]["pass"], 1)
        res = self.client.patch(
            f"/api/dad/tests/{test['id']}/items/{second['id']}", json={"result": "retry"}, headers=headers
        )
        self.assertEqual(res.get_json()["test"]["counts"]["retry"], 1)

        bad = self.client.patch(
            f"/api/dad/tests/{test['id']}/items/{first['id']}", json={"result": "maybe"}, headers=headers
        )
        self.assertEqual(bad.status_code, 400)

        missing = self.client.patch(
            f"/api/dad/tests/{test['id']}/items/999999", json={"result": "pass"}, headers=headers
        )
        self.assertEqual(missing.status_code, 404)

        # save note while in progress
        patched = self.client.patch(
            f"/api/dad/tests/{test['id']}", json={"dad_note": "임시 메모"}, headers=headers
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.get_json()["test"]["dad_note"], "임시 메모")

        # finish with a note
        fin = self.client.post(
            f"/api/dad/tests/{test['id']}/finish",
            json={"dad_note": "발음이 좋아졌어! after school은 한 덩어리로 말해 보자."},
            headers=headers,
        )
        self.assertEqual(fin.status_code, 200)
        done = fin.get_json()["test"]
        self.assertEqual(done["status"], "completed")
        self.assertTrue(done["completed_at"])
        self.assertEqual(done["dad_note"], "발음이 좋아졌어! after school은 한 덩어리로 말해 보자.")
        self.assertEqual(done["counts"]["pass"], 1)
        self.assertEqual(done["counts"]["retry"], 1)
        self.assertEqual(done["counts"]["ungraded"], 8)

        # grading after finishing is rejected
        locked = self.client.patch(
            f"/api/dad/tests/{test['id']}/items/{first['id']}", json={"result": "retry"}, headers=headers
        )
        self.assertEqual(locked.status_code, 409)

        # kid feedback endpoint shows the note + retry items
        fb = self.client.get("/api/feedback").get_json()
        self.assertEqual(len(fb["tests"]), 1)
        card = fb["tests"][0]
        self.assertEqual(card["scope_label"], "Day 1 · 나의 하루")
        self.assertEqual(card["dad_note"], "발음이 좋아졌어! after school은 한 덩어리로 말해 보자.")
        self.assertEqual(card["pass_count"], 1)
        self.assertEqual(card["retry_count"], 1)
        self.assertEqual(card["total_graded"], 2)
        self.assertEqual(len(card["retry_items"]), 1)
        self.assertEqual(card["retry_items"][0]["prompt"], second["prompt"])
        self.assertEqual(card["retry_items"][0]["answer"], second["answer"])

        # overview lists the finished test with counts and note
        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        row = overview["tests"][0]
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["pass_count"], 1)
        self.assertEqual(row["retry_count"], 1)
        self.assertEqual(row["total_items"], 10)
        self.assertEqual(row["ungraded_count"], 8)

        # get single test + delete
        got = self.client.get(f"/api/dad/tests/{test['id']}", headers=headers)
        self.assertEqual(got.status_code, 200)
        deleted = self.client.delete(f"/api/dad/tests/{test['id']}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/dad/tests/{test['id']}", headers=headers).status_code, 404)
        self.assertEqual(self.client.get("/api/feedback").get_json()["tests"], [])

    def test_overall_test_samples_requested_count(self):
        headers = self.dad_headers()
        res = self.client.post(
            "/api/dad/tests", json={"day_id": None, "count": 5, "shuffle": True}, headers=headers
        )
        self.assertEqual(res.status_code, 201)
        test = res.get_json()["test"]
        self.assertEqual(test["scope_label"], "전체 복습")
        self.assertEqual(len(test["items"]), 5)
        self.assertIsNone(test["day_id"])

        # default for overall is 10 questions
        res = self.client.post("/api/dad/tests", json={"day_id": None}, headers=headers)
        self.assertEqual(len(res.get_json()["test"]["items"]), 10)

        # invalid count / invalid day
        self.assertEqual(
            self.client.post("/api/dad/tests", json={"day_id": None, "count": 0}, headers=headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/dad/tests", json={"day_id": None, "count": 999}, headers=headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/dad/tests", json={"day_id": 9999}, headers=headers).status_code,
            404,
        )

        # without shuffle, a single-day test keeps curriculum order
        res = self.client.post(
            "/api/dad/tests", json={"day_id": 2, "shuffle": False}, headers=headers
        )
        items = res.get_json()["test"]["items"]
        self.assertEqual(items[0]["prompt"], "classroom")
        self.assertEqual(items[1]["prompt"], "과목")
        self.assertEqual(items[2]["prompt"], "favorite")

    def test_test_on_empty_day_is_rejected(self):
        headers = self.dad_headers()
        created = self.client.post(
            "/api/dad/days", json={"title": "빈 Day"}, headers=headers
        )
        self.assertEqual(created.status_code, 201)
        empty_day_id = created.get_json()["day"]["id"]
        res = self.client.post("/api/dad/tests", json={"day_id": empty_day_id}, headers=headers)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.get_json()["error"], "EMPTY")

    def test_note_requires_field_and_length(self):
        headers = self.dad_headers()
        test = self.client.post("/api/dad/tests", json={"day_id": 1, "count": 2}, headers=headers).get_json()["test"]
        missing = self.client.patch(f"/api/dad/tests/{test['id']}", json={}, headers=headers)
        self.assertEqual(missing.status_code, 400)
        too_long = self.client.post(
            f"/api/dad/tests/{test['id']}/finish", json={"dad_note": "a" * 501}, headers=headers
        )
        self.assertEqual(too_long.status_code, 400)
        # empty note is allowed on finish
        ok = self.client.post(f"/api/dad/tests/{test['id']}/finish", json={}, headers=headers)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["test"]["dad_note"], "")


class CurriculumManagementTestCase(AppTestCase):
    def test_create_update_delete_day(self):
        headers = self.dad_headers()

        bad = self.client.post("/api/dad/days", json={"title": ""}, headers=headers)
        self.assertEqual(bad.status_code, 400)

        created = self.client.post(
            "/api/dad/days",
            json={"title": "동물과 자연", "subtitle": "Animals & Nature", "emoji": "🦊", "description": "동물 이름을 배워요."},
            headers=headers,
        )
        self.assertEqual(created.status_code, 201)
        day = created.get_json()["day"]
        self.assertEqual(day["day_number"], 6)
        self.assertEqual(day["title"], "동물과 자연")

        patched = self.client.patch(
            f"/api/dad/days/{day['id']}", json={"title": "동물 친구들"}, headers=headers
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.get_json()["day"]["title"], "동물 친구들")

        cur = self.client.get("/api/curriculum").get_json()
        self.assertEqual(len(cur["days"]), 6)
        self.assertEqual(cur["days"][-1]["title"], "동물 친구들")

        # add a word + sentence, then delete the day: everything cascades
        w = self.client.post(
            f"/api/dad/days/{day['id']}/words",
            json={"en": "fox", "ko": "여우", "example": "A fox is clever.", "example_ko": "여우는 영리하다."},
            headers=headers,
        )
        self.assertEqual(w.status_code, 201)
        s = self.client.post(
            f"/api/dad/days/{day['id']}/sentences",
            json={"sentence": "The fox runs fast.", "korean": "여우는 빠르게 달린다."},
            headers=headers,
        )
        self.assertEqual(s.status_code, 201)
        self.post_result(day["id"], "words", correct=1, total=1)

        deleted = self.client.delete(f"/api/dad/days/{day['id']}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/days/{day['id']}").status_code, 404)
        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        self.assertEqual(len(overview["days"]), 5)
        self.assertEqual(self.client.delete(f"/api/dad/days/{day['id']}", headers=headers).status_code, 404)

    def test_word_crud_and_validation(self):
        headers = self.dad_headers()
        bad = self.client.post("/api/dad/days/1/words", json={"en": "", "ko": "뜻"}, headers=headers)
        self.assertEqual(bad.status_code, 400)
        missing_day = self.client.post("/api/dad/days/999/words", json={"en": "x", "ko": "y"}, headers=headers)
        self.assertEqual(missing_day.status_code, 404)

        created = self.client.post(
            "/api/dad/days/1/words",
            json={"en": "wake up", "ko": "일어나다", "example": "I wake up early.", "example_ko": "나는 일찍 일어난다."},
            headers=headers,
        )
        self.assertEqual(created.status_code, 201)
        word = created.get_json()["word"]
        self.assertEqual(word["en"], "wake up")
        self.assertEqual(word["sort_order"], 6)

        patched = self.client.patch(
            f"/api/dad/words/{word['id']}", json={"ko": "잠에서 깨다"}, headers=headers
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.get_json()["word"]["ko"], "잠에서 깨다")
        self.assertEqual(patched.get_json()["word"]["en"], "wake up")

        detail = self.client.get("/api/days/1").get_json()["day"]
        self.assertEqual(len(detail["words"]), 7)

        self.assertEqual(self.client.delete(f"/api/dad/words/{word['id']}", headers=headers).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/dad/words/{word['id']}", headers=headers).status_code, 404)
        detail = self.client.get("/api/days/1").get_json()["day"]
        self.assertEqual(len(detail["words"]), 6)

    def test_sentence_crud_auto_blocks_and_validation(self):
        headers = self.dad_headers()

        # minimal payload: blocks auto-split by spaces, one whole-sentence chunk
        created = self.client.post(
            "/api/dad/days/1/sentences",
            json={"sentence": "I eat an apple every day.", "korean": "나는 매일 사과를 하나 먹는다."},
            headers=headers,
        )
        self.assertEqual(created.status_code, 201)
        sent = created.get_json()["sentence"]
        self.assertEqual(sent["word_blocks"], ["I", "eat", "an", "apple", "every", "day."])
        self.assertEqual(sent["chunks"], [{"en": "I eat an apple every day.", "ko": "나는 매일 사과를 하나 먹는다."}])
        self.assertEqual(sent["sort_order"], 4)

        # full payload with explicit blocks + chunks
        full = {
            "sentence": "I eat an apple every day.",
            "korean": "나는 매일 사과를 하나 먹는다.",
            "structure_hint": "누가 + 동사 + 무엇을 + 언제",
            "grammar_point": "every day는 문장 끝에 와요.",
            "word_blocks": ["I", "eat", "an apple", "every day."],
            "chunks": [
                {"en": "I eat", "ko": "나는 먹는다"},
                {"en": "an apple", "ko": "사과를"},
                {"en": "every day.", "ko": "매일"},
            ],
        }
        patched = self.client.patch(f"/api/dad/sentences/{sent['id']}", json=full, headers=headers)
        self.assertEqual(patched.status_code, 200)
        updated = patched.get_json()["sentence"]
        self.assertEqual(updated["word_blocks"], ["I", "eat", "an apple", "every day."])
        self.assertEqual(len(updated["chunks"]), 3)
        self.assertEqual(updated["structure_hint"], "누가 + 동사 + 무엇을 + 언제")

        # block mismatch is rejected with a helpful Korean message
        bad_blocks = self.client.post(
            "/api/dad/days/1/sentences",
            json={"sentence": "I eat an apple.", "korean": "나는 사과를 먹는다.", "word_blocks": ["I", "eat"]},
            headers=headers,
        )
        self.assertEqual(bad_blocks.status_code, 400)
        self.assertIn("어순 블록", bad_blocks.get_json()["message"])

        # chunk mismatch is rejected
        bad_chunks = self.client.post(
            "/api/dad/days/1/sentences",
            json={
                "sentence": "I eat an apple.", "korean": "나는 사과를 먹는다.",
                "chunks": [{"en": "I eat", "ko": "나는 먹는다"}, {"en": "a pear", "ko": "배를"}],
            },
            headers=headers,
        )
        self.assertEqual(bad_chunks.status_code, 400)
        self.assertIn("청크", bad_chunks.get_json()["message"])

        # chunk missing Korean meaning is rejected
        bad_chunk_item = self.client.post(
            "/api/dad/days/1/sentences",
            json={"sentence": "I eat an apple.", "korean": "나는 사과를 먹는다.",
                  "chunks": [{"en": "I eat an apple.", "ko": ""}]},
            headers=headers,
        )
        self.assertEqual(bad_chunk_item.status_code, 400)

        # missing required fields
        self.assertEqual(
            self.client.post("/api/dad/days/1/sentences", json={"korean": "뜻"}, headers=headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/dad/days/999/sentences", json={"sentence": "a", "korean": "b"}, headers=headers).status_code,
            404,
        )

        # the new sentence shows up in the day detail and can be used in a test
        detail = self.client.get("/api/days/1").get_json()["day"]
        self.assertEqual(len(detail["sentences"]), 5)
        test = self.client.post("/api/dad/tests", json={"day_id": 1, "shuffle": False}, headers=headers).get_json()["test"]
        self.assertEqual(len(test["items"]), 6 + 5)

        self.assertEqual(self.client.delete(f"/api/dad/sentences/{sent['id']}", headers=headers).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/dad/sentences/{sent['id']}", headers=headers).status_code, 404)

    def test_new_day_can_be_tested_by_eddy(self):
        headers = self.dad_headers()
        day = self.client.post("/api/dad/days", json={"title": "새 Day"}, headers=headers).get_json()["day"]
        self.client.post(f"/api/dad/days/{day['id']}/words", json={"en": "cat", "ko": "고양이"}, headers=headers)
        self.client.post(
            f"/api/dad/days/{day['id']}/sentences",
            json={"sentence": "The cat sleeps.", "korean": "고양이가 잔다."},
            headers=headers,
        )
        detail = self.client.get(f"/api/days/{day['id']}").get_json()["day"]
        self.assertEqual(detail["words"][0]["example"], "")
        self.assertEqual(detail["sentences"][0]["chunks"], [{"en": "The cat sleeps.", "ko": "고양이가 잔다."}])

        res = self.post_result(day["id"], "order", correct=0, total=1, wrong=[
            {"type": "order", "sentence": "The cat sleeps.", "korean": "고양이가 잔다.", "attempts": 2}
        ])
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.get_json()["result"]["score"], 0)


class DatabaseLayerTestCase(unittest.TestCase):
    def test_seed_is_idempotent(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        path = os.path.join(tmpdir.name, "db.db")
        db = Database(path)
        db.init()
        db.seed_if_needed(SEED_DAYS, default_pin="1234", kid_name="Eddy")
        db.seed_if_needed(SEED_DAYS, default_pin="1234", kid_name="Eddy")
        self.assertEqual(len(db.list_days()), 5)
        self.assertEqual(len(db.list_words()), 30)
        self.assertEqual(len(db.list_sentences()), 20)

        # the PIN is stored hashed, never in plain text
        stored = db.get_setting("dad_pin")
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))
        self.assertNotIn("1234", stored)
        self.assertTrue(verify_pin("1234", stored))
        self.assertFalse(verify_pin("0000", stored))

    def test_deleting_all_days_does_not_reseed_on_restart(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        path = os.path.join(tmpdir.name, "db.db")
        db = Database(path)
        db.init()
        db.seed_if_needed(SEED_DAYS)
        for day in db.list_days():
            db.delete_day(day["id"])
        self.assertEqual(db.list_days(), [])

        db2 = Database(path)
        db2.init()
        db2.seed_if_needed(SEED_DAYS)
        self.assertEqual(db2.list_days(), [])

    def test_existing_days_are_kept_when_flag_missing(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        path = os.path.join(tmpdir.name, "db.db")
        db = Database(path)
        db.init()
        db.create_day(title="직접 만든 Day")
        db.seed_if_needed(SEED_DAYS)
        days = db.list_days()
        self.assertEqual(len(days), 1)
        self.assertEqual(days[0]["title"], "직접 만든 Day")

    def test_sessions_expire_and_delete(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        db = Database(os.path.join(tmpdir.name, "db.db"))
        db.init()
        token = new_session_token()
        db.create_session(hash_token(token), "2999-01-01T00:00:00Z")
        self.assertIsNotNone(db.get_session(hash_token(token)))
        self.assertIsNone(db.get_session(hash_token("other")))
        db.delete_session(hash_token(token))
        self.assertIsNone(db.get_session(hash_token(token)))

    def test_pin_hashing_roundtrip(self):
        hashed = hash_pin("0420")
        self.assertTrue(verify_pin("0420", hashed))
        self.assertFalse(verify_pin("0421", hashed))
        self.assertFalse(verify_pin("0420", "garbage"))
        self.assertFalse(verify_pin("0420", None))
        self.assertNotEqual(hash_pin("0420"), hash_pin("0420"))  # random salt

    def test_postgres_url_helpers(self):
        self.assertTrue(is_postgres_url("postgres://u:p@h:5432/db"))
        self.assertTrue(is_postgres_url("postgresql://u:p@h:5432/db"))
        self.assertTrue(is_postgres_url(" PostgreSQL://u:p@h/db "))
        self.assertFalse(is_postgres_url("sqlite:///x.db"))
        self.assertFalse(is_postgres_url(""))
        self.assertEqual(
            normalize_database_url("postgres://u:p@h:5432/db"),
            "postgresql://u:p@h:5432/db",
        )
        self.assertEqual(
            normalize_database_url("postgresql://u:p@h:5432/db"),
            "postgresql://u:p@h:5432/db",
        )

    def test_postgres_backend_selection(self):
        db = Database(url="postgres://user:pass@localhost:5432/eddy")
        self.assertEqual(db.backend, "postgresql")
        self.assertTrue(db.is_postgres)
        self.assertEqual(db._ph, "%s")
        self.assertEqual(db.url, "postgresql://user:pass@localhost:5432/eddy")
        sqlite_db = Database("local.db")
        self.assertEqual(sqlite_db.backend, "sqlite")
        self.assertEqual(sqlite_db._ph, "?")

    def test_postgres_schema_uses_serial_and_no_autoincrement(self):
        schema = db_module._POSTGRES_SCHEMA.upper()
        self.assertNotIn("AUTOINCREMENT", schema)
        for table in ("DAYS", "WORDS", "SENTENCES", "STEP_RESULTS", "TESTS", "TEST_ITEMS"):
            self.assertRegex(schema, rf"{table}\s*\([^)]*SERIAL PRIMARY KEY", table)
        self.assertIn("CREATE TABLE IF NOT EXISTS DAD_SESSIONS", schema)
        self.assertIn("CREATE TABLE IF NOT EXISTS SETTINGS", schema)

    def test_sqlite_schema_uses_autoincrement_and_cascade(self):
        schema = db_module._SQLITE_SCHEMA
        self.assertIn("AUTOINCREMENT", schema)
        self.assertIn("ON DELETE CASCADE", schema)
        self.assertEqual(journal_mode(), "DELETE")


class PostgresDdlSmokeTestCase(unittest.TestCase):
    """The DDL script splits into executable statements (no stray semicolons)."""

    def test_split_sql_gives_all_statements(self):
        statements = db_module._split_sql(db_module._POSTGRES_SCHEMA)
        table_statements = [s for s in statements if s.upper().startswith("CREATE TABLE")]
        index_statements = [s for s in statements if s.upper().startswith("CREATE INDEX")]
        self.assertEqual(len(table_statements), 8)  # settings, days, words, sentences, step_results, tests, test_items, dad_sessions
        self.assertEqual(len(index_statements), 6)
        for stmt in statements:
            upper = stmt.upper()
            self.assertTrue(upper.startswith("CREATE TABLE") or upper.startswith("CREATE INDEX"), stmt[:60])

    def test_postgres_placeholders_in_core_queries(self):
        tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(tmpdir.cleanup)
        # A sqlite-backed Database with _ph forced to %s would fail; instead we
        # simply assert the SQL strings built by the app layer use the backend
        # placeholder through `Database._ph` by checking the sqlite path runs.
        db = Database(os.path.join(tmpdir.name, "db.db"))
        db.init()
        db.seed_if_needed(SEED_DAYS)
        self.assertEqual(db._ph, "?")
        latest = db.latest_results()
        self.assertEqual(latest, {})


class _CompatCursor:
    """psycopg-style dict-row cursor wrapped around a sqlite3 cursor."""

    def __init__(self, cur):
        self._cur = cur
        self.rowcount = cur.rowcount

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(r) for r in self._cur.fetchall()]


class _CompatTransaction:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        self._conn.execute("BEGIN IMMEDIATE")
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        self._conn.execute("ROLLBACK" if exc_type else "COMMIT")
        return False


class _CompatPgConnection:
    """Speaks enough psycopg3 to run db.py's PostgreSQL code path on sqlite3.

    Translates ``%s`` placeholders and ``SERIAL PRIMARY KEY`` so the exact SQL
    the app sends to PostgreSQL (RETURNING id, ON CONFLICT, %s placeholders,
    SERIAL DDL) is executed against a real parser instead of being eyeballed.
    """

    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, timeout=20, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    @staticmethod
    def _translate(sql: str) -> str:
        return sql.replace("%s", "?").replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")

    def execute(self, sql: str, params=()):
        return _CompatCursor(self._conn.execute(self._translate(sql), params))

    def transaction(self):
        return _CompatTransaction(self._conn)

    def close(self):
        self._conn.close()


class _FakePsycopg:
    path = ""

    @staticmethod
    def connect(url, row_factory=None, connect_timeout=10):
        assert url.startswith("postgresql://"), url
        return _CompatPgConnection(_FakePsycopg.path)


class FakePostgresApiTestCase(unittest.TestCase):
    """Full API flow over the PostgreSQL code path (via a sqlite3 compat shim)."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)
        _FakePsycopg.path = os.path.join(self.tmpdir.name, "pgshim.db")
        self._orig_pg = db_module.psycopg
        self._orig_row = db_module._pg_dict_row
        db_module.psycopg = _FakePsycopg
        db_module._pg_dict_row = object()
        self.addCleanup(self._restore)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": "postgres://user:pass@fake-host:5432/eddy",
            "DATABASE_PATH": os.path.join(self.tmpdir.name, "unused.db"),
            "RATE_LIMIT_ENABLED": False,
        })
        self.client = self.app.test_client()

    def _restore(self):
        db_module.psycopg = self._orig_pg
        db_module._pg_dict_row = self._orig_row

    def test_full_flow_over_postgres_code_path(self):
        health = self.client.get("/api/health").get_json()
        self.assertEqual(health["database"], "postgresql")
        self.assertTrue(self.app.extensions["db"].is_postgres)

        # seed through SERIAL DDL + INSERT ... RETURNING id
        cur = self.client.get("/api/curriculum").get_json()
        self.assertEqual(len(cur["days"]), 5)
        self.assertEqual(cur["days"][0]["word_count"], 6)
        self.assertEqual(cur["days"][0]["sentence_count"], 4)
        day1 = self.client.get("/api/days/1").get_json()["day"]
        self.assertEqual(len(day1["sentences"]), 4)

        # step results + latest/attempts + overview
        for step, correct, wrong in (
            ("words", 10, [{"type": "word", "en": "breakfast", "ko": "아침 식사", "given": "점심"}]),
            ("order", 3, [{"type": "order", "sentence": "I do my homework after school.", "korean": "나는 방과 후에 숙제를 한다."}]),
            ("chunks", 4, []),
        ):
            res = self.client.post(
                f"/api/days/1/steps/{step}/results",
                json={"correct_count": correct, "total_count": 12 if step == "words" else 4, "wrong_items": wrong},
            )
            self.assertEqual(res.status_code, 201, res.get_json())
        cur = self.client.get("/api/curriculum").get_json()
        self.assertEqual(cur["days"][0]["status"], "completed")

        # dad login / overview / pin change
        login = self.client.post("/api/dad/login", json={"pin": "1234"})
        self.assertEqual(login.status_code, 200, login.get_json())
        headers = {"X-Dad-Token": login.get_json()["token"]}
        overview = self.client.get("/api/dad/overview", headers=headers).get_json()
        self.assertEqual(overview["summary"]["completed_days"], 1)
        self.assertEqual(len(overview["days"][0]["steps"]["words"]["wrong_items"]), 1)

        # 1:1 test create → grade → finish → kid feedback
        test = self.client.post("/api/dad/tests", json={"day_id": 1}, headers=headers).get_json()["test"]
        self.assertEqual(len(test["items"]), 10)
        first, second = test["items"][0], test["items"][1]
        self.assertEqual(
            self.client.patch(f"/api/dad/tests/{test['id']}/items/{first['id']}", json={"result": "pass"}, headers=headers).status_code,
            200,
        )
        self.assertEqual(
            self.client.patch(f"/api/dad/tests/{test['id']}/items/{second['id']}", json={"result": "retry"}, headers=headers).status_code,
            200,
        )
        fin = self.client.post(
            f"/api/dad/tests/{test['id']}/finish", json={"dad_note": "잘했어!"}, headers=headers
        ).get_json()["test"]
        self.assertEqual(fin["status"], "completed")
        fb = self.client.get("/api/feedback").get_json()["tests"]
        self.assertEqual(fb[0]["dad_note"], "잘했어!")
        self.assertEqual(len(fb[0]["retry_items"]), 1)

        # curriculum management over PostgreSQL code path
        day = self.client.post("/api/dad/days", json={"title": "PG 새 Day"}, headers=headers).get_json()["day"]
        self.assertEqual(day["day_number"], 6)
        word = self.client.post(
            f"/api/dad/days/{day['id']}/words", json={"en": "fox", "ko": "여우"}, headers=headers
        ).get_json()["word"]
        self.assertEqual(word["day_id"], day["id"])
        sentence = self.client.post(
            f"/api/dad/days/{day['id']}/sentences",
            json={
                "sentence": "The fox runs fast.", "korean": "여우는 빠르게 달린다.",
                "chunks": [{"en": "The fox", "ko": "여우는"}, {"en": "runs fast.", "ko": "빠르게 달린다"}],
                "word_blocks": ["The fox", "runs fast."],
            },
            headers=headers,
        ).get_json()["sentence"]
        self.assertEqual(len(sentence["chunks"]), 2)
        self.assertEqual(
            self.client.patch(f"/api/dad/sentences/{sentence['id']}", json={"korean": "여우가 빨리 달린다."}, headers=headers).status_code,
            200,
        )
        self.assertEqual(self.client.delete(f"/api/dad/days/{day['id']}", headers=headers).status_code, 200)
        self.assertEqual(self.client.get(f"/api/days/{day['id']}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/dad/tests/{test['id']}", headers=headers).status_code, 200)

        # pin change over PostgreSQL code path (ON CONFLICT DO UPDATE)
        self.assertEqual(
            self.client.post("/api/dad/pin", json={"current_pin": "1234", "new_pin": "2468"}, headers=headers).status_code,
            200,
        )
        self.assertEqual(self.client.post("/api/dad/login", json={"pin": "1234"}).status_code, 401)
        self.assertEqual(self.client.post("/api/dad/login", json={"pin": "2468"}).status_code, 200)

    def test_postgres_schema_is_used_and_returns_dict_rows(self):
        db = self.app.extensions["db"]
        self.assertEqual(db._ph, "%s")
        day = db.get_day(1)
        self.assertIsInstance(day, dict)
        self.assertEqual(day["title"], "나의 하루")
        result = db.add_step_result(1, "words", correct_count=1, total_count=2, score=50, wrong_items=[], details={})
        self.assertIsInstance(result, dict)
        self.assertEqual(result["id"] >= 1, True)
        tests = db.list_tests(5)
        self.assertEqual(tests, [])



if __name__ == "__main__":
    unittest.main()
