---
tags:
  - typ/datei
  - schicht/ingest
  - schicht/betrieb
  - thema/graph
  - meilenstein/m5
code: "scripts/local_update.sh"
---

# scripts/local_update.sh

Der ganze lokale Lauf für ein Graph-Update in einem Befehl, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]]:

1. QuestieDB mit `git pull --ff-only` holen und mit [[export_questiedb.sh]] exportieren
2. [[run.py]] mit Embeddings, danach [[facts.py]]
3. [[areas.py]], [[client_world.py]], Items, [[client_factions.py]], [[cmangos_world.py]], [[cmangos_loot.py]]
4. [[ingest-graph.py]], ohne Faktknoten
5. `db_dump.sh wissen` und `db_dump.sh graph`, jeweils mit Manifest der Quellversionen aus [[versions.py]]

Python kommt aus `PYTHON`, sonst aus einem aktiven venv (`VIRTUAL_ENV`), sonst aus `.venv`. Seit [[ADR-039 bge-m3 als ONNX-Modell für Ingest und Suche]] reicht `.venv` auch für die GPU, eine zweite venv ist nicht nötig. CMaNGOS bleibt auf dem festen Commit, fehlt der Dump unter `data/cmangos/`, bricht das Skript vor dem ersten Schritt ab. Die Wiki-Schritte laufen getrennt, weil sie lange dauern und selten Neues bringen.

Aufruf: `scripts/local_update.sh` in Git Bash im Projektordner. Den Pfad zu QuestieDB liest das Skript aus `QUESTIEDB_DIR` in der `.env`, nur diese Zeile, die Datei wird nicht gesourct. Ein Pfad als Argument hat Vorrang und gilt relativ zum Aufrufort.
