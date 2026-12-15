"""The providers a review can run on, and the settings it reads."""

from dataclasses import dataclass
from enum import StrEnum


class Provider(StrEnum):
    openai = "openai"
    bedrock = "bedrock"
    vertex = "vertex"
    azure = "azure"
    ollama = "ollama"
    llamacpp = "llamacpp"


@dataclass
class Settings:
    model: str
    api_base: str | None = None
    temperature: float = 0.0
    retries: int = 3
