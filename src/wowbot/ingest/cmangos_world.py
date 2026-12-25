"""NPC-, Item-, Lehrer- und Instanzwerte aus der CMaNGOS-Classic-Datenbank (GPL-3.0), ohne Embedding.

Classic-Werte der Emulator-Community, neue Forever-Inhalte fehlen.
"""

import gzip
import logging
import tempfile
from pathlib import Path

from wowbot.config import Settings
from wowbot.db import apply_schema, connect
from wowbot.ingest.cmangos_loot import COMMIT, DUMP_NAME, as_dicts, download, read_dump
from wowbot.ingest.versions import record

log = logging.getLogger(__name__)

TABLES = {
    "creature_template", "creature_onkill_reputation", "npc_trainer", "npc_trainer_template",
    "spell_template", "item_template", "instance_template", "playercreateinfo_spell",
}
TAMEABLE = 1
LEARN_SPELL = 36
AURA_MOUNTED, AURA_MOUNTED_SPEED = 78, 32
ALL_CLASSES = 1503
ALL_RACES = 255
CLASS_BITS = ((1, "warrior"), (2, "paladin"), (4, "hunter"), (8, "rogue"), (16, "priest"),
              (64, "shaman"), (128, "mage"), (256, "warlock"), (1024, "druid"))
RACE_BITS = ((1, "human"), (2, "orc"), (4, "dwarf"), (8, "night_elf"), (16, "undead"),
             (32, "tauren"), (64, "gnome"), (128, "troll"))
# ChrClasses-IDs, die creature_template.TrainerClass nutzt.
TRAINER_CLASSES = {1: "warrior", 2: "paladin", 3: "hunter", 4: "rogue", 5: "priest", 7: "shaman",
                   8: "mage", 9: "warlock", 11: "druid"}
# ItemModType im Classic-Client.
STATS = {3: "agility", 4: "strength", 5: "intellect", 6: "spirit", 7: "stamina"}
RESISTANCES = ("fire_res", "nature_res", "frost_res", "shadow_res", "arcane_res")
# Zaubereffekt für Waffen- und Rüstungsfertigkeiten, die Subklassen stehen als Bitmaske im Zauber.
PROFICIENCY = 60
ITEM_CLASS_ARMOR = 4
ARMOR_BITS = ((2, "cloth"), (4, "leather"), (8, "mail"), (16, "plate"), (64, "shield"))


def allowed(mask: int, bits: tuple, every: int) -> str | None:
    """Text für Klassen- oder Volksbeschränkungen, None ohne Beschränkung."""
    if mask in (0, -1) or mask & every == every:
        return None
    return ",".join(name for bit, name in bits if mask & bit) or None


def _effects(spell: dict) -> list[tuple[int, int, int, int]]:
    return [(spell[f"Effect{i}"], spell[f"EffectApplyAuraName{i}"], spell[f"EffectTriggerSpell{i}"],
             spell[f"EffectBasePoints{i}"]) for i in (1, 2, 3)]


def learned_spell(spells: dict[int, dict], spell_id: int) -> int:
    """Lehrer und Rezepte lehren über einen Hilfszauber, der eigentliche Zauber steht im Trigger."""
    spell = spells.get(spell_id)
    if spell:
        for effect, _aura, trigger, _points in _effects(spell):
            if effect == LEARN_SPELL and trigger:
                return trigger
    return spell_id


def mount_speed(spell: dict | None) -> int | None:
    if not spell:
        return None
    effects = _effects(spell)
    if not any(aura == AURA_MOUNTED for _e, aura, _t, _p in effects):
        return None
    # Basiswerte sind um eins versetzt, 59 heisst 60 %.
    return next((points + 1 for _e, aura, _t, points in effects if aura == AURA_MOUNTED_SPEED), 0)


def npc_rows(creatures: list[dict]) -> list[tuple]:
    return [(row["Entry"], row["Family"], bool(row["CreatureTypeFlags"] & TAMEABLE))
            for row in creatures if row["Family"]]


def reputation_rows(rows: list[dict]) -> list[tuple]:
    result = []
    for row in rows:
        for slot in (1, 2):
            faction, value = row[f"RewOnKillRepFaction{slot}"], row[f"RewOnKillRepValue{slot}"]
            if faction and value:
                result.append((row["creature_id"], faction, value, row[f"MaxStanding{slot}"]))
    return result


def trainer_rows(creatures: list[dict], direct: list[dict], templates: list[dict],
                 spells: dict[int, dict]) -> list[tuple]:
    by_template: dict[int, list[dict]] = {}
    for row in templates:
        by_template.setdefault(row["entry"], []).append(row)
    classes = {npc["Entry"]: TRAINER_CLASSES.get(npc["TrainerClass"]) for npc in creatures}
    pairs = [(row["entry"], row) for row in direct]
    pairs += [(npc["Entry"], row) for npc in creatures if npc["TrainerTemplateId"]
              for row in by_template.get(npc["TrainerTemplateId"], [])]
    result, seen = [], set()
    for npc, row in pairs:
        spell_id = learned_spell(spells, row["spell"])
        spell = spells.get(spell_id)
        if not spell or (npc, spell_id) in seen:
            continue
        seen.add((npc, spell_id))
        result.append((npc, spell_id, spell["SpellName"], spell["Rank1"] or None, row["spellcost"],
                       row["reqskill"], row["reqskillvalue"], row["reqlevel"] or spell["SpellLevel"],
                       classes.get(npc)))
    return result


