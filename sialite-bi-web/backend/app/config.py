"""Centralized configuration for the standalone MartVi Insight FastAPI Backend."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL: str = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(BASE_DIR / 'sialite.db').as_posix()}",
).strip()

SECRET_KEY: str = os.getenv(
    "SECRET_KEY",
    "sialite-graduation-thesis-secret-key-2026",
).strip()

FRONTEND_ORIGINS: list[str] = [
    o.strip()
    for o in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if o.strip()
]

DEFAULT_EXCEL_PATH: Path = Path(
    os.getenv(
        "SIA_EXCEL_FILE_PATH",
        str(BASE_DIR.parent / "SIA_Lite_Du_Lieu_Ban_Hang_Ton_Kho.xlsx"),
    )
)

FONT_REGULAR_PATH: Path = BASE_DIR / "assets" / "fonts" / "DejaVuSans.ttf"
FONT_BOLD_PATH: Path = BASE_DIR / "assets" / "fonts" / "DejaVuSans-Bold.ttf"

# Real Email (SMTP) Configuration for 6-digit OTP Verification
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587").strip() or "587")
SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "MartVi Insight Hệ thống Bán lẻ").strip()

# Real Email (SMTP) Configuration for 6-digit OTP Verification
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587").strip() or "587")
SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "MartVi Insight Hệ thống Bán lẻ").strip()

# Future Teammate Integration Endpoints (Topic 1: POS/Sales, Topic 2: Warehouse/Inventory)
TEAMMATE_SALES_API_URL: str = os.getenv("TEAMMATE_SALES_API_URL", "").strip()
TEAMMATE_INVENTORY_API_URL: str = os.getenv("TEAMMATE_INVENTORY_API_URL", "").strip()
TEAMMATE_API_TOKEN: str = os.getenv("TEAMMATE_API_TOKEN", "").strip()
TEAMMATE_WEBHOOK_SECRET: str = os.getenv(
    "TEAMMATE_WEBHOOK_SECRET", "sialite-shared-webhook-2026"
).strip()
TEAMMATE_DATABASE_URL: str = os.getenv("TEAMMATE_DATABASE_URL", "").strip()
