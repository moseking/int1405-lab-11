"""Settings for the local order service."""

from dataclasses import dataclass, field
from pathlib import Path
import os

ISSUER = "lab11-local"
AUDIENCE = "lab11-orders"


@dataclass(frozen=True)
class Settings:
    secret: str = field(repr=False)
    database: Path

    def __post_init__(self):
        if len(self.secret.encode("utf-8")) < 32:
            raise ValueError("LAB11_JWT_SECRET must contain at least 32 UTF-8 bytes")

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("LAB11_JWT_SECRET", ""),
                   Path(os.environ.get("LAB11_DB_PATH", ".lab11/orders.sqlite3")))

