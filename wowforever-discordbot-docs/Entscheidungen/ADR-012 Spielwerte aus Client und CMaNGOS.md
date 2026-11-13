---
tags:
  - typ/entscheidung
  - schicht/ingest
  - thema/sql
  - meilenstein/m3
---

# ADR-012 Spielwerte aus Client und CMaNGOS

**Kontext:** Auf die Frage nach einem besonderen Bären-Pet in Elwynn sagte der Bot ab, obwohl beide Forever-Bären in der Datenbank standen. Die Ursache war kein Prompt-Fehler: Pro NPC fehlten Tierfamilie und Zähmbarkeit, und der Rang (selten) war gespeichert, aber weder per SQL noch im Suchtext sichtbar. Ein Prompt für Teilantworten hat das Goldset von 0,909 auf 0,855 verschlechtert und wurde verworfen.

**Entscheidung:** Fehlende Spielwerte kommen als strukturierte Tabellen mit SQL-Views, nicht als Fliesstext.
- QuestieDB-Felder, die schon da waren: Rang, NPC-Rolle (Händler, Lehrer, Flugmeister usw.), Koordinaten, Händler pro Item, Qualität, Slot, Bindung.
- Forever-Client: Rezepte, Reagenzien, Mounts, Namen auf Deutsch und Englisch. Enthält neue Forever-Inhalte.
- CMaNGOS (Classic): Zähmbarkeit, Ruf pro Kill, Lehrer, Itemwerte, Rezept-Items, Instanzstufen, Entzaubern und Angeln.

**Folgen:** Kein Neu-Einbetten nötig, alles läuft auf dem VPS. Antworten auf CMaNGOS-Werte tragen einen Classic-Hinweis, Rezepte einen eigenen. Neue Forever-Tiere bleiben ohne Familie und Zähmbarkeit, dafür sind bestätigte Fakten und das Addon gedacht. Goldset mit 16 neuen Fällen: 0,915.

Code: [[client_world.py]], [[cmangos_world.py]], [[cmangos_loot.py]], [[graph.py]], [[sql_tools.py]]
