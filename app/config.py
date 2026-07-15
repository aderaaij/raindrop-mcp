"""Configuration for the raindrop MCP server.

Credentials/config are read from the env file (or process environment) with the
`RAINDROP_` prefix. Put RAINDROP_ACCESS_TOKEN in `config/.env`, or provide it
via the process environment (e.g. a systemd `EnvironmentFile=`) — process env
wins over the file.

To TPM-seal the credentials at rest (optional):
  systemd-creds encrypt --with-key=tpm2 --tpm2-pcrs="" \
    --name=raindrop-mcp-secrets <plaintext-env> secrets/raindrop-mcp-secrets.cred
and add `LoadCredentialEncrypted=raindrop-mcp-secrets:.../secrets/raindrop-mcp-secrets.cred`
to the unit.
"""

import os
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Must match the `--name=` used when sealing and the LoadCredentialEncrypted key.
_CREDENTIAL_NAME = "raindrop-mcp-secrets"


def _resolve_env_file() -> Path:
    creds_dir = os.environ.get("CREDENTIALS_DIRECTORY")
    if creds_dir:
        sealed = Path(creds_dir) / _CREDENTIAL_NAME
        if sealed.exists():
            return sealed
    return Path(__file__).parent.parent / "config" / ".env"


class Settings(BaseSettings):
    """Loaded from the env file / process env with the `RAINDROP_` prefix."""

    model_config = SettingsConfigDict(
        env_file=str(_resolve_env_file()),
        env_file_encoding="utf-8",
        env_prefix="RAINDROP_",
        extra="ignore",
    )

    access_token: SecretStr = Field(
        default=SecretStr(""),
        description="Raindrop.io API access token (app test token or OAuth token)",
    )

    log_level: str = Field(default="INFO", description="Logging level")

    def is_configured(self) -> bool:
        """Whether the minimum required credentials are present."""
        return bool(self.access_token.get_secret_value())


settings = Settings()
