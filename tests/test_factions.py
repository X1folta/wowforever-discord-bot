"""Angreifbarkeit nach Fraktion, mit echten Zeilen aus FactionTemplate und Faction des Forever-Clients."""

from wowbot.factions import Faction, Template, attackable_by, reaction
from wowbot.ingest.client_factions import build


def template(faction, group, friend, enemy, enemies=(), friends=()):
    return Template(faction, group, friend, enemy, tuple(enemies), tuple(friends))


# Spieler: Mensch 1, Orc 2, Zwerg 3, Nachtelf 4, Untoter 5, Tauren 6, Gnom 115, Troll 116.
TEMPLATES = {
    1: template(1, 3, 2, 12), 2: template(2, 5, 4, 10), 3: template(3, 3, 2, 12), 4: template(4, 3, 2, 12),
    5: template(5, 5, 4, 10), 6: template(6, 5, 4, 10), 115: template(8, 3, 2, 12), 116: template(9, 5, 4, 10),
    57: template(47, 3, 2, 12),               # Eisenschmiede, etwa Kogan Forgestone
    105: template(81, 5, 4, 10),              # Donnerfels, etwa Bluffwatcher
    121: template(21, 1, 0, 8, friends=[21]),  # Beutebucht
    189: template(7, 0, 0, 0),                # neutrale Tiere, etwa Zhevra Courser
    76: template(61, 0, 2, 4, friends=[61]),   # Dalaran
}
FACTIONS = {
    47: Faction(20, (73, 1309324210, 4, 0), (0, 0, 0, 0), (17, 6, 17, 17)),
    81: Faction(16, (130, -1321907123, 16, 32), (0, 0, 0, 0), (17, 6, 17, 17)),
    21: Faction(1, (-1, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0)),
    7: Faction(-1, (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0)),
    61: Faction(-1, (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0)),
}


def by(template_id, flags=None):
    return attackable_by(template_id, TEMPLATES, FACTIONS, flags)


def test_city_faction_attackable_by_other_side_only():
    assert by(57) == "horde"
    assert by(105) == "alliance"


def test_neutral_creature_attackable_by_both():
    assert by(189) == "both"


def test_reputation_faction_not_at_war_is_friendly():
    # Beutebucht: Ruf ohne Kriegszustand, angreifen erst nach selbst erklärtem Krieg.
    assert by(121) == "none"


def test_template_masks_decide_without_reputation():
    assert reaction(TEMPLATES[1], TEMPLATES[76]) == "friendly"
    # Aus Sicht des Orcs neutral, nur Dalaran selbst führt die Horde als Feind. Neutral ist angreifbar.
    assert reaction(TEMPLATES[2], TEMPLATES[76]) == "neutral"
    assert by(76) == "horde"


def test_unit_flags_block_everyone():
    assert by(189, flags=0x2) == "none" and by(189, flags=0x100) == "none" and by(189, flags=0x1000) == "both"


def test_unknown_template_stays_empty():
    assert by(999) is None
    # Ohne CMaNGOS-Zeile zählt nur das Template.
    assert by(57, flags=None) == "horde"


def test_class_specific_reputation_is_unknown():
    factions = {**FACTIONS, 47: Faction(20, (73, 1309324210, 4, 0), (0, 8, 0, 0), (17, 6, 17, 17))}
    assert attackable_by(57, TEMPLATES, factions, None) is None


def test_loader_reads_client_rows():
    def fetch(table, locale):
        assert locale == "enUS"
        if table == "FactionTemplate":
            row = {"ID": "57", "Faction": "47", "Flags": "0", "FactionGroup": "3", "FriendGroup": "2", "EnemyGroup": "12"}
            row |= {f"Enemies_{k}": "0" for k in range(8)} | {f"Friend_{k}": "0" for k in range(8)}
            return [row]
        row = {"ID": "47", "ReputationIndex": "20"}
        for k, (mask, flags) in enumerate([(73, 17), (1309324210, 6), (4, 17), (0, 17)]):
            row |= {f"ReputationRaceMasks{k}_0": str(mask), f"ReputationRaceMasks{k}_1": "-1",
                    f"ReputationClassMask_{k}": "0", f"ReputationFlags_{k}": str(flags)}
        return [row]

    tables = build(fetch)
    assert tables["client_faction_templates"] == [(57, 47, 3, 2, 12, [0] * 8, [0] * 8)]
    # Nur die untere Hälfte der Rassenmaske, dort liegen alle Classic-Rassen.
    assert tables["client_factions"] == [(47, 20, [73, 1309324210, 4, 0], [0, 0, 0, 0], [17, 6, 17, 17])]
