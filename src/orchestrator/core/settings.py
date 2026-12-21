from pydantic_settings import BaseSettings
from pydantic import SecretStr

class Settings(BaseSettings):
    jwt_secret: SecretStr = SecretStr("fallback-secret-never-use-in-production")
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 30
    max_concurrent_agents: int = 10
    groq_api_key: SecretStr = SecretStr("")

    model_config = {"env_file": ".env"}

settings = Settings()