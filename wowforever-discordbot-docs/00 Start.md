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
- [[Fragenkatalog]]: Einstieg für Interviewfragen
- [[Tag-System]]: Wie die Notizen getaggt sind

## Dateien
**Ingest:** [[questiedb_export.lua]], [[export_questiedb.sh]], [[documents.py]], [[run.py]], [[facts.py]], [[wiki_links.py]], [[areas.py]], [[wiki_text.py]]

**Abfrage:** [[graph.py]], [[corrections.py]], [[commands.py]], [[places.py]], [[retrieval.py]], [[sql_tools.py]], [[llm.py]], [[links.py]], [[cards.py]], [[provenance.py]], [[embeddings.py]]

**Discord:** [[bot-main.py]], [[bot-messages.py]]

**Grundlagen:** [[config.py]], [[db-init.py]], [[schema.sql]]

**Betrieb und Tests:** [[Dockerfile]], [[docker-compose.yml]], [[deploy.sh]], [[run_eval.py]], [[goldset.jsonl]], [[Testsuite]]

## Konzepte
[[Hybrid-Suche]], [[Reciprocal Rank Fusion]], [[Text-to-SQL-Absicherung]], [[Hash-basierter Ingest]], [[Strukturierte Ausgaben]], [[LangGraph-Zustandsgraph]], [[Prompt Injection]], [[Discord-Interaktionen]], [[Quellenstatus]], [[Ortsprüfung]], [[Bestätigte Fakten]], [[Evaluation mit Goldset]], [[Embeddings mit bge-m3]]

## Entscheidungen
[[ADR-001 Wowhead-Daten ausschliessen]], [[ADR-002 Haiku als Start-LLM]], [[ADR-003 Suchtext und Fakten trennen]], [[ADR-004 Wiki-Seiten nach Version wählen]], [[ADR-005 Ausführung im isolierten Container]], [[ADR-006 Volltextsuche statt echtem BM25]], [[ADR-007 Orte im Code auflösen]], [[ADR-008 Wiki-Text mit Versionsgewicht]], [[ADR-009 Fakten nur nach Admin-Freigabe]]
