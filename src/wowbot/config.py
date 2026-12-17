from dataclasses import dataclass

from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class ModelPrice:
    """USD pro Million Tokens. Ab long_from Input-Tokens pro Aufruf gilt der höhere Preis."""

    input: float
    output: float
    long_from: int | None = None
    long_input: float = 0.0
    long_output: float = 0.0


# Quelle: https://platform.claude.com/docs/en/about-claude/pricing, abgerufen am 2026-12-14.
# Standardpreise ohne Cache, Batch oder US-Inferenz, die der Bot alle nicht nutzt.
PRICES = {
    "claude-haiku-5-5": ModelPrice(input=0.10, output=0.50, long_from=100_000, long_input=0.50, long_output=2.50),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    database_url: str
    discord_token: str = ""
    discord_guild_id: int | None = None
    anthropic_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"
    embedding_model: str = "BAAI/bge-m3"
    retrieval_top_k: int = 8
    # Ab so vielen Meldungen derselben Sache wartet sie nur noch auf einen Admin.
    report_threshold: int = 2
    report_channel_id: int | None = None
    # Höchstkosten pro Person und Tag (Schweizer Zeit), Admins sind ausgenommen.
    daily_budget_usd: float = 0.20
    # Goldset mit den Graph-Fällen vor der Freigabe eines Graph-Updates: Grenze pro Lauf und pro Monat.
    update_goldset_run_usd: float = 0.02
    update_goldset_month_usd: float = 0.20
    goldset_dir: str = "eval"
