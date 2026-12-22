---
tags:
  - typ/datei
  - schicht/discord
  - thema/graph
  - thema/sicherheit
  - meilenstein/m5
code: "src/wowbot/bot/graph_review.py"
---

# bot/graph_review.py

Bericht und Freigabe eines Graph-Updates in Discord, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]] und [[ADR-034 Schattentabellen und Tausch per SQL]].

- `review_pending`: für jeden Lauf in `held` ohne Bericht das Goldset mit den Graph-Fällen innerhalb von `budget`, dann der Bericht mit den Knöpfen Freigeben und Ablehnen. Bei erreichter Monatsgrenze kommt der Bericht ohne Goldset, siehe [[ADR-036 Goldset vor der Freigabe eines Graph-Updates]].
- `format_report`: Quellversionen vorher und nachher, Zeilen mit neu, gelöscht und geändert, Warnung über 5 % gelöschte Knoten oder Kanten, Fakten ohne Owner, „Fakten ohne Bezug: N“ für aktive Fakten ohne `entity_id` (fehlt bei Berichten von vor dem Zähler), Drift und Goldset mit Rückschritten, Wiederholungen und Fehlschlägen ohne Wiederholung
- `UpdateButton`: Knopf `kgupdate:(ok|no|undo):<id>` ohne Frist, nach einem Neustart weiter aktiv. Nur Admins entscheiden, `decide` ruft Tausch, Ablehnung oder Rücknahme auf. Danach bearbeitet der Bot die Nachricht: `with_decision` hängt „Freigegeben von <Name>“ fett an und kürzt einen zu langen Bericht in der Mitte, damit Überschrift mit Lauf-ID und Entscheidung in den 2000 Zeichen bleiben. Vorher schnitt `[-2000:]` den Anfang ab.
- `UpdateStore`: ruft die synchronen Funktionen aus [[graph_update.py]] mit autocommit in einem Thread auf, nach Tausch und Rücknahme folgt `VACUUM (ANALYZE)`
- `status_command`: `/datenstand` mit Quellversionen des angewendeten Stands, letztem Lauf und offenen Prüfaufgaben, für alle sichtbar und nur für die aufrufende Person

Die Schleife `review_graph_updates` in [[bot-main.py]] ruft `review_pending` alle zwei Minuten auf und schreibt in den Kanal aus `REPORT_CHANNEL_ID`.
