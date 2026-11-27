from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
CONTRACT_SCHEMA = BACKEND_DIR.parent / "contract" / "wand-messages.schema.json"
WEB_DIR = BACKEND_DIR.parent / "web"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    environment: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'dev.db').as_posix()}"
    jwt_secret: str = "dev-only-change-me-not-for-production-0000"
    jwt_expire_minutes: int = 720
    signing_key_path: Path = BACKEND_DIR / ".keys" / "report-signing-ed25519.pem"
    signing_key_id: str = "gh-dev"
    public_verify_url: str = "http://localhost:8000"   # set to the public address in production
    report_convergence: bool = True
    bootstrap_draws: int = 2000
    media_dir: Path = BACKEND_DIR / "media"          # tree photos (original + annotated)
    max_photo_mb: float = 15
    # fruit detection on the tree photos (app/vision): the team's YOLO11n exported to ONNX.
    # "" or a missing file -> demo analyser (random but plausible figures, marked "analyse démo" on the photo)
    detector_model: str = str(BACKEND_DIR / "models" / "oranges-yolo11n.onnx")
    detector_conf: float = 0.36       # best F1 on the team's test set (ai/laptop/essayer_modele.py)

    # grower requests (/demande) — docs/demande-et-verger/README.md
    phone_verification: str = "dev"   # dev: the code is shown on screen (never in production) | off: the team calls back
    booking_lead_days: int = 2        # first day offered after today
    booking_horizon_days: int = 28    # last day offered
    visits_per_operator_day: int = 4
    # satellite tiles (XYZ, Web Mercator) read by the server to detect the rows; same imagery as the apps
    imagery_tile_url: str = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    # vigour zones from Sentinel-2 NDVI (app/geo/sentinel.py): needs the [satellite] extra and network; off by default
    sentinel_ndvi: bool = False
    sentinel_stac_url: str = "https://earth-search.aws.element84.com/v1"
    max_orthophoto_mb: float = 60     # drone orthophotos (app/geo/canopy.py), stored under MEDIA_DIR/orthophotos

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and s.jwt_secret.startswith("dev-only"):
        raise RuntimeError("JWT_SECRET must be set in production")
    if not s.media_dir.is_absolute():
        s.media_dir = BACKEND_DIR / s.media_dir
    if s.detector_model and not Path(s.detector_model).is_absolute():
        s.detector_model = str(BACKEND_DIR / s.detector_model)
    if not s.signing_key_path.is_absolute():
        s.signing_key_path = BACKEND_DIR / s.signing_key_path
    return s
