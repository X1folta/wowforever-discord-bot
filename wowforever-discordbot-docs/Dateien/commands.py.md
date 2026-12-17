---
tags:
  - typ/datei
  - schicht/discord
  - thema/sicherheit
  - meilenstein/m2
code: "src/wowbot/bot/commands.py"
---

# commands.py

Discord-Commands zu [[Bestätigte Fakten]]. `/melden` darf jeder, `/meldungen`, `/bestaetigen`, `/ablehnen`, `/korrektur`, `/fakten`, `/fakt_entfernen`, `/drift` und `/fakt_behalten` nur Admins.

`/drift` listet offene Prüfaufgaben aus Graph-Updates, `/fakt_behalten` schliesst sie für einen Fakt, `/fakt_entfernen` schliesst sie mit der Rücknahme, siehe [[ADR-035 Drift bestätigter Fakten]].

`/bestaetigen` und `/korrektur` nehmen optional `entitaet` an, etwa `npc:10200`. `checked_entity` lehnt falsche Formen und unbekannte Knoten mit einem Hinweis ab, siehe [[Bestätigte Fakten]].

`/datenstand` aus [[graph_review.py]] zeigt allen Quellversionen, letztes Graph-Update und offene Prüfaufgaben.

`/protokoll` zeigt Admins die letzten Agent-Läufe mit Status und Kosten, siehe [[Agent-Läufe und Budget]].

Antworten sind nur für die aufrufende Person sichtbar. Die Rechte stehen doppelt: Discord blendet die Commands aus, und `is_admin` prüft im Code, weil Serverbetreiber Command-Rechte umstellen können.
