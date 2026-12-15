---
tags:
  - typ/entscheidung
  - schicht/abfrage
  - thema/graph
  - meilenstein/m5
---

# ADR-025 Farmorte eines Gegenstands als eigenes Muster

**Kontext:** Im Live-Test nach dem Deploy liefen „Wo farme ich am besten Felcloth?“ und „Wo farme ich Leinenstoff als Horde?“ nicht über die Farmorte des [[Wissensgraph]]. `material_sources` sucht zuerst ein Rezept, das den genannten Gegenstand herstellt, und liefert die Herkunft seiner Materialien. Für Rohstoffe wie Teufelsstoff oder Leinenstoff gibt es kein solches Rezept, das Ergebnis war leer und die Frage fiel auf die Suche zurück. Die Farmorte waren nur über die Materialien eines Rezepts erreichbar.

**Entscheidung:** Neues Muster `item_sources` in [[kg_queries.py]].
- Es liefert für den genannten Gegenstand selbst Händler, Herstellung, Farmzonen nach Ertrag und einzelne NPCs mit hoher Chance, mit derselben Fraktionsregel wie `material_sources`.
- Beide Muster teilen sich die Abfragen `material_sources` und `farm_spots` über eine gemeinsame Hilfsfunktion.
- Ohne Händler, Herstellung und Farmort ist das Ergebnis leer, die Frage geht wie bei jedem leeren Muster an die Suche.
- Ein eigenes Muster statt eines stillen Rückfalls in `material_sources`, weil „Woher bekomme ich Mondstoff?“ und „Woher bekomme ich die Materialien für Mondstoff?“ verschiedene Fragen sind. Das Modell soll das im Prompt unterscheiden, der `GRAPH_HEADER` beschreibt beide Ergebnisse getrennt.

**Folgen:** Lokal liefert `item_sources` für Teufelsstoff Verwüstete Lande, Teufelswald und Azshara, für Leinenstoff mit Horde Brachland, Westfall und Loch Modan sowie Kogan Forgestone als einzelnen NPC mit `horde`. Jede Abfrage dauerte unter 0,1 s. Ein Test in `test_graph_route.py` stellt sicher, dass jedes Muster aus [[GraphQuery]] einen Ablauf und einen `GRAPH_HEADER` hat.

**Grenzen:**
- Truhen, Behälter und Erzadern zählen nicht als Farmorte, nur NPCs mit Spawn. Dropchancen über alle Quellen bleiben bei SQL.
- Beschworene NPCs mit einem einzigen Spawn, etwa Xorothian Dreadsteed, erscheinen weiter unter den einzelnen NPCs.
- Ob das Modell das Muster wählt, entscheidet der Analyse-Prompt. Das misst erst Goldset Version 3.

Code: [[kg_queries.py]], [[graph.py]], [[llm.py]]
