from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SIGNALCOPILOT_", extra="ignore")

    APP_NAME: str = "SignalCopilot"
    APP_VERSION: str = "0.8.35"
    GITHUB_REPO: str = "urtziDV/SignalCopilot"
    UPDATE_CHECK_ON_STARTUP: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    DATA_DIR: Path = BASE_DIR / "data"
    SAMPLES_DIR: Path = BASE_DIR / "samples"
    FRONTEND_DIST_DIR: Path = BASE_DIR.parent / "frontend" / "dist"

    POLL_INTERVAL_MS: int = 100
    DO_MAX_PULSE_SEC: float = 10.0
    DO_DEFAULT_PULSE_SEC: float = 2.0
    DO_DEADMAN_TIMEOUT_MS: int = 650
    WATCHDOG_TICK_MS: int = 50

    @property
    def DB_PATH(self) -> Path:
        return self.DATA_DIR / "signalcopilot.db"

    @property
    def UPLOADS_DIR(self) -> Path:
        return self.DATA_DIR / "uploads"

    @property
    def DATABASE_URL(self) -> str:
        db_file = self.DB_PATH.resolve().as_posix()
        return f"sqlite+aiosqlite:///{db_file}"


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
settings.SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
