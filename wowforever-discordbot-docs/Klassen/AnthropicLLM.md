---
tags:
  - typ/klasse
  - schicht/abfrage
  - thema/llm
---

# AnthropicLLM

Ruft `messages.parse` mit Pydantic-Schema auf, Thinking ist aus. Fehlt die strukturierte Ausgabe, wirft die Klasse einen Fehler. Das SDK wiederholt nichts (`max_retries=0`), Wiederholungen macht `MeteredLLM`, siehe [[ADR-017 Eigene Wiederholungen statt SDK]].

Definiert in [[llm.py]].
