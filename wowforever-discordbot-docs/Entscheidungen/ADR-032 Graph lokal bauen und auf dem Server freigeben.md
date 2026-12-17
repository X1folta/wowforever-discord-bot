---
tags:
  - typ/entscheidung
  - schicht/ingest
  - schicht/betrieb
  - thema/graph
  - meilenstein/m5
---

# ADR-032 Graph lokal bauen und auf dem Server freigeben

**Kontext:** Die Build-Spec für regelmässige Updates sah vor, dass sich der [[Wissensgraph]] auf dem Server selbst aktualisiert, sobald QuestieDB oder CMaNGOS neue Daten haben. Die Bestandsaufnahme vor dem Bau sprach dagegen:
- Speicher: Der Graph-Ingest hält den neuen und den alten Graphen gleichzeitig in Python. Gemessen lokal rund 1,9 GB in der Spitze bei 53.011 Knoten und 882.068 Kanten. Der Server hat 4 GB, Bot und Embedding-Modell belegen den grössten Teil.
- GPU und Modell: Wiki-Text und Lore brauchen die GPU. Auch der QuestieDB-Ingest embeddet jede geänderte Entität mit bge-m3, ein zweites Modell neben dem Bot passt nicht in den Speicher. Der QuestieDB-Export läuft zudem in einem eigenen Lua-Container.
- CMaNGOS: Der Gesamt-Dump `Full_DB` im Repo classic-db hat sich seit dem 17.01.2024 nicht geändert, das ist unser fester Commit. Neue Daten erscheinen dort nur als einzelne MySQL-Updates.
- Faktknoten: Der Graph entstand lokal aus der lokalen `confirmed_facts`. Beim Einspielen auf dem Server fielen dessen Faktknoten weg.

**Entscheidung:**
- Lokal baut ein Befehl alles: QuestieDB aktualisieren und exportieren, Ingest mit Embeddings, Client-Daten, CMaNGOS, Graph und Dumps. Jeder Dump bekommt ein Manifest mit den Quellversionen: QuestieDB-Commit, CMaNGOS-Commit, für wago.tools Abrufdatum und Hash der CSVs. Umgesetzt in [[local_update.sh]] und [[versions.py]].
- Der Graph-Ingest schreibt keine Faktknoten mehr. Sie entstehen auf dem Server aus dessen `confirmed_facts`.
- CMaNGOS bleibt auf dem festen Commit, neue Versionen werden nicht erkannt.
- Auf dem Server laufen Prüfung und Tausch als SQL, ohne Graph im Python-Speicher. Ein Admin gibt im Discord frei, erst dann wird getauscht.
- Jeder Lauf steht in `ingest_runs`: `running` beim Einspielen und Prüfen, `held` beim Warten auf die Freigabe, dann `approved` und `applied` oder `rejected`, bei einem Fehler `failed`, nach dem Zurücknehmen `rolled_back`. Erlaubte Wechsel prüfen [[graph_update.py]] und ein Trigger in [[schema.sql]]. Ein eindeutiger Teilindex lässt höchstens einen offenen Lauf zu.

**Abweichungen von der Spec:**
- Kein Ingest auf dem Server, kein Updater-Container und kein Timer. Ein Update beginnt mit dem Einspielen eines lokal gebauten Dumps.
- Die Freigabe läuft über einen eigenen Knopf ohne Frist, nicht über den Verwalter-Ablauf. Dessen Vorschläge plant das Modell, und sie verfallen nach 300 Sekunden, siehe [[ADR-016 Verwalter als Graph mit Freigabe]].
- Die Wiki-Embeddings bleiben ein lokaler Schritt wie bisher.

Code: `src/wowbot/graph_update.py`, `src/wowbot/db/schema.sql`, Tests in `tests/test_graph_update.py`, `tests/test_graph_update_db.py`
