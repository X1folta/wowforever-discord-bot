---
tags:
  - typ/datei
  - schicht/ingest
  - thema/graph
  - meilenstein/m5
code: "src/wowbot/ingest/versions.py"
---

# ingest/versions.py

Hält fest, auf welchem Stand jede Quelle eingespielt wurde, siehe [[ADR-032 Graph lokal bauen und auf dem Server freigeben]].

- `record`: schreibt eine Zeile pro Quelle in `source_versions`, ein neuer Lauf überschreibt sie
- `Digest`: SHA-256 jeder abgerufenen CSV von wago.tools, daraus ein Gesamthash unabhängig von der Abrufreihenfolge. wago.tools hat keine Versionen, der Hash zeigt Änderungen.
- `record_digest`: speichert den Gesamthash mit den Einzelhashes und dem Branch

| Quelle | Version | geschrieben von |
|---|---|---|
| `questiedb` | Commit aus dem Export-Manifest | [[run.py]] |
| `cmangos` | fester Commit `cmangos_loot.COMMIT` | [[cmangos_world.py]], [[cmangos_loot.py]] |
| `wago:client_world`, `wago:client_items`, `wago:client_factions`, `wago:areas` | `sha256:` über die CSVs | [[client_world.py]], [[client_factions.py]], [[areas.py]] |

Der Bot lädt `client_items` beim Start ohne Versionseintrag, nur der lokale Aufruf schreibt einen. Die SQL-Funktion `dump_manifest` in [[schema.sql]] baut daraus das Manifest, das [[local_update.sh]] über `db_dump.sh` neben jeden Dump legt.
