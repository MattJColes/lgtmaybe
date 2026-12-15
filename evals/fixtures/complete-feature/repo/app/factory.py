"""Build the client for the chosen provider."""

from app.clients import (
    AzureClient,
    BedrockClient,
    LlamaCppClient,
    OllamaClient,
    OpenAIClient,
    VertexClient,
)
from app.models import Provider, Settings

CLIENTS = {
    "openai": OpenAIClient,
    "bedrock": BedrockClient,
    "vertex": VertexClient,
    "azure": AzureClient,
    "ollama": OllamaClient,
    "llamacpp": LlamaCppClient,
}


def build(provider: Provider, settings: Settings):
    """A client for *provider*. Every provider needs an entry above."""
    return CLIENTS[provider.value](settings)
