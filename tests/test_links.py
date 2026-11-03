from wowbot.bot.messages import split_message
from wowbot.ingest.documents import Catalog, build_document, zone_label
from wowbot.ingest.wiki_links import candidate_titles, map_titles
from wowbot.links import LinkTarget, apply_links, prioritize, references
from wowbot.retrieval import Hit

SENANI = LinkTarget("npc", 1, "Senani Thunderheart", None, "https://wiki/Senani")
SHARPTALON = LinkTarget("npc", 2, "Sharptalon", "Scharfkralle", "https://wiki/Sharptalon")
CLAW = LinkTarget("item", 3, "Sharptalon's Claw", "Klaue von Scharfkralle", "https://wiki/Claw")


def test_links_only_first_mention():
    text = apply_links("Senani Thunderheart. Dann Senani Thunderheart.", [SENANI], "de")
    assert text == "[Senani Thunderheart](<https://wiki/Senani>). Dann Senani Thunderheart."


def test_longer_name_wins_over_contained_name():
    text = apply_links("Klaue von Scharfkralle von Scharfkralle", [SHARPTALON, CLAW], "de")
    assert text == (
        "[Klaue von Scharfkralle](<https://wiki/Claw>) von [Scharfkralle](<https://wiki/Sharptalon>)"
    )


def test_name_inside_other_word_is_not_linked():
    assert apply_links("Scharfkrallenjäger", [SHARPTALON], "de") == "Scharfkrallenjäger"


def test_item_quest_references_include_starter_and_zone():
    refs = references("quest", {"startedBy": [None, None, [16305]], "finishedBy": [[12696]], "zoneOrSort": 331})
    assert refs == {("item", 16305), ("npc", 12696), ("zone", 331)}


def test_ambiguous_names_avoid_plain_title():
    assert candidate_titles("quest", "A", True) == ["A (Forever)", "A (Classic)", "Quest:A", "A (quest)"]
    assert candidate_titles("item", "A", True) == ["A (item)"]
    assert candidate_titles("npc", "A", False) == ["A (Forever)", "A (Classic)", "A"]


def test_map_titles_follows_redirects_and_skips_disambiguation():
    data = {
        "redirects": [{"from": "Quest:A", "to": "A (quest)"}],
        "pages": {
            "1": {"title": "A (quest)", "fullurl": "u1"},
            "2": {"title": "B", "fullurl": "u2", "pageprops": {"disambiguation": ""}},
            "-1": {"title": "C", "missing": ""},
        },
    }
    assert map_titles(["Quest:A", "B", "C"], data) == {"Quest:A": ("A (quest)", "u1")}


def test_split_keeps_masked_links_whole():
    link = "[Senani Thunderheart](<https://wiki/Senani>)"
    parts = split_message("a " * 980 + link + " Ende")
    assert any(link in part for part in parts)
    assert all(len(part) <= 2000 for part in parts)


def test_zone_label_keeps_wiki_casing():
    assert zone_label("SWAMP_OF_SORROWS") == "Swamp of Sorrows"


def test_quest_started_by_item_names_item_and_dropper_with_place():
    catalog = Catalog(
        {
            "quest": {2: {"id": 2, "name": "Claw", "startedBy": [None, None, [9]], "finishedBy": [[5]]}},
            "npc": {
                4: {"id": 4, "name": "Sharptalon", "spawns": {"331": [[74.98, 70.06]]}},
                5: {"id": 5, "name": "Senani", "spawns": {"331": [[73.78, 61.46]]}},
            },
            "item": {9: {"id": 9, "name": "Claw", "npcDrops": [4]}},
            "object": {},
        },
        {"331": "ASHENVALE"},
    )
    text = build_document(catalog, "quest", catalog.rows["quest"][2]).text_en
    assert "Started by item: Claw (Dropped by: Sharptalon [Ashenvale (75.0, 70.1)])" in text
    assert "Turned in at: Senani [Ashenvale (73.8, 61.5)]" in text
    assert "Started by NPC" not in text


def test_same_name_links_to_the_main_source():
    npc = LinkTarget("npc", 15585, "Elder Dawnstrider", "Urahnin Dawnstrider", "https://wiki/npc")
    quest = LinkTarget("quest", 8683, "Dawnstrider the Elder", "Urahnin Dawnstrider", "https://wiki/quest")
    used = [Hit("quest", 8683, "Dawnstrider the Elder", "Urahnin Dawnstrider", True, "c", "de", "t", 1.0)]
    assert "https://wiki/quest" in apply_links("Urahnin Dawnstrider", prioritize([npc, quest], used), "de")
