---
tags:
  - typ/entscheidung
  - schicht/ingest
  - schicht/betrieb
  - thema/graph
  - meilenstein/m5
---

# ADR-037 Client-Tabellen im Graph-Dump

**Kontext:** Der Graph-Ingest liest `client_items`, `client_names`, `client_recipes` und `client_recipe_reagents`. Nach [[ADR-032 Graph lokal bauen und auf dem Server freigeben]] entsteht der Graph auf dem PC, der Graph-Dump enthielt aber nur den Graphen und die Fraktionstabellen. Vor dem ersten Deployment brachte wago.tools neuere Daten: lokal 34.232 statt 33.526 Namen und 19.466 statt 19.307 Items. Der neue Graph kannte damit Items, die Text-to-SQL und die Itemerkennung nicht kannten. Abhilfe war, [[client_world.py]] und `client_items` auf dem Server erneut laufen zu lassen. Das widerspricht dem Grundsatz, dass auf dem Server kein Ingest läuft, und kann einen anderen Stand von wago.tools holen als der Graph.

**Entscheidung:**
- Der Graph-Dump enthält zusätzlich `client_items`, `client_names`, `client_recipes`, `client_recipe_reagents`, `client_mounts` und `client_maps`. Sie landen wie der Graph in `kg_next` und werden in derselben Transaktion getauscht und zurückgenommen, siehe [[ADR-034 Schattentabellen und Tausch per SQL]]. `client_mounts` und `client_maps` liest der Graph nicht, sie kommen aus demselben Lauf von [[client_world.py]] und sollen zum selben Stand gehören.
- Die Liste steht als `GRAPH_TABLES` in [[graph_update.py]]. `db_dump.sh` und `db_update_graph.sh` führen sie selbst, ein Test prüft, dass sie übereinstimmen.
- Eine leere Pflichttabelle im Schattengraphen setzt den Lauf auf `failed`, sonst würde der Tausch sie auf dem Server leeren. Pflicht sind `kg_nodes`, die Fraktions- und die Client-Tabellen. Das trifft auch Dumps von vor dieser Entscheidung, sie enthalten die Client-Tabellen nicht.
- Für Tabellen ohne Zeilenvergleich gilt die Warnung über 5 % aus der Zahl der Zeilen: weniger Zeilen in `kg_next` als live zählen als gelöscht.

**Folgen:**
- Der Bericht im Discord nennt die Zeilen jeder Client-Tabelle vorher und nachher.
- Die Quellversionen von wago.tools im Manifest gehören jetzt zu Daten, die mit auf den Server kommen.
- `kg_prev` hält auch die alten Client-Tabellen, rund 65.000 Zeilen mehr.
- [[client_world.py]] und `client_items` laufen nur noch lokal. Läuft einer davon trotzdem auf dem Server, überschreibt das nächste Update den Stand.

Code: `src/wowbot/graph_update.py`, `scripts/db_dump.sh`, `scripts/db_update_graph.sh`, Tests in `tests/test_graph_update.py`, `tests/test_graph_update_db.py`
