from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "PrivateDoc AI"
    storage_dir: str = "storage"
    max_upload_mb: int = 20
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: int = 180
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    @property
    def storage_path(self):
        return Path(__file__).resolve().parents[2] / self.storage_dir

settings = Settings()
UPLOAD_DIR = settings.storage_path / "uploads"
PROCESSED_DIR = settings.storage_path / "processed"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
