"""Turn parsed command-line arguments into review settings."""

from app.models import Settings


def settings_from_args(args) -> Settings:
    """Every field left out keeps the default the dataclass declares."""
    return Settings(model=args.model, api_base=args.api_base, temperature=args.temperature)
