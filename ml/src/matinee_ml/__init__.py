"""matinee_ml — Matinée recommendation model package."""
from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version("matinee_ml")
except PackageNotFoundError:
    __version__ = "0.0.0+dev"
