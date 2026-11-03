from wowbot.cards import effective_facts, facts_text, format_money, format_reputation
from wowbot.ingest.facts import build_quest_facts
from wowbot.ingest.wiki_links import is_classic_page, parse_questbox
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


def test_wiki_values_win_over_questiedb():
    facts = effective_facts({
        "experience": 2000,
        "reputation": [{"faction": "A", "value": 100}],
        "wiki": {"reputation": [{"faction": "A", "value": 250}]},
    })
    assert facts["experience"] == 2000 and not facts["experience_from_wiki"]
    assert format_reputation(facts["reputation"]) == "+250 A"
    assert facts["reputation_from_wiki"]


def test_money_format():
    assert format_money(11500, "de") == "1G 15S"
    assert format_money(11500, "en") == "1g 15s"


def test_model_context_gets_the_same_facts_as_the_card():
    hit = Hit("quest", 2, "A", None, False, "c", "de", "text", 1.0, {}, {"experience": 2450})
    assert facts_text(hit, "de") == "Erfahrung: 2450"
    other = Hit("npc", 2, "A", None, False, "c", "de", "text", 1.0, {}, {"experience": 2450})
    assert facts_text(other, "de") == ""
