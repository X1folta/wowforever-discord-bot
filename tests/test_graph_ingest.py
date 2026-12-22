from dataclasses import fields, replace

from wowbot.factions import Faction, Template
from wowbot.ingest.graph import (
    PET_NOTE, READ_SQL, SourceData, build, invisible_npcs, plan_changes, read_nameless, rows_of,
)
from wowbot.kg import NodeType, Relation, Source, Trust


def data(**changes) -> SourceData:
    base = SourceData(
        entities=[
            ("npc", 10200, "Rak'shiri", "Rak'shiri",
             {"minLevel": 57, "maxLevel": 57, "rank": 4, "zoneID": 618, "minLevelHealth": 3758, "factionID": 189,
              "spawns": {"618": [[51.1, 10.8]]}, "npcDrops": None}, "c1"),
            ("npc", 7, "Trainer", None, {"spawns": {"12": [[1, 1], [2, 2]]}, "factionID": 189}, "c1"),
            ("npc", 8, "Forever Mob", None, {"factionID": 99999}, "c1"),
            ("npc", 9, "Guard", None, {"factionID": 57}, "c1"),
            ("quest", 100, "First", "Erste", {"startedBy": [[10200], None, None], "finishedBy": [[7]],
                                             "objectives": [[[10200]], None, [[4580]]]}, "c1"),
            ("quest", 101, "Second", "Zweite", {"preQuestSingle": [100], "nextQuestInChain": 102,
                                               "startedBy": [[], [], [4581]]}, "c1"),
            ("quest", 102, "Third", None, {"preQuestGroup": [100, 101]}, "c1"),
            ("item", 4580, "Sabertooth Fang", "Säblerfangzahn",
             {"npcDrops": [10200], "vendors": [7], "questRewards": [101]}, "c1"),
            ("item", 4581, "Old Name", None, {}, "c1"),
        ],
        quest_rewards=[(101, 4580)],
        client_items=[(4581, "Patch of Fine Fur", "Feiner Fellflicken", 1, 1, 0), (9999, "Only Client", None, 2, 5, 1)],
        zones=[(618, "Winterspring"), (12, "Elwynn Forest")],
        areas=[(618, "Winterspring", "Winterquell", 0), (87, "Goldshire", "Goldhain", 12), (12, "Elwynn Forest", "Wald von Elwynn", 0)],
        families=[(2, "Cat", "Katze")],
        spell_names={3000: ("Bolt of Cloth", "Stoffballen")},
        cm_npcs=[(10200, 2, True)],
        creatures={10200: {"MinMeleeDmg": 347.0, "MaxMeleeDmg": 447.0, "Armor": 3380,
                           "MeleeBaseAttackTime": 1500, "MinLevelHealth": 3758}},
        drop_chances=[(4580, "npc", 10200, 12.5, False, 1, 1), (4580, "skinning", 10200, 40.0, False, 1, 2),
                      (4580, "npc", 55555, 3.0, False, 1, 1)],
        reagents=[(3000, 4581, 2)],
        recipes=[(3000, 9999, 1)],
        trainer_spells=[(7, 3000, "Bolt of Cloth", 100, 10)],
        item_teaches=[],
        unit_flags={10200: 0x1000, 7: 0x2 | 0x100},
        faction_templates={1: Template(1, 3, 2, 12, (), ()), 2: Template(2, 5, 4, 10, (), ()),
                           3: Template(3, 3, 2, 12, (), ()), 4: Template(4, 3, 2, 12, (), ()),
                           5: Template(5, 5, 4, 10, (), ()), 6: Template(6, 5, 4, 10, (), ()),
                           115: Template(8, 3, 2, 12, (), ()), 116: Template(9, 5, 4, 10, (), ()),
                           57: Template(47, 3, 2, 12, (), ()), 189: Template(7, 0, 0, 0, (), ())},
        factions={47: Faction(20, (73, 1309324210, 4, 0), (0, 0, 0, 0), (17, 6, 17, 17))},
        cmangos_version="cm1",
    )
    return replace(base, **changes)


def by_key(edges):
    return {edge.key: edge for edge in edges}


def test_node_ids_are_stable():
    first, second = build(data()), build(data())
    assert sorted(n.id for n in first.nodes) == sorted(n.id for n in second.nodes)
    assert {"npc:10200", "quest:100", "item:4580", "zone:618", "family:2", "spell:3000"} <= {n.id for n in first.nodes}


def test_ingest_is_idempotent():
    graph = build(data())
    nodes, edges, skipped = rows_of(graph)
    first = plan_changes({}, {}, graph)
    assert first.node_inserts and first.edge_inserts
    second = plan_changes(nodes, edges, build(data()), skipped)
    assert second.empty


def test_changed_value_updates_only_that_row():
    nodes, edges, _ = rows_of(build(data()))
    changed = data(families=[(2, "Cat", "Raubkatze")])
    plan = plan_changes(nodes, edges, build(changed))
    assert [row[0] for row in plan.node_updates] == ["family:2"]
    assert not plan.node_inserts and not plan.node_deletes and not plan.edge_inserts and not plan.edge_updates


