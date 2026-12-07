"""About you: the questionnaire's scoring, and how lightly it nudges suggestions."""

import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
from session import Session
from tools import profile, run_tool
from tools.catalog import slot
from tools.profile import color_fit, score_undertone

COLD_PLAN = {"date": "2026-12-07", "summary": {"outdoor_clo_min": 1.2, "outdoor_clo_ideal": 1.5,
                                               "indoor_clo_min": 0.6, "indoor_clo_ideal": 0.8}}
client = TestClient(app_module.app)


@pytest.fixture
def session():
    s = Session.new("test")
    s.last_plan = COLD_PLAN
    return s


def build(session, **args):
    result = json.loads(run_tool("build_outfit", args, session))
    assert "error" not in result, result
    return result


def test_quiz_scores_warm_cool_neutral_and_unknown():
    assert score_undertone({"metal": "gold", "sun": "tan", "white": "bright_white"}) == "warm"
    assert score_undertone({"metal": "silver", "sun": "burn"}) == "cool"
    assert score_undertone({"metal": "gold", "sun": "burn"}) == "neutral"
    assert score_undertone({"metal": "gold", "sun": "not_sure", "white": "not_sure"}) == "neutral"  # one vote is not enough
    assert score_undertone({}) == "unknown"


def test_set_profile_validates_and_the_users_pick_wins_over_the_quiz(session):
    r = profile.set_profile(session, answers={"metal": "silver", "sun": "burn", "white": "bright_white", "x": "y"})
    assert r["undertone"] == "cool" and r["metal"] == "silver" and "x" not in r["answers"]
    r = profile.set_profile(session, undertone="warm", source="photo")
    assert r["undertone"] == "warm" and r["undertone_source"] == "photo"
    assert "error" in profile.set_profile(session, undertone="autumn")
    assert "error" in profile.set_profile(session, vibe="cottagecore")
    r = profile.set_profile(session, cold_sensitivity="runs_cold", size="M", budget_max=80, department="women")
    assert session.cold_sensitivity == "runs_cold" and r["shopping"] == {"size": "M", "budget_max": 80.0, "department": "women"}


def test_color_fit_is_a_small_nudge_with_plain_reasons(session):
    w = session.wardrobe
    look = [w["sweater-cream"], w["jeans-indigo"]]
    assert color_fit(look, {}) is None
    warm = color_fit(look, {"undertone": "warm"})
    assert warm["penalty"] == 0 and "suits your warm coloring" in warm["reasons"][0]
    cool = color_fit(look, {"undertone": "cool"})
    assert 0 < cool["penalty"] <= 0.3 and "warmer than your coloring" in cool["reasons"][0]
    assert not any(word in " ".join(cool["reasons"]) for word in ("wrong", "bad", "never"))


def test_undertone_picks_the_jewelry_metal_unless_a_vibe_says_otherwise(session):
    def metals(result):
        return {session.wardrobe[i["id"]].get("metal") for o in result["options"] for i in o["items"]
                if i["slot"] == "jewelry"} - {"none", None}

    profile.set_profile(session, undertone="cool")
    assert metals(build(session, occasion="dinner")) == {"silver"}
    profile.set_profile(session, undertone="warm")
    assert metals(build(session, occasion="dinner")) == {"gold"}


def test_saved_vibe_is_the_default_and_a_named_vibe_wins(session):
    profile.set_profile(session, vibe="sporty")
    r = build(session, occasion="everyday")
    assert r["vibe"]["name"] == "sporty" and r["vibe"]["from"] == "saved go-to vibe"
    assert build(session, occasion="everyday", vibe="classic")["vibe"]["name"] == "classic"
    # Someone else sharing the closet doesn't get my profile.
    assert "vibe" not in build(session, occasion="everyday", for_whom="Alex")


def test_colors_reported_on_options_and_weather_still_wins(session):
    profile.set_profile(session, undertone="warm", contrast="high")
    r = build(session, occasion="class")
    assert r["your_colors"]["undertone"] == "warm" and "soft nudge" in r["your_colors"]["note"]
    best = r["options"][0]
    assert any(i["slot"] == "outer" for i in best["items"])  # a cold day still gets a coat


def test_set_my_colors_tool_and_profile_endpoints(session, monkeypatch):
    r = json.loads(run_tool("set_my_colors", {"undertone": "cool", "go_to_vibe": "minimal"}, session))
    assert r["undertone"] == "cool" and r["vibe"] == "minimal" and "soft nudge" in r["note"]

    sid = client.get("/wardrobe").json()["session_id"]
    res = client.post("/profile", json={"session_id": sid, "answers": {"metal": "gold", "sun": "tan"}, "contrast": "low",
                                        "vibe": "boho", "cold_sensitivity": "runs_warm"})
    assert res.status_code == 200 and res.json()["undertone"] == "warm"
    data = client.get(f"/wardrobe?session_id={sid}").json()
    assert data["profile"]["vibe"] == "boho" and data["cold_sensitivity"] == "runs_warm"
    assert client.post("/profile", json={"session_id": sid, "cold_sensitivity": "runs_cold"}).status_code == 200
    assert client.post("/profile", json={"session_id": sid, "contrast": "extreme"}).status_code == 400

    assert client.post("/profile/guess", json={"session_id": sid}).status_code == 400  # no photo yet
    _, s = app_module.get_session(sid)
    s.images["img_me"] = (b"jpeg", "image/jpeg")
    s.person_photo_id = s.person_photo_original = "img_me"
    seen = {}

    def fake_guess(photo, mime):
        seen["photo"] = photo
        return {"undertone": "cool", "contrast": "high", "why": "x", "confidence": "low"}

    monkeypatch.setattr(app_module, "guess_from_photo", fake_guess)
    g = client.post("/profile/guess", json={"session_id": sid}).json()
    assert g["confidence"] == "low" and seen["photo"] == b"jpeg"
    assert app_module.get_session(sid)[1].profile["undertone"] == "warm"  # a guess isn't saved until accepted
