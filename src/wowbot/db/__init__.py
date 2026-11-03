from importlib import resources

import psycopg
from pgvector.psycopg import register_vector, register_vector_async


def apply_schema(database_url: str) -> None:
    sql = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(sql)


def connect(database_url: str) -> psycopg.Connection:
    conn = psycopg.connect(database_url)
    register_vector(conn)
    return conn


async def configure_async(conn: psycopg.AsyncConnection) -> None:
    await register_vector_async(conn)
    # register_vector_async öffnet eine Transaktion, der Pool erwartet aber eine leere.
    await conn.commit()
