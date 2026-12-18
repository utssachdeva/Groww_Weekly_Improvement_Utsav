from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture()
def sample_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    runs_dir = tmp_path / "runs" / "2026-W51"
    cleaned_dir = tmp_path / "cleaned"
    runs_dir.mkdir(parents=True)
    cleaned_dir.mkdir(parents=True)

    reviews = [
        {
            "review_id": "r1",
            "package_id": "com.nextbillion.groww",
            "rating": 1,
            "title": "Bad support",
            "text": "Customer care gave no response to my ticket for days.",
            "submitted_at": "2026-12-15T10:00:00Z",
            "locale": "en_IN",
            "source": "play_public_export",
        },
        {
            "review_id": "r2",
            "package_id": "com.nextbillion.groww",
            "rating": 2,
            "title": "Ticket stuck",
            "text": "Raised a support ticket and issue not solved yet.",
            "submitted_at": "2026-12-08T10:00:00Z",
            "locale": "en_IN",
            "source": "play_public_export",
        },
        {
            "review_id": "r3",
            "package_id": "com.nextbillion.groww",
            "rating": 5,
            "title": "Great SIP",
            "text": "Mutual fund SIP and IPO flow works smoothly for me.",
            "submitted_at": "2026-12-01T10:00:00Z",
            "locale": "en_IN",
            "source": "play_public_export",
        },
    ]
    (cleaned_dir / "2026-W51.json").write_text(json.dumps(reviews), encoding="utf-8")

    themes = {
        "week_id": "2026-W51",
        "themes": [
            {
                "theme_id": "support_resolution",
                "label": "Support & resolution failures",
                "review_ids": ["r1", "r2"],
                "count": 2,
                "avg_rating": 1.5,
                "severity_score": 7.0,
            },
            {
                "theme_id": "investing_ux",
                "label": "Investing UX (SIP, portfolio, KYC, payouts)",
                "review_ids": ["r3"],
                "count": 1,
                "avg_rating": 5.0,
                "severity_score": 0.0,
            },
        ],
    }
    (runs_dir / "themes.json").write_text(json.dumps(themes), encoding="utf-8")

    pulse = {
        "week_id": "2026-W51",
        "title": "Groww Weekly Review Pulse — 2026-W51",
        "headline": "Support tickets led negative sentiment this week.",
        "compose_mode": "llm",
        "top_themes": [],
        "quotes": [],
        "actions": [],
        "word_count": 120,
        "doc_url": None,
    }
    (runs_dir / "pulse.json").write_text(json.dumps(pulse), encoding="utf-8")

    manifest = {
        "week_id": "2026-W51",
        "doc_url": "https://docs.google.com/document/d/abc/edit",
        "email_sent_at": "2026-12-18T11:39:43Z",
    }
    (runs_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


def test_health() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_list_and_detail_weeks(sample_data_dir: Path) -> None:
    client = TestClient(app)

    res = client.get("/api/weeks")
    assert res.status_code == 200
    weeks = res.json()["weeks"]
    assert len(weeks) == 1
    assert weeks[0]["week_id"] == "2026-W51"
    assert weeks[0]["total_reviews"] == 3
    assert weeks[0]["doc_url"] == "https://docs.google.com/document/d/abc/edit"

    detail = client.get("/api/weeks/2026-W51")
    assert detail.status_code == 200
    body = detail.json()
    assert body["week_id"] == "2026-W51"
    assert body["window"]["total_reviews"] == 3
    assert len(body["themes"]) == 2
    assert "review_ids" not in body["themes"][0]

    missing = client.get("/api/weeks/2099-W01")
    assert missing.status_code == 404


def test_theme_trends_last_x_weeks(sample_data_dir: Path) -> None:
    client = TestClient(app)

    res = client.get("/api/analytics/themes?weeks=2")
    assert res.status_code == 200
    body = res.json()
    assert body["requested_weeks"] == 2
    assert body["available_weeks"] == 3
    assert len(body["weeks"]) == 2
    support_series = next(s for s in body["series"] if s["theme_id"] == "support_resolution")
    assert support_series["total_count"] == 2
    assert support_series["counts"] == [1, 1]


def test_theme_drilldown_subtopics_and_filters(sample_data_dir: Path) -> None:
    client = TestClient(app)

    res = client.get("/api/weeks/2026-W51/themes/support_resolution")
    assert res.status_code == 200
    body = res.json()
    assert body["theme"]["theme_id"] == "support_resolution"
    assert body["rating_distribution"]["1"] == 1
    assert body["rating_distribution"]["2"] == 1
    phrases = {s["phrase"]: s["count"] for s in body["subtopics"]}
    assert phrases["ticket"] == 2
    assert phrases["customer care"] == 1
    assert body["reviews"]["total"] == 2

    # Filter by subtopic
    sub_res = client.get("/api/weeks/2026-W51/themes/support_resolution?subtopic=customer%20care")
    assert sub_res.status_code == 200
    assert sub_res.json()["reviews"]["total"] == 1
    assert sub_res.json()["reviews"]["items"][0]["review_id"] == "r1"

    # Filter by rating
    r_res = client.get("/api/weeks/2026-W51/themes/support_resolution?rating=2")
    assert r_res.status_code == 200
    assert r_res.json()["reviews"]["total"] == 1
    assert r_res.json()["reviews"]["items"][0]["review_id"] == "r2"

    # Unknown theme -> 404
    not_found = client.get("/api/weeks/2026-W51/themes/nonexistent")
    assert not_found.status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/api/weeks/..%5Cruns%5C2026-W51",
        "/api/weeks/..",
        "/api/weeks/2026-W51%00",
        "/api/weeks/" + "A" * 300,
        "/api/weeks/..%5C..%5Cruns%5C2026-W51/themes/support_resolution",
        "/api/weeks/2026-W51/themes/..%5C..%5Cx",
        "/api/weeks/2026-W51/themes/Support-Resolution",
    ],
)
def test_malformed_ids_are_404_not_traversal(sample_data_dir: Path, path: str) -> None:
    client = TestClient(app)
    res = client.get(path)
    assert res.status_code == 404
    assert len(res.json()["detail"]) < 200


