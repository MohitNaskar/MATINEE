"""Single source of truth for domain constants used across models, schemas, and services."""
import re

# ---------------------------------------------------------------------------
# MovieLens canonical genres (18 labels from the ml-1m dataset)
# ---------------------------------------------------------------------------
ML1M_GENRES: list[str] = [
    "Action", "Adventure", "Animation", "Children's", "Comedy", "Crime",
    "Documentary", "Drama", "Fantasy", "Film-Noir", "Horror", "Musical",
    "Mystery", "Romance", "Sci-Fi", "Thriller", "War", "Western",
]

# ---------------------------------------------------------------------------
# Age groups (mapped from ml-1m age codes)
# ---------------------------------------------------------------------------
AGE_GROUPS: list[str] = [
    "under_18", "18_24", "25_34", "35_44", "45_49", "50_plus",
]

# ---------------------------------------------------------------------------
# Gender choices for user profiles
# ---------------------------------------------------------------------------
GENDER_CHOICES: list[str] = ["female", "male", "prefer_not_to_say"]

# ---------------------------------------------------------------------------
# Occupation labels from the ml-1m README (21 entries, 0-20)
# ---------------------------------------------------------------------------
OCCUPATIONS: list[str] = [
    "other",
    "academic/educator",
    "artist",
    "clerical/admin",
    "college/grad student",
    "customer service",
    "doctor/health care",
    "executive/managerial",
    "farmer",
    "homemaker",
    "K-12 student",
    "lawyer",
    "programmer",
    "retired",
    "sales/marketing",
    "scientist",
    "self-employed",
    "technician/engineer",
    "tradesman/craftsman",
    "unemployed",
    "writer",
]

# ---------------------------------------------------------------------------
# Interaction types (append-only event log)
# ---------------------------------------------------------------------------
INTERACTION_TYPES: list[str] = ["view", "rate", "watchlist", "dismiss"]

# ---------------------------------------------------------------------------
# Username validation
# ---------------------------------------------------------------------------
USERNAME_REGEX = re.compile(r"^[a-z0-9_]{3,30}$")

# ---------------------------------------------------------------------------
# Password policy
# ---------------------------------------------------------------------------
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

# Requires: ≥1 uppercase, ≥1 digit, ≥1 symbol (non-letter, non-digit, non-whitespace)
PASSWORD_REGEX = re.compile(r"^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9\s]).{8,128}$")

# Per-rule failure messages shown to the frontend
PASSWORD_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r".{8,}"),        "Use at least 8 characters"),
    (re.compile(r".{,128}"),      "Use at most 128 characters"),
    (re.compile(r"[A-Z]"),        "Add at least one capital letter"),
    (re.compile(r"\d"),           "Add at least one digit"),
    (re.compile(r"[^A-Za-z0-9\s]"), "Add at least one symbol (e.g. ! @ # $)"),
]


def validate_password(password: str) -> list[str]:
    """Return a list of human-readable error strings; empty means the password is valid."""
    errors: list[str] = []
    if len(password) > PASSWORD_MAX_LENGTH:
        errors.append("Use at most 128 characters")
        return errors  # skip further checks; regex won't apply
    for pattern, message in PASSWORD_RULES:
        if not pattern.search(password):
            errors.append(message)
    return errors
