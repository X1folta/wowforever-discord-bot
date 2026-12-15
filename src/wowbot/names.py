"""Vergleichsschlüssel für Namen. Rak'shiri, Rak’shiri und Rakshiri gelten als gleich."""

# Muss zur SQL-Funktion bot_read.name_key in schema.sql passen, ein Test prüft das.
APOSTROPHES = "'’‘`´ʼ"
_TABLE = str.maketrans("", "", APOSTROPHES)


def name_key(value: str) -> str:
    return value.lower().translate(_TABLE)
