"""pair_with (offline, deterministic) and shop_for (the web search is stubbed out)."""

import json

import pytest

from session import Session
from tools import run_tool, shopping
from tools.catalog import slot


@pytest.fixture
def session():
    return Session.new("test")


def call(session, name, **args):
    return json.loads(run_tool(name, args, session))


def test_pair_finds_item_by_name_and_builds_a_full_look(session):
    r = call(session, "pair_with", item="black tailored trousers", occasion="work")
    assert r["piece"] == "Black tailored trousers"
    look = [session.wardrobe[i] for i in r["best_look_ids"]]
    slots = {slot(i) for i in look}
    assert {"bottom", "base_top", "shoes"} <= slots
    assert r["best_look_score"] >= 8
    assert set(r["matches"]) == {"tops", "sweaters and layers", "coats and jackets", "shoes"}
    for matches in r["matches"].values():
        scores = [m["score"] for m in matches]
        assert scores == sorted(scores, reverse=True) and len(matches) <= 3


def test_pair_skips_laundry_and_the_piece_itself(session):
    session.wardrobe["boots-leather"]["status"] = "in_laundry"
    r = call(session, "pair_with", item="skirt-maxi")
    every = [m["id"] for ms in r["matches"].values() for m in ms] + r["best_look_ids"][1:]
    assert "boots-leather" not in every and "skirt-maxi" not in every


def test_pair_a_described_piece_not_in_the_closet(session):
    r = call(session, "pair_with", garment_type="long_skirt", color="#8A3324")
    assert r["best_look"][0].startswith("the long skirt")
    assert len(r["best_look_ids"]) >= 2


def test_pair_flags_slots_with_nothing_good(session):
    for item in session.wardrobe.values():
        if slot(item) == "shoes":
            item["status"] = "in_laundry"
    r = call(session, "pair_with", item="Black tailored trousers")
    assert "shoes" in r["nothing_great_for"] and "shopping_hint" in r


def test_pair_errors_are_actionable(session):
    assert "list_wardrobe" in call(session, "pair_with", item="unicorn onesie")["error"]
    assert "error" in call(session, "pair_with")
    assert "hex" in call(session, "pair_with", garment_type="jeans", color="blue")["error"]


FAKE = [
    {"brand": "Acme", "name": "Chelsea Boot", "store": "DSW", "price_usd": "$59.99", "color_name": "Brown",
     "color_hex": "#6B4226", "garment_type": "boots", "fit": "regular", "pattern": "solid", "formality": 2, "why": "x"},
    {"brand": "Pricey", "name": "Designer Boot", "store": "Shop", "price_usd": 400, "color_hex": "#000000",
     "garment_type": "boots"},
    {"brand": "Odd", "name": "Mystery", "store": "Shop", "price_usd": 20, "garment_type": "spaceship"},
    {"brand": "Neon", "name": "Lime Bootie", "store": "Target", "price_usd": 35, "color_hex": "#B6FF00",
     "garment_type": "boots", "pattern": "bold", "formality": 1},
]


def test_shop_filters_budget_and_bad_rows_and_ranks_by_style(session, monkeypatch):
    seen = {}

    def fake_search(looking_for, goes_with, occasion, budget_max, size, department, vibe=None):
        seen.update(looking_for=looking_for, goes_with=[i["name"] for i in goes_with], budget=budget_max,
                    size=size, department=department)
        return FAKE, ["dsw.com"]

    monkeypatch.setattr(shopping, "_search", fake_search)
    call(session, "pair_with", item="Brown pleated maxi skirt")
    r = call(session, "shop_for", looking_for="ankle boots", budget_max=90, size="8", department="women")
    names = [p["name"] for p in r["products"]]
    assert names == ["Chelsea Boot", "Lime Bootie"]  # over budget and unknown type dropped; brown beats neon
    assert r["products"][0]["price_usd"] == 59.99
    assert r["products"][0]["link"].startswith("https://www.google.com/search?")
    assert seen["goes_with"] == ["Brown pleated maxi skirt"]  # defaults to the last pair_with piece
    assert session.shopping == {"budget_max": 90.0, "size": "8", "department": "women"}

    # Budget and size are remembered for the next search.
    call(session, "shop_for", looking_for="a scarf", goes_with=["Navy wool peacoat"])
    assert seen["budget"] == 90.0 and seen["size"] == "8" and seen["goes_with"] == ["Navy wool peacoat"]


def test_shop_reports_a_search_that_never_ran(session, monkeypatch):
    def skipped(*args):
        raise shopping.SearchSkipped

    monkeypatch.setattr(shopping, "_search", skipped)
    assert "didn't run" in call(session, "shop_for", looking_for="boots")["error"]
    assert "error" in call(session, "shop_for", looking_for="  ")
