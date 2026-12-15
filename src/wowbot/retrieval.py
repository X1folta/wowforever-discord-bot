"""Hybrid-Suche aus Vektor, Volltext und Namensähnlichkeit, zusammengeführt per RRF."""

import asyncio
import re
from dataclasses import dataclass, field

from psycopg_pool import AsyncConnectionPool

from wowbot.embeddings import embed

RRF_K = 60
CANDIDATES = 30
# Unterhalb davon gilt ein reiner Vektortreffer als kein Kontext.
MIN_COSINE = 0.40
# Sonst füllen die Abschnitte einer einzigen Wiki-Seite alle Plätze.
MAX_SECTIONS_PER_PAGE = 3
# Neutrale Wiki-Seiten beschreiben meist den Stand von Retail, das passt selten zu Forever.
VERSION_WEIGHT = {"forever": 1.5, "classic": 1.25, "lore": 1.0, "general": 0.8}

VECTOR_SQL = """
    SELECT kind, entity_id, 1 - (embedding <=> %(vector)s::vector) AS cosine
    FROM chunks
    ORDER BY embedding <=> %(vector)s::vector
    LIMIT %(limit)s
"""
TEXT_SQL = """
    SELECT DISTINCT ON (rank, kind, entity_id) kind, entity_id
    FROM (
        SELECT kind, entity_id, ts_rank_cd(fts, query) AS rank
        FROM chunks, to_tsquery('simple', %(query)s) AS query
        WHERE fts @@ query
    ) AS matches
    ORDER BY rank DESC, kind, entity_id
    LIMIT %(limit)s
"""
# Vergleich über name_key, damit Rakshiri auch Rak'shiri findet.
NAME_SQL = """
    SELECT kind, id AS entity_id
    FROM entities, bot_read.name_key(%(text)s) AS key
    WHERE bot_read.name_key(name_en) %% key OR bot_read.name_key(name_de) %% key
    ORDER BY GREATEST(similarity(bot_read.name_key(name_en), key),
                      similarity(coalesce(bot_read.name_key(name_de), ''), key)) DESC
    LIMIT %(limit)s
"""
HITS_SQL = """
    SELECT e.kind, e.id, e.name_en, e.name_de, e.mixed_de, e.source_commit, c.lang, c.content, e.data, e.facts
    FROM entities e
    JOIN chunks c ON c.kind = e.kind AND c.entity_id = e.id
    WHERE (e.kind, e.id) IN (SELECT * FROM unnest(%(kinds)s::text[], %(ids)s::bigint[]))
"""


@dataclass(frozen=True)
class Hit:
    kind: str
    id: int
    name_en: str
    name_de: str | None
    mixed_de: bool
    source_commit: str
    lang: str
    content: str
    score: float
    data: dict = field(default_factory=dict)
    facts: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.id}"


def focus_query(text: str) -> str:
    # Das Spiel selbst zu nennen sagt nichts aus und zieht sonst immer die Forever-Hauptseite nach oben.
    focused = re.sub(r"(?i)(?<!\w)(world of warcraft|wow|forever|classic\+?)(?!\w):?", " ", text)
    focused = " ".join(focused.split())
    return focused if re.search(r"\w{3,}", focused) else text


def fts_query(text: str) -> str | None:
    words = {word.lower() for word in re.findall(r"\w{3,}", text)}
    return " | ".join(f"'{word}'" for word in sorted(words)) or None


def reciprocal_rank_fusion(rankings: list[list[tuple[str, int]]]) -> dict[tuple[str, int], float]:
    scores: dict[tuple[str, int], float] = {}
    for ranking in rankings:
        for position, key in enumerate(ranking):
            scores[key] = scores.get(key, 0.0) + 1 / (RRF_K + position + 1)
    return scores


class Retriever:
    def __init__(self, pool: AsyncConnectionPool, model_name: str):
        self.pool = pool
        self.model_name = model_name

    async def fetch(self, kind: str, entity_id: int, lang: str) -> list[Hit]:
        key = (kind, entity_id)
        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute(HITS_SQL, {"kinds": [kind], "ids": [entity_id]})
            ).fetchall()
        return select_language(rows, {key: 1.0}, lang, [key])

    async def search(self, queries: list[str], lang: str, top_k: int) -> list[Hit]:
        queries = list(dict.fromkeys(focus_query(query) for query in queries))
        vectors = await asyncio.to_thread(embed, queries, self.model_name)
        rankings: list[list[tuple[str, int]]] = []
        best_cosine = 0.0
        lexical_match = False

        async with self.pool.connection() as conn:
            for text, vector in zip(queries, vectors):
                rows = await (
                    await conn.execute(VECTOR_SQL, {"vector": vector.tolist(), "limit": CANDIDATES})
                ).fetchall()
                best_cosine = max([best_cosine, *(row[2] for row in rows)])
                rankings.append(list(dict.fromkeys((row[0], row[1]) for row in rows)))

                query = fts_query(text)
                if query:
                    rows = await (
                        await conn.execute(TEXT_SQL, {"query": query, "limit": CANDIDATES})
                    ).fetchall()
                    rankings.append([(row[0], row[1]) for row in rows])

                rows = await (
                    await conn.execute(NAME_SQL, {"text": text, "limit": CANDIDATES})
                ).fetchall()
                lexical_match = lexical_match or bool(rows)
                rankings.append([(row[0], row[1]) for row in rows])

            if best_cosine < MIN_COSINE and not lexical_match:
                return []

            scores = reciprocal_rank_fusion(rankings)
            top = sorted(scores, key=scores.get, reverse=True)[: top_k * 4]
            rows = await (
                await conn.execute(
                    HITS_SQL, {"kinds": [k for k, _ in top], "ids": [i for _, i in top]}
                )
            ).fetchall()

        return limit_wiki_sections(select_language(rows, scores, lang, top), top_k)


def _weighted(hit: Hit) -> float:
    return hit.score * (VERSION_WEIGHT.get(hit.data.get("version"), 1.0) if hit.kind == "wiki" else 1.0)


def limit_wiki_sections(hits: list[Hit], top_k: int) -> list[Hit]:
    kept: list[Hit] = []
    per_page: dict[int, int] = {}
    for hit in sorted(hits, key=_weighted, reverse=True):
        if hit.kind == "wiki":
            page = hit.data.get("page_id")
            per_page[page] = per_page.get(page, 0) + 1
            if per_page[page] > MAX_SECTIONS_PER_PAGE:
                continue
        kept.append(hit)
    return kept[:top_k]


def select_language(rows, scores, lang: str, order: list[tuple[str, int]]) -> list[Hit]:
    # Pro Entität zählt der Chunk in der Antwortsprache, sonst der englische.
    chosen: dict[tuple[str, int], tuple] = {}
    for row in rows:
        key = (row[0], row[1])
        if key not in chosen or row[6] == lang:
            chosen[key] = row
    return [
        Hit(*chosen[key][:8], scores[key], chosen[key][8], chosen[key][9])
        for key in order
        if key in chosen
    ]
