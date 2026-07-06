"""Release management package."""
from app.providers.release.strategies import (
    ReleaseStrategy,
    ReleaseResult,
    NormalRelease,
    RollingRelease,
    BlueGreenRelease,
    CanaryRelease,
    GrayscaleRelease,
    STRATEGIES,
    get_strategy,
)

__all__ = [
    "ReleaseStrategy",
    "ReleaseResult",
    "NormalRelease",
    "RollingRelease",
    "BlueGreenRelease",
    "CanaryRelease",
    "GrayscaleRelease",
    "STRATEGIES",
    "get_strategy",
]
