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
