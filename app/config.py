from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    groq_api_key: str = ""
    gemini_api_key: str = ""
    gateway_api_keys: str = "dev-key-123"

    # Model names (using fast/free-tier friendly defaults)
    fast_model: str = "openai/gpt-oss-20b"       # Groq
    strong_model: str = "openai/gpt-oss-120b"  # Groq (or swap to Gemini later)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()