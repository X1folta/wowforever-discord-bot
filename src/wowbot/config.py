from pydantic_settings import BaseSettings, SettingsConfigDict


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
