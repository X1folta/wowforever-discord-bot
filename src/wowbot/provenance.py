"""Sagt, ob eine Angabe aus einer Forever-Quelle stammt oder nur ein Fallback ist."""

FOREVER_WIKI = "forever_wiki"
FOREVER_DATA = "forever_data"
FALLBACK = "fallback"
# Die schwächste Quelle bestimmt den Hinweis, damit nichts sicherer wirkt, als es ist.
STATUS_ORDER = (FALLBACK, FOREVER_DATA, FOREVER_WIKI)

STATUS_TEXT = {
    FOREVER_WIKI: {
        "de": "Quelle: Forever-Seite im Warcraft Wiki und QuestieDB.",
        "en": "Source: Forever page on Warcraft Wiki and QuestieDB.",
    },
    FOREVER_DATA: {
        "de": "Quelle: Forever-Daten aus QuestieDB, keine Forever-Seite im Wiki gefunden.",
        "en": "Source: Forever data from QuestieDB, no Forever page found on the wiki.",
    },
    FALLBACK: {
        "de": "Keine bestätigte Forever-Quelle gefunden, deshalb Classic-Daten aus QuestieDB. In Forever kann es abweichen.",
        "en": "No confirmed Forever source found, so this uses Classic data from QuestieDB. It may differ in Forever.",
    },
}
OTHER_VERSION_LINK = {
    "de": "Der Wiki-Link zeigt keine Forever-Seite.",
    "en": "The wiki link does not show a Forever page.",
}


def is_forever_page(title: str | None) -> bool:
    return bool(title) and title.endswith(" (Forever)")


def source_status(is_new: bool, wiki_title: str | None) -> str:
    if is_forever_page(wiki_title):
        return FOREVER_WIKI
    # Einträge ausserhalb der Era-Basis stammen aus Forever-Spuren und Handkorrekturen.
    return FOREVER_DATA if is_new else FALLBACK


def weakest_status(statuses: list[str]) -> str:
    return min(statuses, key=STATUS_ORDER.index)
