"""Finish a look with jewelry, a bag and a belt.

These pieces add no warmth, so they are chosen after the outfit, not ranked with it. The rules:

  Bag      one, by occasion: a backpack for class, a tote for work or an interview, a small
           handbag for a date, dinner or a party.
  Jewelry  how many pieces depends on the occasion (or the vibe, if one is set): one for class,
           two for work or dinner, up to three for a party. Metals match: once gold is on, the
           rest is gold too.
  Belt     only with trousers or jeans, and matched to the shoes (brown with brown, black with black).

Within a kind, the piece that keeps the outfit's style score highest wins, then the one closest
to the occasion's dress code, then the one that best fits the vibe. A piece that would pull the
style score down noticeably is left out, so a busy outfit gets fewer extras.
"""

from .catalog import slot
from .style import DENIM, OCCASIONS, _tone, style_score
from .profile import metal_for
from .vibe import VIBES, _tone_of, piece_fit

FINISHING = {"jewelry", "bag", "belt"}
BAGS = {
    "class": ["backpack", "tote_bag", "handbag"], "everyday": ["tote_bag", "handbag", "backpack"],
    "work": ["tote_bag", "handbag"], "interview": ["tote_bag", "handbag"],
    "date": ["handbag", "tote_bag"], "dinner": ["handbag", "tote_bag"], "party": ["handbag", "tote_bag"],
}
JEWELRY_ORDER = {
    "class": ["earrings", "necklace", "watch", "bracelet"], "everyday": ["earrings", "necklace", "watch", "bracelet"],
    "work": ["earrings", "watch", "necklace"], "interview": ["earrings", "watch"],
    "date": ["earrings", "necklace", "bracelet", "ring"], "dinner": ["earrings", "necklace", "bracelet", "ring"],
    "party": ["earrings", "bracelet", "necklace", "ring"],
}
JEWELRY_COUNT = {"class": 1, "everyday": 1, "work": 2, "interview": 2, "date": 2, "dinner": 2, "party": 3}
BELTED = {"jeans", "trousers_thin", "trousers_thick"}
SKIRTS = {"skirt_thin", "skirt_thick", "long_skirt"}
CASUAL = {"class", "everyday", "work"}
MAX_DROP = 0.3  # leave a piece out if it costs more style points than this
DARK = {"black", "navy", "grey"}
BROWN = {"brown", "camel", "cream"}


def _family(item: dict) -> str | None:
    tone = _tone(item.get("color"), item.get("garment_type") in DENIM)[0]
    return "dark" if tone in DARK else "brown" if tone in BROWN else None


def _pick(look: list[dict], cands: list[dict], occasion: str, vibe: str | None, metal: str | None) -> dict | None:
    """The best candidate, or None if every one pulls the style score down too far."""
    if not cands:
        return None
    base = style_score(look, occasion)["score"] if len(look) > 1 else 10
    need = OCCASIONS[occasion]

    def key(c):
        tone = _tone_of(c)
        same_metal = metal is None or slot(c) != "jewelry" or tone == metal or tone not in ("gold", "silver")
        return (round(style_score(look + [c], occasion)["score"], 1), same_metal,
                round(piece_fit(c, vibe), 2) if vibe else 0, -abs((c.get("formality") or 2) - need))

    best = max(cands, key=key)
    if style_score(look + [best], occasion)["score"] < base - MAX_DROP:
        return None
    return best


def finish_look(outfit: list[dict], pool: list[dict], occasion: str, vibe: str | None = None,
                must: list[dict] | None = None, undertone: str | None = None,
                goals: list[str] | None = None) -> list[dict]:
    """Jewelry, a bag and a belt for this outfit, from the clean pieces in pool."""
    added = list(must or [])
    used = {i["id"] for i in added}
    pool = [i for i in pool if i["id"] not in used]

    def look():
        return outfit + added

    # Bag
    if not any(slot(i) == "bag" for i in added):
        kinds = BAGS[occasion]
        if vibe and occasion in CASUAL:  # a vibe's own bag first (a backpack for sporty); dressy occasions keep theirs
            kinds = sorted(dict.fromkeys(kinds + [k for k in ("backpack", "tote_bag", "handbag")
                                                  if k in VIBES[vibe]["likes"]]),
                           key=lambda k: k not in VIBES[vibe]["likes"])
        for kind in kinds:
            pick = _pick(look(), [i for i in pool if i["garment_type"] == kind], occasion, vibe, None)
            if pick:
                added.append(pick)
                break

    # Belt, matched to the shoes
    bottom = next((i for i in outfit if slot(i) == "bottom"), None)
    # Someone who wants a defined waist gets a belt with a dress or skirt too.
    waist = "waist_defining" in (goals or []) and (bottom is None or bottom["garment_type"] in SKIRTS)
    if (bottom and bottom["garment_type"] in BELTED or waist) and not any(slot(i) == "belt" for i in added):
        shoes = next((i for i in outfit if slot(i) == "shoes"), None)
        belts = [i for i in pool if slot(i) == "belt"]
        if shoes and _family(shoes):
            belts = [i for i in belts if _family(i) == _family(shoes)] or belts
        pick = _pick(look(), belts, occasion, vibe, None)
        if pick:
            added.append(pick)

    # Jewelry, one kind at a time, metals matched
    count = min(VIBES[vibe]["jewelry"], 3) if vibe else JEWELRY_COUNT[occasion]
    if occasion == "interview":
        count = min(count, 2)
    have = [i for i in added if slot(i) == "jewelry"]
    # Metal: match jewelry already on, else the vibe's metal, else the one for the user's undertone.
    metal = next((_tone_of(i) for i in have if _tone_of(i) in ("gold", "silver")),
                 (VIBES[vibe]["metal"] if vibe else None) or metal_for(undertone))
    kinds_done = {i["garment_type"] for i in have}
    order = JEWELRY_ORDER[occasion]
    if vibe == "sporty":
        order = ["watch"] + [k for k in order if k != "watch"]
    for kind in order:
        if len(have) >= count:
            break
        if kind in kinds_done:
            continue
        cands = [i for i in pool if i["garment_type"] == kind]
        pick = _pick(look(), cands, occasion, vibe, metal)
        if pick:
            added.append(pick)
            have.append(pick)
            if metal is None and _tone_of(pick) in ("gold", "silver"):
                metal = _tone_of(pick)
    return added
