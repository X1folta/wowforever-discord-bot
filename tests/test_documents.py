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
