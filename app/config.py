from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / '.env.local', extra='ignore')
    courtlistener_api_token: SecretStr = Field(default=SecretStr(''), repr=False)
    signing_key: SecretStr = Field(default=SecretStr(''), repr=False)  # optional; seals citations sent back to /quotes
    deepseek_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    deepseek_base_url: str = 'https://api.deepseek.com'
    deepseek_model: str = 'deepseek-flash'
    llm_provider: Literal['deepseek', 'openai'] = 'deepseek'
    openai_api_key: SecretStr = Field(default=SecretStr(''), repr=False)
    openai_model: str = 'gpt-5-mini'
