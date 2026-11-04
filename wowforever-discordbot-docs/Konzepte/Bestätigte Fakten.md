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
