
import os
from dataclasses import dataclass
from dotenv import load_dotenv

# Load environment variables from the project/backend .env file
load_dotenv()

@dataclass(frozen=True)
class Settings:
    tms_base_url: str = os.getenv(
        "TMS_BASE_URL",
        "https://d2fx6o52qv8n2b.cloudfront.net"
    ).rstrip("/")

    tms_api_key: str = os.getenv("TMS_API_KEY", "")
    database_path: str = os.getenv("DATABASE_PATH", "./dellivery.db")
    enable_eval: bool = (
        os.getenv("ENABLE_EVAL_ENDPOINTS", "false").lower() == "true"
    )
    app_env: str = os.getenv("APP_ENV", "development")
    reminder_minutes: int = int(os.getenv("REMINDER_MINUTES", "30"))


settings = Settings()
