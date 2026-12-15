from wowbot.ingest.wiki_lore import cut_to_classic, prepare, select_titles
from wowbot.ingest.wiki_text import build_rows
from wowbot.ingest.wiki_text import MAX_CHARS, build_rows, category_pages, page_version, split_page
from wowbot.ingest.areas import parse_areas
from wowbot.ingest.documents import Catalog, build_document
from wowbot.ingest.run import chunks_of


def catalog() -> Catalog:
    return Catalog(
        {
            "quest": {
                10: {
                    "id": 10,
                    "name": "The Hunt",
                    "questLevel": 12,
                    "zoneOrSort": 12,
                    "startedBy": [[1]],
                    "finishedBy": [[2]],
                    "objectivesText": ["Speak to Marshal Dughan."],
                    "deDE": {"name": "Die Jagd", "objectivesText": ["Sprecht mit Marshal Dughan."]},
                }
            },
            "npc": {
                1: {"id": 1, "name": "Marshal Dughan", "deDE": {"name": "Marschall Dughan"}},
                2: {"id": 2, "name": "Old Bob"},
                3: {"id": 3, "name": "Waypoint (Only GM can see it)"},
            },
            "item": {},
            "object": {},
        },
        {"12": "ELWYNN_FOREST"},
    )


def test_quest_resolves_references_per_language():
    doc = build_document(catalog(), "quest", catalog().rows["quest"][10])
    assert "Started by NPC: Marshal Dughan" in doc.text_en
    assert "Questgeber (NPC): Marschall Dughan" in doc.text_de
    assert "Zone: Elwynn Forest" in doc.text_de


def test_english_fragments_mark_german_text_as_mixed():
    doc = build_document(catalog(), "quest", catalog().rows["quest"][10])
    assert doc.mixed_de is True


def test_fully_translated_entity_is_not_mixed():
    doc = build_document(catalog(), "npc", catalog().rows["npc"][1])
    assert doc.mixed_de is False
    assert doc.name_de == "Marschall Dughan"


def test_missing_translation_falls_back_and_marks_mixed():
    doc = build_document(catalog(), "npc", catalog().rows["npc"][2])
    assert "NPC: Old Bob" in doc.text_de
    assert doc.mixed_de is True


def test_internal_placeholders_are_skipped():
    assert build_document(catalog(), "npc", catalog().rows["npc"][3]) is None


def test_identical_languages_create_one_chunk():
    doc = build_document(catalog(), "npc", catalog().rows["npc"][2])
    assert [lang for lang, _ in chunks_of(doc)] == ["en"]


def test_areas_combine_both_german_names_and_keep_parent():
    english = "ID,AreaName_lang,ParentAreaID\n108,Sentinel Hill,40\n1519,Stormwind City,0\n"
    german = "ID,AreaName_lang,ParentAreaID\n108,Späherkuppe,40\n1519,Stormwind,0\n"
    newer = "ID,AreaName_lang,ParentAreaID\n1519,Sturmwind,0\n"
    assert parse_areas(english, german, newer) == [
        (108, "Sentinel Hill", "Späherkuppe", None, 40),
        (1519, "Stormwind City", "Stormwind", "Sturmwind", 0),
    ]


def test_wiki_page_is_split_by_section_and_skips_references():
    text = (
        "The Molten Core is a raid dungeon inside Blackrock Mountain, home of Ragnaros.\n\n"
        "== History ==\nIt was created during the War of the Three Hammers long ago in Azeroth.\n"
        "=== Later ===\nThe Dark Iron dwarves opened it and summoned the Firelord Ragnaros.\n"
        "== References ==\nSome book, page 12, and many more sources that nobody needs here.\n"
    )
    sections = split_page(text)
    assert [name for name, _ in sections] == ["Intro", "History"]
    assert "Later:" in sections[1][1] and "Firelord" in sections[1][1]


def test_long_wiki_section_is_cut_below_the_limit():
    sentence = "Warlocks summon demons and weaken enemies with shadow magic over time. "
    sections = split_page(f"== Lore ==\n{sentence * 80}\n{sentence * 2}")
    assert len(sections) > 1 and all(len(body) <= MAX_CHARS for _, body in sections)


def test_page_version_uses_title_and_categories():
    assert page_version("Zephras Isle", ["Category:Forever zones"]) == "forever"
    assert page_version("Hogger (Forever)", []) == "forever"
    assert page_version("Barrens (Classic)", []) == "classic"
    assert page_version("Ragnaros", ["Category:Lore characters"]) == "general"


