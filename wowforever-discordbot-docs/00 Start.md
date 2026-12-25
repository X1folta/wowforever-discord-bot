---
tags:
  - typ/uebersicht
---

# WoW-Forever-Wissensbot

Discord-Bot, der Fragen zu World of Warcraft: Forever auf Deutsch und Englisch aus geprüften Daten beantwortet. Das Projekt dient einem Freundeskreis und als Portfolio für AI-Engineering.

## Einstieg
- [[Systemüberblick]]: Bausteine und ihr Zusammenspiel
- [[Abfrage-Ablauf]]: Was bei `/frag` passiert
- [[Ingest-Ablauf]]: Wie Daten in die Datenbank kommen
- [[Datenmodell]]: Tabellen und Views
- [[Betrieb und Deployment]]: Starten, deployen, prüfen
- [[Projektstand]]: Meilensteine und offene Punkte
- [[Fehler und Lehren]]: Echte Fehler und ihre Ursachen
- [[Tag-System]]: Wie die Notizen getaggt sind

## Dateien
**Ingest:** [[questiedb_export.lua]], [[export_questiedb.sh]], [[documents.py]], [[run.py]], [[facts.py]], [[wiki_links.py]], [[areas.py]], [[wiki_text.py]], [[client_world.py]], [[client_factions.py]], [[ingest-graph.py]], [[versions.py]], [[reembed.py]], [[local_update.sh]]

**Abfrage:** [[graph.py]], [[corrections.py]], [[commands.py]], [[places.py]], [[retrieval.py]], [[sql_tools.py]], [[llm.py]], [[links.py]], [[cards.py]], [[item_cards.py]], [[gear_intent.py]], [[provenance.py]], [[encoder.py]], [[items.py]], [[names.py]]

**Wissensgraph:** [[kg.py]], [[kg_queries.py]], [[factions.py]], [[mcp_server.py]]

**Discord:** [[bot-main.py]], [[bot-messages.py]], [[item_view.py]], [[graph_review.py]], [[steward_flow.py]], [[progress.py]]

**Grundlagen:** [[config.py]], [[agent_runs.py]], [[db-init.py]], [[schema.sql]]

**Betrieb und Tests:** [[Dockerfile]], [[docker-compose.yml]], [[deploy.sh]], [[fetch_model.sh]], [[ci_deploy.sh]], [[ci.yml]], [[deploy.yml]], [[recent_runs.sh]], [[run_eval.py]], [[goldset.py]], [[goldset.jsonl]], [[Testsuite]]

## Konzepte
[[Hybrid-Suche]], [[Reciprocal Rank Fusion]], [[Text-to-SQL-Absicherung]], [[Hash-basierter Ingest]], [[Strukturierte Ausgaben]], [[LangGraph-Zustandsgraph]], [[Prompt Injection]], [[Discord-Interaktionen]], [[Quellenstatus]], [[Ortsprüfung]], [[Bestätigte Fakten]], [[Evaluation mit Goldset]], [[Embeddings mit bge-m3]], [[Agent-Läufe und Budget]], [[Freigabe mit Interrupt]], [[Wissensgraph]], [[Herkunft und Vertrauen]], [[Knowledge-MCP-Server]], [[Angreifbarkeit nach Fraktion]]

## Entscheidungen
[[ADR-001 Wowhead-Daten ausschliessen]], [[ADR-002 Haiku als Start-LLM]], [[ADR-003 Suchtext und Fakten trennen]], [[ADR-004 Wiki-Seiten nach Version wählen]], [[ADR-005 Ausführung im isolierten Container]], [[ADR-006 Volltextsuche statt echtem BM25]], [[ADR-007 Orte im Code auflösen]], [[ADR-008 Wiki-Text mit Versionsgewicht]], [[ADR-009 Fakten nur nach Admin-Freigabe]], [[ADR-010 Wissen und Nutzerdaten trennen]], [[ADR-011 Dropchancen aus CMaNGOS]], [[ADR-012 Spielwerte aus Client und CMaNGOS]], [[ADR-013 Projektregeln als Hooks und Skill]], [[ADR-014 Goldset-Prüfungen mit Alternativen]], [[ADR-015 Agent-Läufe mit Protokoll und Tagesbudget]], [[ADR-016 Verwalter als Graph mit Freigabe]], [[ADR-017 Eigene Wiederholungen statt SDK]], [[ADR-018 Schrittanzeige statt Token-Streaming]], [[ADR-019 Unsicherheit in der Antwort ausweisen]], [[ADR-020 Quellenvorrang und Herkunft pro Zeile]], [[ADR-021 Wissensgraph in Postgres]], [[ADR-022 Feste Graph-Muster statt freier Abfragen]], [[ADR-023 Knowledge-MCP-Server per stdio]], [[ADR-024 Angreifbarkeit aus Fraktionsdaten]], [[ADR-025 Farmorte eines Gegenstands als eigenes Muster]], [[ADR-026 Goldset Version 3 mit Graph-Fällen]], [[ADR-027 Spur pro Frage in agent_runs]], [[ADR-028 Farmzonen nach Stück pro 100 Kills]], [[ADR-029 Vorkommen als Spawnpunkte pro Zone]], [[ADR-030 Benötigte Stufe und Itemlevel getrennt nennen]], [[ADR-031 Goldset Version 4 mit Farm- und Itemfällen]], [[ADR-032 Graph lokal bauen und auf dem Server freigeben]], [[ADR-033 Owner bestätigter Fakten]], [[ADR-034 Schattentabellen und Tausch per SQL]], [[ADR-035 Drift bestätigter Fakten]], [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]], [[ADR-037 Client-Tabellen im Graph-Dump]], [[ADR-038 CI und manuelles Deployment mit GitHub Actions]], [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]], [[ADR-040 Modell als echte Dateien statt Hub-Cache]], [[ADR-041 Nachfragen aus dem gespeicherten Graph-Ergebnis]], [[ADR-042 Ausrüstung einer Instanz als festes Muster]], [[ADR-043 Itemkarten aus IDs statt aus dem Antworttext]], [[ADR-044 Itemkarten ohne Classic-Werte]], [[ADR-045 Gearfragen im Code erkennen]]
