---
tags:
  - typ/konzept
  - schicht/abfrage
  - thema/llm
---

# Strukturierte Ausgaben

`messages.parse` bindet die Antwort an ein Pydantic-Schema. So bekommt der Code Felder wie `source_ids` statt Freitext, den er parsen müsste.

Code: [[AnthropicLLM]], Schemas in [[llm.py]]