def test_removed_source_row_deletes_edge():
    nodes, edges, _ = rows_of(build(data()))
    plan = plan_changes(nodes, edges, build(data(reagents=[])))
    assert plan.edge_deletes == [("item:4581", "reagent_of", "spell:3000", "client")]


def test_edge_unique_per_source():
    edges = by_key(build(data()).edges)
    assert ("npc:10200", "drops", "item:4580", "questie") in edges
    assert ("npc:10200", "drops", "item:4580", "cmangos") in edges


def test_drop_chances_keep_every_way():
    edge = by_key(build(data()).edges)[("npc:10200", "drops", "item:4580", "cmangos")]
    assert edge.props["chances"] == [
        {"via": "npc", "chance_percent": 12.5, "min_count": 1, "max_count": 1, "quest_only": False},
        {"via": "skinning", "chance_percent": 40.0, "min_count": 1, "max_count": 2, "quest_only": False},
    ]


def test_source_priority_on_merge():
    node = {n.id: n for n in build(data()).nodes}["item:4581"]
    assert (node.name_en, node.name_de, node.source) == ("Patch of Fine Fur", "Feiner Fellflicken", Source.CLIENT)
    assert node.props["other_names"] == {"questie": {"en": "Old Name", "de": None}}


def test_zone_name_prefers_client():
    node = {n.id: n for n in build(data()).nodes}["zone:618"]
    assert (node.name_de, node.source) == ("Winterquell", Source.CLIENT)


def test_pet_stats_stored_with_source():
    node = {n.id: n for n in build(data()).nodes}["npc:10200"]
    stats = node.props["pet_stats"]
    assert stats == {"attack_speed_s": 1.5, "damage_min": 347.0, "damage_max": 447.0, "armor": 3380,
                     "health": 3758, "source": "cmangos", "note": PET_NOTE}
    family = by_key(build(data()).edges)[("npc:10200", "pet_family", "family:2", "cmangos")]
    assert family.props == {"tameable": True}


def test_npc_attackable_by_from_client_factions_and_cmangos_flags():
    nodes = {n.id: n for n in build(data()).nodes}
    assert nodes["npc:10200"].props["attackable_by"] == {"value": "both", "source": "client"}
    assert nodes["npc:9"].props["attackable_by"] == {"value": "horde", "source": "client"}
    # Sperrflags aus CMaNGOS gelten für alle, egal was das Template sagt.
    assert nodes["npc:7"].props["attackable_by"] == {"value": "none", "source": "cmangos"}
    # Template nicht im Client: unbekannt, kein Feld.
    assert "attackable_by" not in nodes["npc:8"].props
    assert nodes["npc:9"].props["faction_template"] == 57


def test_invisible_npcs_come_from_their_base_auras():
    spells = [{"Id": 16380, "EffectApplyAuraName1": 18, "EffectApplyAuraName2": 0, "EffectApplyAuraName3": 0},
              {"Id": 18950, "EffectApplyAuraName1": 19, "EffectApplyAuraName2": 0, "EffectApplyAuraName3": 0},
              {"Id": 500, "EffectApplyAuraName1": 0, "EffectApplyAuraName2": 0, "EffectApplyAuraName3": 18}]
    addons = [{"entry": 3617, "auras": "16380"}, {"entry": 1, "auras": "18950"}, {"entry": 2, "auras": "18950 500"},
              {"entry": 3, "auras": None}, {"entry": 4, "auras": ""}]
    # 18950 erkennt Unsichtbares, macht aber nicht unsichtbar.
    assert invisible_npcs(addons, spells) == {3617, 2}


def test_invisible_npc_is_marked_on_its_node():
    nodes = {n.id: n for n in build(data(invisible=frozenset({9}))).nodes}
    assert nodes["npc:9"].props["invisible"] is True
    assert "invisible" not in nodes["npc:10200"].props


def test_source_version_from_each_source():
    graph = build(data())
    nodes, edges = {n.id: n for n in graph.nodes}, by_key(graph.edges)
    assert nodes["npc:10200"].source_version == "c1"
    assert edges[("npc:10200", "spawns_in", "zone:618", "questie")].source_version == "c1"
    assert edges[("npc:10200", "drops", "item:4580", "cmangos")].source_version == "cm1"
    assert edges[("npc:7", "teaches", "spell:3000", "cmangos")].source_version == "cm1"
    # Client und Questie-Zonen liefern keine Version, das Feld bleibt leer.
    assert nodes["zone:618"].source_version is None
    assert edges[("item:4581", "reagent_of", "spell:3000", "client")].source_version is None
    assert edges[("quest:101", "rewards_item", "item:4580", "questie")].source_version is None


def test_unversioned_rows_counted_per_source():
    counts = build(data()).unversioned()
    assert counts["nodes"]["client"] >= 1 and counts["edges"]["client"] == 3
    # Questie ohne Version: nur die Belohnung aus entities.facts.
    assert counts["edges"]["questie"] == 1 and "confirmed" not in counts["nodes"]
    assert "cmangos" not in counts["edges"]


