---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/llm
  - thema/graph
---

# GraphQuery

Ausgabeformat der Analyse für die Route `graph`: `pattern` (`entity_details`, `quest_chain`, `material_sources`, `item_sources`, `zone_quests`, `compare_to_family`, `instance_gear`), `entity`, `entity_type`, `level_min`, `level_max`, `reward`, `max_depth` und `faction` (`any`, `alliance`, `horde`, nur für `material_sources` und `item_sources`). Nur für `instance_gear`: `player_class` (englisch, sonst `any`), `player_level` (sonst 60) und `slot`. Teil von [[QuestionAnalysis]].

Das Modell füllt nur Werte, `check_query` in [[kg_queries.py]] prüft sie vor der Ausführung, siehe [[ADR-022 Feste Graph-Muster statt freier Abfragen]].

Definiert in [[llm.py]].
