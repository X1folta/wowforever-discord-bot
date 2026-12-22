---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/sql
---

# PlaceResolver

`resolve` sucht exakt in `zones`, dann in `areas` bis zur Hauptzone, dann eindeutige Präfixe von Zonen, dann Teilnamen von Gebieten (`AREA_PREFIX_SQL`, etwa Silverwind für Silverwind Refuge, nur wenn alle Treffer in einer Zone liegen, entschieden in `choose_prefix`), zuletzt unscharf per Trigramm. `describe` liefert Namen, Questzahl und Wiki-Link einer Zone.

Definiert in [[places.py]].
