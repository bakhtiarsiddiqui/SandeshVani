"""Enable only after migrating the database, in both API and import workers."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class _SchemaFlags(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    sandeshvani_demographics: bool = False


ENABLED = _SchemaFlags().sandeshvani_demographics
FIELDS = ("age", "gender", "occupation")
