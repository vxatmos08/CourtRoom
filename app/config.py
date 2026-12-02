from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env.local', extra='ignore')
    deepseek_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    deepseek_base_url: str = 'https://api.deepseek.com'
    deepseek_model: str = 'deepseek-flash'
    tavily_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    openalex_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    research_contact_email: str = 'neelavahalder.26@gmail.com'