def test_new_source_version_updates_row():
    nodes, edges, skipped = rows_of(build(data()))
    plan = plan_changes(nodes, edges, build(data(cmangos_version="cm2")), skipped)
    assert plan.edge_updates and all(row[3] == "cmangos" for row in plan.edge_updates)
    assert not plan.node_updates and not plan.edge_inserts


def test_quest_relations():
    edges = by_key(build(data()).edges)
    expected = [
        ("npc:10200", "starts_quest", "quest:100"), ("item:4581", "starts_quest", "quest:101"),
        ("npc:7", "ends_quest", "quest:100"), ("quest:101", "requires_quest", "quest:100"),
        ("quest:102", "requires_quest", "quest:101"), ("quest:101", "next_quest", "quest:102"),
        ("npc:10200", "objective_of", "quest:100"), ("item:4580", "objective_of", "quest:100"),
        ("quest:101", "rewards_item", "item:4580"),
    ]
    for src, rel, dst in expected:
        assert (src, rel, dst, "questie") in edges
    assert edges[("quest:101", "requires_quest", "quest:100", "questie")].props == {"mode": "any"}
    assert edges[("quest:102", "requires_quest", "quest:100", "questie")].props == {"mode": "all"}


def test_world_relations():
    edges = by_key(build(data()).edges)
    assert edges[("npc:7", "spawns_in", "zone:12", "questie")].props == {"count": 2}
    assert ("item:4580", "sold_by", "npc:7", "questie") in edges
    assert ("zone:87", "part_of_zone", "zone:12", "client") in edges
    assert edges[("item:4581", "reagent_of", "spell:3000", "client")].props == {"count": 2}
    assert ("spell:3000", "creates", "item:9999", "client") in edges
    assert edges[("npc:7", "teaches", "spell:3000", "cmangos")].props == {"cost_copper": 100, "required_level": 10}


def test_skipped_edges_recorded():
    graph = build(data())
    ids = {n.id for n in graph.nodes}
    assert all(e.src in ids and e.dst in ids for e in graph.edges)
    skipped = {entry.key: entry for entry in graph.skipped}
    drop = skipped[("npc:55555", "drops", "item:4580", "cmangos")]
    assert (drop.reason, drop.missing) == ("missing_node", ("npc:55555",))
    assert graph.skipped_by_reason() == {"missing_node": 1}
    nodes, edges, recorded = rows_of(graph)
    assert plan_changes({}, {}, graph).skipped_inserts
    assert plan_changes(nodes, edges, build(data()), recorded).empty


def test_edge_to_a_nameless_questie_row_has_its_own_reason():
    graph = build(data(nameless=frozenset({"npc:55555"})))
    drop = {entry.key: entry for entry in graph.skipped}[("npc:55555", "drops", "item:4580", "cmangos")]
    assert (drop.reason, drop.missing) == ("nameless_node", ("npc:55555",))
    assert graph.skipped_by_reason() == {"nameless_node": 1}


def test_nameless_rows_come_from_the_questie_export(tmp_path):
    (tmp_path / "forever_npc.jsonl").write_text(
        '{"id": 1, "name": "Waypoint (Only GM can see it)"}\n{"id": 2}\n{"id": 3, "name": "Hogger"}\n',
        encoding="utf-8")
    (tmp_path / "forever_item.jsonl").write_text('{"id": 7, "name": ""}\n', encoding="utf-8")
    assert read_nameless(tmp_path) == {"npc:1", "npc:2", "item:7"}

def test_graph_ingest_builds_no_fact_nodes():
    # Faktknoten entstehen auf dem Server aus dessen confirmed_facts, siehe ADR-032.
    graph = build(data())
    assert not [n for n in graph.nodes if n.type is NodeType.FACT or n.source is Source.CONFIRMED]
    assert not [e for e in graph.edges if e.rel is Relation.DESCRIBES or e.source is Source.CONFIRMED]
    assert "facts" not in {f.name for f in fields(SourceData)}
    assert not [sql for sql in READ_SQL.values() if "confirmed_facts" in sql]


def test_trust_comes_from_source():
    edges = by_key(build(data()).edges)
    assert edges[("npc:10200", "drops", "item:4580", "cmangos")].trust is Trust.GAME_DATA
    assert all(e.rel in Relation for e in edges.values())


def test_negative_pre_quest_group_still_required():
    # Questie: negative Einträge sind Pflicht, nur ohne exclusiveTo-Prüfung.
    quest = ("quest", 103, "Orb", None, {"preQuestGroup": [101, -100]}, "c1")
    edges = by_key(build(data(entities=data().entities + [quest])).edges)
    assert edges[("quest:103", "requires_quest", "quest:100", "questie")].props == {"mode": "all", "exclusive_check": False}
    assert edges[("quest:103", "requires_quest", "quest:101", "questie")].props == {"mode": "all"}
