from pathlib import Path
import os


class Settings:
    """Application settings loaded from environment variables with safe defaults."""

    APP_NAME: str = "SoftwareMetrics API"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"

    BASE_DIR: Path = Path(__file__).resolve().parents[2]
    PROJECT_ROOT: Path = BASE_DIR.parent
    DATA_DIR: Path = Path(os.getenv("SM_DATA_DIR", str(BASE_DIR / "data")))
    GQM_DATA_DIR: Path = Path(os.getenv("SM_GQM_DATA_DIR", str(PROJECT_ROOT / "data")))
    RAW_OUTPUT_DIR: Path = Path(os.getenv("SM_RAW_DIR", str(PROJECT_ROOT / "raw")))
    FRONTEND_DIST_DIR: Path = Path(
        os.getenv("SM_FRONTEND_DIST_DIR", str(PROJECT_ROOT / "frontend" / "dist"))
    )
    WORKSPACE_DIR: Path = Path(
        os.getenv("SM_WORKSPACE_DIR", str(DATA_DIR / "workspaces"))
    )
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{(DATA_DIR / 'software_metrics.db').as_posix()}"
    )

    GITHUB_API_BASE_URL: str = os.getenv(
        "GITHUB_API_BASE_URL", "https://api.github.com"
    )
    GITHUB_TOKEN: str | None = os.getenv("GITHUB_TOKEN") or None
    REQUEST_TIMEOUT_SECONDS: int = int(os.getenv("SM_REQUEST_TIMEOUT", "15"))

    CORS_ORIGINS: list[str] = list(
        dict.fromkeys(
            [
                origin.strip()
                for origin in os.getenv(
                    "CORS_ORIGINS",
                    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173,http://localhost:3000,http://127.0.0.1:3000",
                ).split(",")
                if origin.strip()
            ]
            + (
                [os.getenv("RENDER_EXTERNAL_URL").strip()]
                if os.getenv("RENDER_EXTERNAL_URL")
                else []
            )
        )
    )


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
