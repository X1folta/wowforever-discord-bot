---
tags:
  - typ/datei
  - schicht/daten
  - thema/async
  - meilenstein/m1
code: "src/wowbot/db/__init__.py"
---

# db/\_\_init\_\_.py

Datenbank-Hilfen.

| Funktion | Zweck |
|---|---|
| `apply_schema(url)` | Führt [[schema.sql]] idempotent aus |
| `connect(url)` | Synchrone Verbindung mit pgvector-Typen für den Ingest |
| `configure_async(conn)` | Registriert Vektortypen im Pool und beendet die offene Transaktion |

Der Commit in `configure_async` ist nötig, weil der Pool saubere Verbindungen erwartet.
