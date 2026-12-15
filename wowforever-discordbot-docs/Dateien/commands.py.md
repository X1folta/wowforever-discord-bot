---
tags:
  - typ/datei
  - schicht/discord
  - thema/sicherheit
  - meilenstein/m2
code: "src/wowbot/bot/commands.py"
---

# commands.py

Discord-Commands zu [[Bestätigte Fakten]]. `/melden` darf jeder, `/meldungen`, `/bestaetigen`, `/ablehnen`, `/korrektur`, `/fakten` und `/fakt_entfernen` nur Admins.

`/bestaetigen` und `/korrektur` nehmen optional `entitaet` an, etwa `npc:10200`. `checked_entity` lehnt falsche Formen und unbekannte Knoten mit einem Hinweis ab, siehe [[Bestätigte Fakten]].

`/protokoll` zeigt Admins die letzten Agent-Läufe mit Status und Kosten, siehe [[Agent-Läufe und Budget]].

Antworten sind nur für die aufrufende Person sichtbar. Die Rechte stehen doppelt: Discord blendet die Commands aus, und `is_admin` prüft im Code, weil Serverbetreiber Command-Rechte umstellen können.