def test_categories_become_searchable_lists():
    pages = category_pages({"Category:Forever zones": ["Zephras Isle", "Lordaeron"], "Category:Leer": []})
    assert len(pages) == 1 and pages[0]["title"] == "List: Forever zones"
    rows = build_rows(pages[0])
    assert "Zephras Isle" in rows[0]["content"] and rows[0]["data"]["version"] == "forever"


def test_other_versions_keep_only_the_first_sections():
    text = "".join(f"== Part {i} ==\nThis section has enough text to count as a real section.\n" for i in range(30))
    page = {"page_id": 1, "title": "Ragnaros", "url": "u", "revision": 1, "text": text}
    assert len(build_rows({**page, "version": "general"})) == 12
    assert len(build_rows({**page, "version": "forever"})) == 30


LORE_PAGE = """Thrall is the former Warchief of the Horde. He was raised by Blackmoore. He rescued the Darkspear trolls.
A later paragraph about Garrosh and everything after.
== Biography ==
=== Lord of the Clans ===
Thrall freed the orcs.
=== Cycle of Hatred ===
Peace with Jaina.
=== The Burning Crusade ===
He went to Outland.
=== Cycle Two ===
Text after the cut stays out.
== Quests ==
A retail quest list.
== World of Warcraft ==
Thrall rules Orgrimmar.
"""


def test_lore_is_cut_at_the_first_later_heading():
    text = cut_to_classic(LORE_PAGE)
    assert "Thrall freed the orcs." in text and "Peace with Jaina." in text
    assert "Outland" not in text and "after the cut" not in text


def test_lore_keeps_only_story_sections():
    text = cut_to_classic(LORE_PAGE)
    assert "retail quest" not in text
    assert "Thrall rules Orgrimmar." in text


def test_lore_intro_keeps_the_first_paragraph_without_later_facts():
    text = cut_to_classic(LORE_PAGE)
    assert "raised by Blackmoore" in text and "Darkspear" in text
    assert "former Warchief" not in text and "Garrosh" not in text


def test_burning_legion_is_not_a_later_heading():
    assert "Fought the Legion." in cut_to_classic("== Biography ==\n=== The Burning Legion ===\nFought the Legion.")
    assert "Late." not in cut_to_classic("== Biography ==\n=== Legion ===\nLate.")


def test_long_pages_without_biography_are_no_characters():
    page = {"title": "Murloc", "url": "u", "page_id": 1, "revision": 1, "version": "general",
            "text": "Murlocs live at the coast. " * 1000 + "\n== History ==\nOld."}
    assert prepare(page) is None


def test_prepared_pages_get_the_lore_version_and_keep_all_sections():
    body = ("Thrall freed the orcs. " * 60 + "\n") * 20
    page = {"title": "Thrall", "url": "u", "page_id": 1, "revision": 1, "version": "general",
            "text": f"Thrall is an orc.\n== Biography ==\n{body}"}
    prepared = prepare(page)
    assert prepared["version"] == "lore"
    rows = build_rows(prepared)
    assert len(rows) > 12
    assert "Version: Hintergrund, Stand bis Classic" in rows[0]["content"]
    assert rows[0]["data"]["version"] == "lore"


def test_selection_takes_long_pages_bosses_and_the_fixed_list():
    titles = select_titles(["Long", "Short", "Boss"], {"Boss"}, {"Long": 20000, "Short": 100, "Boss": 100})
    assert "Long" in titles and "Boss" in titles and "Llane Wrynn" in titles
    assert "Short" not in titles


def test_selection_drops_races_and_keeps_fixed_pages_without_biography():
    titles = select_titles(["Murloc", "Thrall"], set(), {"Murloc": 90000, "Thrall": 90000})
    assert "Murloc" not in titles and "Thrall" in titles
    page = {"requested": "Rexxar", "title": "Rexxar", "url": "u", "page_id": 1, "revision": 1, "version": "general",
            "text": "Rexxar is a half-ogre. " * 1000 + "\n== History ==\nOld."}
    assert prepare(page) is not None


def test_rare_pet_mode_keeps_only_requested_pages():
    from wowbot.ingest.wiki_text import RARE_PETS_SQL, only_requested

    cached = [{"requested": "Rak'shiri", "page_id": 1}, {"requested": "Elwynn Forest", "page_id": 2}]
    assert only_requested(cached, ["Rak'shiri"]) == [cached[0]]
    # Nur seltene (4) und seltene Elite (2), die laut CMaNGOS zähmbar sind, mit geprüftem Wiki-Titel.
    assert "tameable" in RARE_PETS_SQL and "IN (2, 4)" in RARE_PETS_SQL and "w.url IS NOT NULL" in RARE_PETS_SQL
