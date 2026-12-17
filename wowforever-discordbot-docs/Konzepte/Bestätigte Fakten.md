---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/sicherheit
  - thema/llm
  - meilenstein/m2
---

# Bestätigte Fakten

Menschen können den Bot korrigieren, ohne dass ein Nutzer ihn manipulieren kann. Grund: [[ADR-009 Fakten nur nach Admin-Freigabe]].

1. Jemand nutzt `/melden`. Ähnliche Meldungen werden zusammengezählt.
2. Ab zwei Personen meldet der Bot, dass nur noch ein Admin fehlt, und schreibt optional in einen Admin-Kanal.
3. Ein Admin nutzt `/bestaetigen` und kann die Aussage neu formulieren, oder `/ablehnen`.
4. Der Fakt gilt sofort auf allen Routen und geht anderen Quellen vor. Die Antwort weist ihn aus.

Bestätigte Aussagen liegen in `confirmed_facts`, siehe [[corrections.py]] und [[commands.py]].

## Bezug auf eine Entität
`/bestaetigen` und `/korrektur` haben den optionalen Parameter `entitaet`, etwa `npc:10200`. Der Bot prüft Form und Existenz im Graphen und speichert ihn in `confirmed_facts.entity_id`. Nur solche Fakten werden beim Bestätigen sofort und bei jedem Graph-Update auf dem Server im [[Wissensgraph]] Knoten `fact:<id>` mit einer Kante `describes`, siehe [[ADR-020 Quellenvorrang und Herkunft pro Zeile]].

## Drift
Ändern sich bei einem Graph-Update die Daten zum Ziel eines Fakts, entsteht eine Prüfaufgabe. Ein Admin behält den Fakt oder nimmt ihn zurück, siehe [[ADR-035 Drift bestätigter Fakten]].

## Owner
Beim Bestätigen speichert der Bot den Anzeigenamen des Admins in `author_name`, die Discord-ID bleibt intern. Faktknoten tragen ihn als `owner`, siehe [[ADR-033 Owner bestätigter Fakten]].