@pytest.mark.parametrize(
    "path",
    [
        "/api/weeks/2026-W51?weeks=garbage",
        "/api/weeks/2026-W51?weeks=2026-W99",
        "/api/analytics/themes?selected_weeks=2026-W5",
        "/api/weeks/2026-W51/themes/support_resolution?weeks=x",
        "/api/analytics/themes?selected_weeks=" + ",".join(f"{y}-W{i:02d}" for y in (2025, 2026) for i in range(1, 53)),
        "/api/weeks/2026-W51/themes/support_resolution?subtopic=" + "z" * 101,
        "/api/weeks/2026-W51/themes/support_resolution?page=10001",
    ],
)
def test_malformed_filters_are_422(sample_data_dir: Path, path: str) -> None:
    client = TestClient(app)
    assert client.get(path).status_code == 422


def test_week_filter_ignores_weeks_outside_window(sample_data_dir: Path) -> None:
    client = TestClient(app)
    body = client.get("/api/weeks/2026-W51?weeks=2026-W51,2025-W01").json()
    assert body["selected_iso_weeks"] == ["2026-W51"]
    assert body["window"]["total_reviews"] == 1
    assert "2026-W51" in body["pulse"]["headline"]


def test_subset_quotes_are_truncated_on_word_boundary(sample_data_dir: Path) -> None:
    cleaned = sample_data_dir / "cleaned" / "2026-W51.json"
    reviews = json.loads(cleaned.read_text(encoding="utf-8"))
    reviews[0]["text"] = "Customer care ignored my ticket " + "again and again " * 30
    cleaned.write_text(json.dumps(reviews), encoding="utf-8")

    client = TestClient(app)
    quotes = client.get("/api/weeks/2026-W51?weeks=2026-W51").json()["pulse"]["quotes"]
    assert quotes and quotes[0]["text"].endswith("…")
    assert len(quotes[0]["text"]) <= 221


def test_corrupt_artifacts_degrade_gracefully(sample_data_dir: Path) -> None:
    bad_run = sample_data_dir / "runs" / "2026-W52"
    bad_run.mkdir()
    (bad_run / "pulse.json").write_text("{not json", encoding="utf-8")
    (bad_run / "themes.json").write_text("[]", encoding="utf-8")
    (sample_data_dir / "runs" / "notaweek").mkdir()
    (sample_data_dir / "cleaned" / "2026-W52.json").write_text("{oops", encoding="utf-8")

    client = TestClient(app, raise_server_exceptions=False)
    weeks = client.get("/api/weeks").json()["weeks"]
    assert [w["week_id"] for w in weeks] == ["2026-W51"]

    assert client.get("/api/analytics/themes").status_code == 200

    broken = client.get("/api/weeks/2026-W52")
    assert broken.status_code == 500
    assert "unreadable" in broken.json()["detail"]
    assert "{not json" not in broken.text

    drill = client.get("/api/weeks/2026-W52/themes/support_resolution")
    assert drill.status_code == 404


def test_malformed_review_fields_do_not_crash(sample_data_dir: Path) -> None:
    cleaned = sample_data_dir / "cleaned" / "2026-W51.json"
    reviews = json.loads(cleaned.read_text(encoding="utf-8"))
    reviews[1]["rating"] = "two"
    reviews[2]["submitted_at"] = None
    reviews.append("not-a-dict")
    cleaned.write_text(json.dumps(reviews), encoding="utf-8")

    client = TestClient(app)
    assert client.get("/api/weeks").status_code == 200
    assert client.get("/api/weeks/2026-W51").status_code == 200
    assert client.get("/api/weeks/2026-W51?weeks=2026-W51").status_code == 200
    assert client.get("/api/analytics/themes").status_code == 200
    drill = client.get("/api/weeks/2026-W51/themes/support_resolution")
    assert drill.status_code == 200
    assert drill.json()["reviews"]["total"] == 1


def test_delivery_hides_recipient_and_unsafe_links(sample_data_dir: Path) -> None:
    manifest_path = sample_data_dir / "runs" / "2026-W51" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["doc_url"] = "javascript:alert(1)"
    manifest["email_to"] = ["me@example.com"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    client = TestClient(app)
    body = client.get("/api/weeks/2026-W51").json()
    assert body["delivery"]["doc_url"] is None
    assert "email_to" not in body["delivery"]
    assert "me@example.com" not in json.dumps(body)
    assert client.get("/api/weeks").json()["weeks"][0]["doc_url"] is None


def test_security_headers_and_cors(sample_data_dir: Path) -> None:
    client = TestClient(app)
    res = client.get("/api/weeks", headers={"Origin": "http://localhost:5173"})
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in res.headers

    evil = client.get("/api/weeks", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
