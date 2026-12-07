"""Jewelry, bags and belts finish a look; vibes steer it; place_vibe maps a place onto both."""

import json

import pytest

from session import Session
from tools import run_tool, vibe
from tools.accessorize import _family
from tools.catalog import slot
from tools.style import style_score
from tools.vibe import VIBES, vibe_fit

COLD_PLAN = {"date": "2026-12-07", "summary": {"outdoor_clo_min": 1.2, "outdoor_clo_ideal": 1.5,
                                               "indoor_clo_min": 0.6, "indoor_clo_ideal": 0.8}}


@pytest.fixture
def session():
    s = Session.new("test")
    s.last_plan = COLD_PLAN
    return s


def build(session, **args):
    result = json.loads(run_tool("build_outfit", args, session))
    assert "error" not in result, result
    return result


def finishing(option, kind):
    return [i for i in option["items"] if i["slot"] == kind]


def test_accessories_add_no_warmth_and_never_come_off_indoors(session):
    option = build(session, occasion="dinner")["options"][0]
    extras = [i for i in option["items"] if i["slot"] in ("jewelry", "bag", "belt")]
    assert extras and all(i["clo"] == 0 for i in extras)
    assert not {i["name"] for i in extras} & set(option["take_off_indoors"])


def test_bag_follows_the_occasion(session):
    assert finishing(build(session, occasion="class")["options"][0], "bag")[0]["id"] == "bag-navy-backpack"
    assert finishing(build(session, occasion="interview")["options"][0], "bag")[0]["id"] == "bag-tan-tote"
    assert finishing(build(session, occasion="dinner")["options"][0], "bag")[0]["id"] == "bag-black-crossbody"
    # A vibe can change the bag on a casual day, but not at a dressy one.
    assert finishing(build(session, occasion="dinner", vibe="classic")["options"][0], "bag")[0]["id"] == "bag-black-crossbody"
    assert finishing(build(session, occasion="everyday", vibe="sporty")["options"][0], "bag")[0]["id"] == "bag-navy-backpack"


def test_jewelry_count_follows_the_occasion_and_metals_match(session):
    party = build(session, occasion="party", vibe="glam")["options"][0]
    jewelry = [session.wardrobe[i["id"]] for i in finishing(party, "jewelry")]
    assert len(jewelry) == 3
    metals = {j.get("metal") for j in jewelry} - {"none"}
    assert len(metals) == 1
    assert len(finishing(build(session, occasion="class")["options"][0], "jewelry")) == 1


def test_belt_only_with_trousers_and_matched_to_shoes(session):
    for option in build(session, occasion="interview")["options"]:
        items = [session.wardrobe[i["id"]] for i in option["items"]]
        belts = [i for i in items if slot(i) == "belt"]
        bottom = next((i for i in items if slot(i) == "bottom"), None)
        if belts:
            assert bottom and bottom["garment_type"] in ("jeans", "trousers_thin", "trousers_thick")
            shoes = next(i for i in items if slot(i) == "shoes")
            assert _family(belts[0]) == _family(shoes)


def test_accessories_skip_laundry_and_respect_must_include(session):
    session.wardrobe["bag-navy-backpack"]["status"] = "in_laundry"
    option = build(session, occasion="class", must_include=["necklace-silver"])["options"][0]
    ids = {i["id"] for i in option["items"]}
    assert "bag-navy-backpack" not in ids and "necklace-silver" in ids


def test_vibe_steers_the_outfit(session):
    boho = build(session, occasion="date", vibe="boho")["options"][0]
    sporty = build(session, occasion="everyday", vibe="sporty")["options"][0]
    assert boho["vibe"]["fit"] >= 0.7 and sporty["vibe"]["fit"] >= 0.7
    assert any(i["slot"] == "shoes" and "sneakers" in session.wardrobe[i["id"]]["garment_type"] for i in sporty["items"])
    assert "error" in json.loads(run_tool("build_outfit", {"vibe": "cottagecore"}, session))


