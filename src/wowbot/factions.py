"""Welche Fraktion einen NPC angreifen kann, nach den Regeln aus CMaNGOS (Relations.cpp, ReputationMgr).

Grundlage sind FactionTemplate und Faction aus dem Forever-Client. Bei Fraktionen mit Ruf zählt der
Ausgangszustand: Ein im Ruffenster selbst erklärter Krieg macht im Spiel mehr NPCs angreifbar.
"""

from dataclasses import dataclass
from typing import Literal

Reaction = Literal["hostile", "neutral", "friendly"]
AttackableBy = Literal["alliance", "horde", "both", "none"]

# CMaNGOS Unit::CanAttack: SPAWNING, NOT_ATTACKABLE_1, IMMUNE_TO_PLAYER, UNTARGETABLE, TAXI_FLIGHT, UNINTERACTIBLE.
NOT_ATTACKABLE_FLAGS = 0x2 | 0x80 | 0x100 | 0x10000 | 0x100000 | 0x02000000
# Faction.ReputationFlags: Krieg ab Charaktererstellung.
AT_WAR = 0x02
# Spielbare Rassen als (Rassenbit, FactionTemplate) laut ChrRaces des Forever-Clients.
PLAYER_RACES: dict[str, tuple[tuple[int, int], ...]] = {
    "alliance": ((1, 1), (4, 3), (8, 4), (64, 115)),  # Mensch, Zwerg, Nachtelf, Gnom
    "horde": ((2, 2), (16, 5), (32, 6), (128, 116)),  # Orc, Untoter, Tauren, Troll
}


@dataclass(frozen=True)
class Template:
    faction: int
    group: int
    friend: int
    enemy: int
    enemies: tuple[int, ...]
    friends: tuple[int, ...]


@dataclass(frozen=True)
class Faction:
    reputation_index: int
    race_masks: tuple[int, ...]
    class_masks: tuple[int, ...]
    flags: tuple[int, ...]


def reaction(this: Template, other: Template) -> Reaction:
    """GetFactionReaction(thisTemplate, otherTemplate), Reihenfolge wie im Original."""
    if other.group & this.enemy:
        return "hostile"
    if any(this.enemies) and other.faction and other.faction in this.enemies:
        return "hostile"
    if other.group & this.friend:
        return "friendly"
    if any(this.friends) and other.faction and other.faction in this.friends:
        return "friendly"
    if this.group & other.friend:
        return "friendly"
    if any(other.friends) and this.faction and this.faction in other.friends:
        return "friendly"
    return "neutral"


def _player_can_attack(creature: Template, faction: Faction | None, race_bit: int, player: Template) -> bool | None:
    # Mit Ruf: feindlich nur im Krieg, sonst freundlich. Ohne Ruf entscheiden die Masken.
    if faction and faction.reputation_index >= 0:
        for races, classes, flags in zip(faction.race_masks, faction.class_masks, faction.flags):
            if races == 0 or races & race_bit:
                # Klassenabhängiger Ruf lässt sich ohne Klasse nicht entscheiden.
                return None if classes else bool(flags & AT_WAR)
        return False
    return reaction(player, creature) != "friendly"


def attackable_by(template_id: int | None, templates: dict[int, Template], factions: dict[int, Faction],
                  unit_flags: int | None) -> AttackableBy | None:
    """None heisst unbekannt: Template fehlt oder die Rassen einer Seite sind sich uneinig."""
    if unit_flags is not None and unit_flags & NOT_ATTACKABLE_FLAGS:
        return "none"
    creature = templates.get(template_id) if template_id is not None else None
    if creature is None:
        return None
    sides = {}
    for side, races in PLAYER_RACES.items():
        results = set()
        for race_bit, player_template in races:
            player = templates.get(player_template)
            if player is None:
                return None
            results.add(_player_can_attack(creature, factions.get(creature.faction), race_bit, player))
        if len(results) != 1 or None in results:
            return None
        sides[side] = results.pop()
    if sides["alliance"] and sides["horde"]:
        return "both"
    if sides["alliance"]:
        return "alliance"
    return "horde" if sides["horde"] else "none"
