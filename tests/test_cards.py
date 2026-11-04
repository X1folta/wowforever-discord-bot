from wowbot.cards import (
    effective_facts,
    facts_text,
    format_experience,
    format_money,
    format_reputation_with_conflict,
)
from wowbot.ingest.facts import build_quest_facts
from wowbot.ingest.wiki_links import is_classic_page, parse_questbox
from wowbot.provenance import FALLBACK, FOREVER_DATA, FOREVER_WIKI, source_status, weakest_status
from wowbot.retrieval import Hit

CLASSIC_PAGE = """{{Classic only|patch=4.0.3a}}
{{Questbox
 | id = 2
 | level = 30
 | reputation = +250 [[Thunder Bluff (faction)|Thunder Bluff]]
 | experience = 2,450
 | money = {{cost|1|15|}}
}}
==Objectives=="""


def test_questbox_reads_values_from_classic_page():
    assert parse_questbox(CLASSIC_PAGE) == {
        "id": 2,
        "experience": 2450,
        "reputation": [{"faction": "Thunder Bluff", "value": 250}],
        "money_copper": 11500,
    }


def test_questbox_handles_comma_separated_reputation():
    page = "{{Questbox\n | reputation = +1,500 [[A]], [[B]] and -25 [[C|Cee]]\n}}"
    assert parse_questbox(page)["reputation"] == [
        {"faction": "A", "value": 1500},
        {"faction": "Cee", "value": -25},
    ]


def test_page_without_questbox_gives_nothing():
    assert parse_questbox("nur Text") == {}


def test_retail_page_counts_only_with_classic_marker():
    assert is_classic_page("A (Classic)", "")
    assert is_classic_page("A", "{{Classic unique}}\n{{Questbox")
    assert not is_classic_page("A (quest)", "{{For|the Classic version}}")


def test_quest_facts_combine_export_sources():
    facts = build_quest_facts(
        [{"id": 2, "reputationReward": [[81, 100]]}, {"id": 3}],
        [{"id": 9, "questRewards": [2]}],
        {"quest_xp": {"2": 2450}, "factions": {"81": "THUNDER_BLUFF"}},
    )
    assert facts[2] == {
        "experience": 2450,
        "reputation": [{"faction": "Thunder Bluff", "value": 100}],
        "reward_items": [9],
    }
    assert facts[3] == {}


def test_questiedb_stays_primary_and_conflict_is_shown():
    facts = effective_facts({
        "experience": 6600,
        "reputation": [{"faction": "A", "value": 100}],
        "wiki": {"experience": 9550, "reputation": [{"faction": "A", "value": 250}]},
    })
    assert format_experience(facts) == "6600 (Wiki: 9550)"
    assert format_reputation_with_conflict(facts) == "+100 A (Wiki: +250 A)"


def test_wiki_only_fills_gaps_and_equal_values_are_no_conflict():
    facts = effective_facts({
        "experience": 2450,
        "wiki": {"experience": 2450, "reputation": [{"faction": "A", "value": 5}]},
    })
    assert format_experience(facts) == "2450"
    assert facts["reputation_from_wiki"]
    assert format_reputation_with_conflict(facts) == "+5 A"


def test_source_status_prefers_forever_page_then_forever_data():
    assert source_status(False, "A (Forever)") == FOREVER_WIKI
    assert source_status(True, "A (Classic)") == FOREVER_DATA
    assert source_status(False, "A (Classic)") == FALLBACK
    assert source_status(False, None) == FALLBACK


def test_weakest_source_decides():
    assert weakest_status([FOREVER_WIKI, FALLBACK, FOREVER_DATA]) == FALLBACK


def test_money_format():
    assert format_money(11500, "de") == "1G 15S"
    assert format_money(11500, "en") == "1g 15s"


def test_model_context_gets_the_same_facts_as_the_card():
    hit = Hit("quest", 2, "A", None, False, "c", "de", "text", 1.0, {}, {"experience": 2450})
    assert facts_text(hit, "de") == "Erfahrung: 2450"
    other = Hit("npc", 2, "A", None, False, "c", "de", "text", 1.0, {}, {"experience": 2450})
    assert facts_text(other, "de") == ""


def test_fractional_reputation_from_forever_quests_is_shown():
    facts = effective_facts({"reputation": [{"faction": "Horde", "value": 12.5}, {"faction": "A", "value": 50}]})
    assert format_reputation_with_conflict(facts) == "+12.5 Horde, +50 A"
