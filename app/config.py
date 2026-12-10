import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    telegram_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    owner_id: int = field(default=7125289523, init=False)
    ai_base_url: str = field(default_factory=lambda: os.getenv("AI_BASE_URL", "https://api.xingchiapi.com/v1"))
    ai_key: str = field(default_factory=lambda: os.getenv("AI_API_KEY", ""))
    ai_model: str = field(default_factory=lambda: os.getenv("AI_MODEL", "gpt-6.1-sol"))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", "data")))
    theme_path: Path = field(default_factory=lambda: Path(os.getenv("THEME_PATH", "theme.yaml")))
    font_dir: Path = field(default_factory=lambda: Path(os.getenv("FONT_DIR", "assets/fonts")))

    def require(self, *names: str) -> list[str]:
        values = [os.getenv(name, "").strip() for name in names]
        missing = [name for name, value in zip(names, values) if not value]
        if missing:
            raise ValueError("Missing configuration: " + ", ".join(missing))
        return values

    def ai_headers(self) -> dict[str, str]:
        extra = json.loads(os.getenv("AI_EXTRA_HEADERS_JSON", "{}"))
        if not isinstance(extra, dict) or not all(isinstance(v, str) for v in extra.values()):
            raise ValueError("AI_EXTRA_HEADERS_JSON must be a string map")
        return {"Content-Type": "application/json", "Accept": "application/json",
                "User-Agent": "frame-service/0.1.0", **extra, "x-api-key": self.ai_key}