def armor_types(spell: dict | None) -> list[str]:
    if not spell or spell.get("EquippedItemClass") != ITEM_CLASS_ARMOR:
        return []
    if PROFICIENCY not in (effect for effect, _aura, _trigger, _points in _effects(spell)):
        return []
    return [name for bit, name in ARMOR_BITS if spell["EquippedItemSubClassMask"] & bit]


def class_armor_rows(start: list[dict], trainer: list[tuple], spells: dict[int, dict]) -> list[tuple]:
    """Startfertigkeiten gelten ab Stufe 1, Lehrer wie Plattenpanzer ab ihrer Mindeststufe."""
    levels: dict[tuple[str, str], int] = {}
    learned = [(TRAINER_CLASSES.get(row["class"]), row["Spell"], 1) for row in start]
    learned += [(row[8], row[1], row[7]) for row in trainer]
    for player_class, spell_id, level in learned:
        if not player_class:
            continue
        for armor in armor_types(spells.get(spell_id)):
            key = (player_class, armor)
            levels[key] = min(levels.get(key, level), level)
    return sorted((player_class, armor, level) for (player_class, armor), level in levels.items())


# GM-Items (Artefakt-Qualität) und Platzhalter gibt es im Spiel nicht.
ARTIFACT = 6
PLACEHOLDER_PREFIXES = ("[PH]", "Monster - ", "Deprecated", "TEST ", "OLD")


def real_item(row: dict) -> bool:
    return row["Quality"] != ARTIFACT and not row["name"].startswith(PLACEHOLDER_PREFIXES)


def item_rows(items: list[dict], spells: dict[int, dict]) -> list[tuple]:
    result = []
    for row in filter(real_item, items):
        stats = dict.fromkeys(STATS.values(), 0)
        for slot in range(1, 11):
            name = STATS.get(row[f"stat_type{slot}"])
            if name:
                stats[name] += row[f"stat_value{slot}"]
        spell_ids = [row[f"spellid_{slot}"] for slot in range(1, 6) if row[f"spellid_{slot}"] > 0]
        mount_id = next((s for s in spell_ids if mount_speed(spells.get(s)) is not None), None)
        teaches = next((learned_spell(spells, s) for s in spell_ids if learned_spell(spells, s) != s), None)
        result.append((
            row["entry"], row["class"], row["Quality"], row["ItemLevel"], row["InventoryType"], row["bonding"],
            row["SellPrice"], row["armor"], stats["strength"], stats["agility"], stats["stamina"],
            stats["intellect"], stats["spirit"], row["dmg_min1"] + row["dmg_min2"],
            row["dmg_max1"] + row["dmg_max2"], row["delay"] / 1000, *(row[name] for name in RESISTANCES),
            allowed(row["AllowableClass"], CLASS_BITS, ALL_CLASSES),
            allowed(row["AllowableRace"], RACE_BITS, ALL_RACES),
            row["itemset"] or None, row["RequiredSkill"] or None, row["RequiredSkillRank"] or None,
            row["DisenchantID"] > 0, row["BuyPrice"], mount_id,
            mount_speed(spells.get(mount_id)) if mount_id else None, teaches,
        ))
    return result


def instance_rows(rows: list[dict]) -> list[tuple]:
    return [(row["map"], row["levelMin"], row["levelMax"], row["maxPlayers"]) for row in rows]


def build(columns: dict[str, list[str]], rows: dict[str, list[list]]) -> dict[str, list[tuple]]:
    table = {name: as_dicts(columns[name], rows[name]) for name in TABLES}
    spells = {row["Id"]: row for row in table["spell_template"]}
    trainer = trainer_rows(table["creature_template"], table["npc_trainer"], table["npc_trainer_template"], spells)
    return {
        "cm_npcs": npc_rows(table["creature_template"]),
        "cm_kill_reputation": reputation_rows(table["creature_onkill_reputation"]),
        "cm_trainer_spells": trainer,
        "cm_class_armor": class_armor_rows(table["playercreateinfo_spell"], trainer, spells),
        "cm_items": item_rows(table["item_template"], spells),
        "cm_instances": instance_rows(table["instance_template"]),
    }


def read(path: Path) -> dict[str, list[tuple]]:
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as lines:
        return build(*read_dump(lines, TABLES))


def store(database_url: str, tables: dict[str, list[tuple]]) -> None:
    with connect(database_url) as conn, conn.transaction(), conn.cursor() as cur:
        for name, rows in tables.items():
            cur.execute(f"TRUNCATE {name}")
            with cur.copy(f"COPY {name} FROM STDIN") as copy:
                for row in rows:
                    copy.write_row(row)
            log.info("%s: %d Zeilen", name, len(rows))
        record(conn, "cmangos", COMMIT, {"dump": DUMP_NAME})


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    apply_schema(settings.database_url)
    local = Path("data/cmangos") / DUMP_NAME
    if local.exists():
        tables = read(local)
    else:
        # Im Container ist nur /tmp beschreibbar.
        with tempfile.TemporaryDirectory() as folder:
            tables = read(download(Path(folder) / DUMP_NAME))
    store(settings.database_url, tables)


if __name__ == "__main__":
    main()
