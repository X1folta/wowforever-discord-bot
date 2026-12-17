---
tags:
  - typ/entscheidung
  - schicht/betrieb
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
---

# ADR-035 Drift bestätigter Fakten

**Kontext:** Bestätigte Fakten gehen allen anderen Quellen vor, siehe [[Bestätigte Fakten]]. Ändern sich bei einem Graph-Update die Daten zu ihrem Ziel, kann ein Fakt veralten oder dem neuen Stand widersprechen. Die Build-Spec verlangt eine Drift-Prüfung mit den Fällen Widerspruch, Lücke und unverändert, ohne dass etwas automatisch überschrieben wird.

**Entscheidung:**
- Bei jedem Lauf vergleicht `record_drift` in [[graph_update.py]] jeden aktiven Fakt mit Bezug mit live und `kg_next` und schreibt eine Zeile pro Fakt in `kg_drift`, verknüpft mit dem Lauf.
- `missing`: das Ziel fehlt in den neuen Daten. `changed`: Knoten oder Kanten des Ziels haben sich inhaltlich geändert, oder das Ziel ist neu. `unchanged`: alles gleich. Faktkanten und eine neue `source_version` allein zählen nicht.
- Offene Prüfaufgaben sind `changed` und `missing` ohne Entscheidung aus Läufen mit Status `held` oder `applied`. Admins sehen sie mit `/drift` und entscheiden mit `/fakt_behalten` oder `/fakt_entfernen`. Gespeichert werden Entscheidung, Admin und Zeitpunkt.
- `/fakt_entfernen` nimmt den Fakt zurück, schliesst seine offenen Prüfaufgaben und löscht Faktknoten und Kanten sofort aus dem laufenden Graphen.

**Abweichung von der Spec:** Statt Widerspruch heisst der Fall `changed` und bedeutet möglicher Widerspruch. Fakten sind Freitext, ob eine Aussage dem neuen Stand widerspricht, lässt sich per SQL nicht feststellen. Die Einordnung ist eine reine Funktion `drift_kind`, ein späterer Abgleich per Modell kann dort ansetzen.

Code: `src/wowbot/graph_update.py`, `src/wowbot/corrections.py`, `src/wowbot/bot/commands.py`, Tests in `tests/test_graph_update.py`, `tests/test_bot.py`, `tests/test_graph_update_db.py`
