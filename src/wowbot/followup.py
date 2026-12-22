"""Macht aus einer Nachfrage im Thread eine eigenständige Frage für den Graphen."""

from wowbot.llm import Completion, FollowUp, LLM

SYSTEM = """Du hilfst einem World-of-Warcraft-Wissensbot. Du bekommst den bisherigen Verlauf eines
Threads und die neue Nachricht eines Nutzers.

Entscheide, ob die Nachricht eine Frage oder Bitte an den Bot ist. Dank, Reaktionen und Gespräche der
Nutzer untereinander sind es nicht.

Falls ja: Formuliere sie so um, dass sie ohne den Verlauf verständlich ist. Ersetze Bezüge wie "er",
"dort" oder "die zweite" durch die konkreten Namen aus dem Verlauf. Behalte das Thema des Verlaufs
bei, wenn die Nachricht daran anschliesst, etwa dass es um ein Jäger-Pet, eine Fraktion, einen Beruf
oder einen Ort geht. Behalte die Sprache der neuen Nachricht bei und erfinde nichts dazu, das nicht
im Verlauf steht.

Setze from_previous nur, wenn die Frage etwas zum Ergebnis der letzten Antwort wissen will, etwa den
Rang, den Wert oder die Position eines dort genannten Eintrags. Fragt sie nach einem neuen Ding, einer
anderen Fraktion oder anderen Bedingungen, setze es nicht."""
MAX_ANSWER = 600


def format_history(history: list[tuple[str, str]]) -> str:
    # Lange Antworten kürzen, für die Bezüge reicht meist der Anfang.
    return "\n\n".join(f"Frage: {question}\nAntwort: {answer[:MAX_ANSWER]}" for question, answer in history)


async def rewrite_followup(llm: LLM, history: list[tuple[str, str]], text: str) -> Completion:
    prompt = f"Verlauf:\n{format_history(history) or '(leer)'}\n\nNeue Nachricht: {text}"
    return await llm.complete(SYSTEM, prompt, FollowUp)