def test_vibe_fit_names_what_carries_and_fights_it(session):
    w = session.wardrobe
    fit = vibe_fit([w["hoodie-grey"], w["sweatpants-grey"]], "glam")
    assert fit["fit"] < 0.3 and set(fit["fights_it"]) == {"Grey oversized hoodie", "Grey sweatpants"}
    assert set(VIBES) >= {"minimal", "glam", "boho", "edgy", "sporty", "classic", "romantic", "preppy"}


def test_gold_jewelry_counts_as_a_neutral(session):
    w = session.wardrobe
    with_gold = style_score([w["top-pink"], w["trousers-cream"], w["earrings-gold-hoops"]], "class")
    assert "yellow" not in " ".join(with_gold["reasons"]) and with_gold["breakdown"]["color"] == 3.5


def test_pair_with_finishes_the_look(session):
    result = json.loads(run_tool("pair_with", {"item": "Black tailored trousers", "occasion": "dinner"}, session))
    slots = {slot(session.wardrobe[i]) for i in result["best_look_ids"]}
    assert {"bag", "jewelry"} <= slots
    pearls = json.loads(run_tool("pair_with", {"item": "Pearl stud earrings", "occasion": "interview"}, session))
    assert pearls["best_look_ids"][0] == "earrings-pearl"
    assert {"base_top", "bottom", "shoes"} <= {slot(session.wardrobe[i]) for i in pearls["best_look_ids"]}


def test_place_vibe_maps_a_place_and_caches_it(session, monkeypatch):
    calls = []

    def fake_lookup(place, city):
        calls.append(place)
        return ({"what_it_is": "a fine dining French seafood restaurant", "dress_code": "Jackets preferred.",
                 "occasion": "dinner", "vibe": "classic", "aesthetic": ["refined", "quiet"], "tips": ["Go dark."]},
                ["lebernardin.com"])

    monkeypatch.setattr(vibe, "_lookup", fake_lookup)
    first = json.loads(run_tool("place_vibe", {"place": "Le Bernardin"}, session))
    again = json.loads(run_tool("place_vibe", {"place": "le bernardin"}, session))
    assert first == again and calls == ["Le Bernardin"]
    assert first["occasion"] == "dinner" and first["vibe"] == "classic" and "build_outfit" in first["next"]


def test_place_vibe_falls_back_on_bad_values_and_failures(session, monkeypatch):
    monkeypatch.setattr(vibe, "_lookup", lambda p, c: ({"occasion": "gala", "vibe": "spooky"}, []))
    odd = json.loads(run_tool("place_vibe", {"place": "Somewhere odd"}, session))
    assert odd["occasion"] in ("everyday",) and odd["vibe"] == "classic"

    def down(place, city):
        raise vibe.SearchSkipped

    monkeypatch.setattr(vibe, "_lookup", down)
    assert "didn't run" in json.loads(run_tool("place_vibe", {"place": "Elsewhere"}, session))["error"]
    assert "error" in json.loads(run_tool("place_vibe", {"place": " "}, session))


def test_photo_cleanup_checks_the_background_and_retries_once(monkeypatch):
    import io

    from PIL import Image

    from tools import tryon

    def jpeg(color):
        buf = io.BytesIO()
        Image.new("RGB", (120, 160), color).save(buf, format="JPEG")
        return buf.getvalue()

    white, busy = jpeg((255, 255, 255)), jpeg((90, 60, 40))
    assert tryon._white_edges(white) > 0.99 and tryon._white_edges(busy) == 0
    prompts = []

    def fake(parts):
        prompts.append(parts[-1])
        return busy if len(prompts) == 1 else white

    monkeypatch.setattr(tryon, "_generate", fake)
    assert tryon._white_edges(tryon.clean_background(busy)) > 0.99
    assert len(prompts) == 2 and tryon.STRICTER in prompts[1]

    monkeypatch.setattr(tryon, "_generate", lambda parts: busy)
    with pytest.raises(tryon.TryOnError):
        tryon.clean_background(busy)
