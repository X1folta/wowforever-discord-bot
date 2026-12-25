from wowbot.ingest import client_world, cmangos_world


def spell(spell_id, effects=(), name="Spell", rank="", level=0):
    row = {"Id": spell_id, "SpellName": name, "Rank1": rank, "SpellLevel": level}
    for i in (1, 2, 3):
        effect, aura, trigger, points = effects[i - 1] if i <= len(effects) else (0, 0, 0, 0)
        row |= {f"Effect{i}": effect, f"EffectApplyAuraName{i}": aura,
                f"EffectTriggerSpell{i}": trigger, f"EffectBasePoints{i}": points}
    return row


def test_class_and_race_masks():
    assert cmangos_world.allowed(-1, cmangos_world.CLASS_BITS, cmangos_world.ALL_CLASSES) is None
    assert cmangos_world.allowed(32767, cmangos_world.CLASS_BITS, cmangos_world.ALL_CLASSES) is None
    assert cmangos_world.allowed(1 | 2, cmangos_world.CLASS_BITS, cmangos_world.ALL_CLASSES) == "warrior,paladin"
    assert cmangos_world.allowed(77, cmangos_world.RACE_BITS, cmangos_world.ALL_RACES) == "human,dwarf,night_elf,gnome"


def test_teaching_spell_points_to_learned_spell():
    spells = {2581: spell(2581, [(36, 0, 2575, -1)]), 2575: spell(2575, [(33, 0, 0, -1)])}
    assert cmangos_world.learned_spell(spells, 2581) == 2575
    assert cmangos_world.learned_spell(spells, 2575) == 2575


def test_mount_speed_from_auras():
    assert cmangos_world.mount_speed(spell(458, [(6, 78, 0, 0), (6, 32, 0, 59)])) == 60
    assert cmangos_world.mount_speed(spell(1, [(6, 32, 0, 59)])) is None


def test_kill_reputation_uses_both_slots():
    rows = [{"creature_id": 7, "RewOnKillRepFaction1": 576, "RewOnKillRepValue1": 25, "MaxStanding1": 7,
             "RewOnKillRepFaction2": 0, "RewOnKillRepValue2": 0, "MaxStanding2": 0}]
    assert cmangos_world.reputation_rows(rows) == [(7, 576, 25, 7)]


def test_trainer_spells_resolve_templates_and_class():
    spells = {797: spell(797, [(36, 0, 845, 0)]), 845: spell(845, name="Cleave", rank="Rank 1", level=20)}
    creatures = [{"Entry": 1, "TrainerTemplateId": 11, "TrainerClass": 1}]
    templates = [{"entry": 11, "spell": 797, "spellcost": 4000, "reqskill": 0, "reqskillvalue": 0, "reqlevel": 0}]
    rows = cmangos_world.trainer_rows(creatures, [], templates, spells)
    assert rows == [(1, 845, "Cleave", "Rank 1", 4000, 0, 0, 20, "warrior")]


def test_professions_include_forever_sublines():
    lines = [{"ID": "171", "ParentSkillLineID": "0"}, {"ID": "2937", "ParentSkillLineID": "171"},
             {"ID": "762", "ParentSkillLineID": "0"}]
    assert client_world.profession_of(lines) == {171: 171, 2937: 171}


def test_recipes_need_reagents_and_keep_created_item():
    abilities = [{"Spell": "3931", "SkillLine": "202", "TrivialSkillLineRankLow": "90", "TrivialSkillLineRankHigh": "105"},
                 {"Spell": "9999", "SkillLine": "202", "TrivialSkillLineRankLow": "1", "TrivialSkillLineRankHigh": "5"}]
    effects = [{"SpellID": "3931", "Effect": "24", "EffectItemType": "4365", "EffectBasePointsF": "2"}]
    reagent = {"SpellID": "3931"} | {f"Reagent_{i}": "0" for i in range(8)} | {f"ReagentCount_{i}": "0" for i in range(8)}
    reagent |= {"Reagent_0": "4364", "ReagentCount_0": "3", "Reagent_1": "2589", "ReagentCount_1": "1"}
    recipes, parts = client_world.recipes(abilities, effects, [reagent], {202: 202})
    assert recipes == [(3931, 202, 90, 105, 4365, 2)]
    assert parts == [(3931, 4364, 3), (3931, 2589, 1)]


def test_mounts_and_names_take_german_text():
    english = [{"ID": "6", "SourceSpellID": "458", "Name_lang": "Brown Horse", "SourceText_lang": ""}]
    german = [{"ID": "6", "Name_lang": "Braunes Pferd", "SourceText_lang": ""}]
    assert client_world.mounts(english, german) == [(458, "Brown Horse", "Braunes Pferd", None, None)]
    assert client_world.names([{"ID": "4", "Name_lang": "Bear"}], [{"ID": "4", "Name_lang": "Bär"}],
                              "Name_lang", "family") == [("family", 4, "Bear", "Bär")]


def armor_spell(spell_id, mask):
    return spell(spell_id, [(60, 0, 0, 0)]) | {"EquippedItemClass": 4, "EquippedItemSubClassMask": mask}


def test_class_armor_from_start_spells_and_trainers():
    spells = {9078: armor_spell(9078, 2), 8737: armor_spell(8737, 8), 750: armor_spell(750, 16),
              9116: armor_spell(9116, 64), 196: spell(196, [(60, 0, 0, 0)]) | {"EquippedItemClass": 2,
                                                                            "EquippedItemSubClassMask": 1}}
    start = [{"class": 1, "Spell": 9078}, {"class": 1, "Spell": 8737}, {"class": 1, "Spell": 9116},
             {"class": 1, "Spell": 196}, {"class": 8, "Spell": 9078}]
    # Plattenpanzer beim Kriegerlehrer ab 40, ein Lehrer ohne Klasse zählt nicht.
    trainer = [(5, 750, "Plate Mail", None, 1000, 0, 0, 40, "warrior"), (6, 750, "Plate Mail", None, 0, 0, 0, 40, None)]
    assert cmangos_world.class_armor_rows(start, trainer, spells) == [
        ("mage", "cloth", 1), ("warrior", "cloth", 1), ("warrior", "mail", 1), ("warrior", "plate", 40),
        ("warrior", "shield", 1)]


def test_gm_and_placeholder_items_are_skipped():
    assert cmangos_world.real_item({"Quality": 4, "name": "Helm of Might"})
    assert not cmangos_world.real_item({"Quality": 6, "name": "The Twin Blades of Azzinoth"})
    assert not cmangos_world.real_item({"Quality": 1, "name": "[PH] Shining Dawn Cap"})
