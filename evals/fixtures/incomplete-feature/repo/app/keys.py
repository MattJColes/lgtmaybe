"""Which environment variable holds each hosted provider's credential."""

from app.models import Provider

# Hosted providers only. A local server takes no key, so it has no entry and
# key_env returns None for it.
API_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "bedrock": "AWS_PROFILE",
    "vertex": "GOOGLE_APPLICATION_CREDENTIALS",
    "azure": "AZURE_API_KEY",
}


def key_env(provider: Provider) -> str | None:
    return API_KEY_ENV.get(provider.value)
