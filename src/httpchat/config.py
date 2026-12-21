"""Persistent TOML configuration schema, dotted-key helpers, and atomic store."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from httpchat.themes import DEFAULT_THEME_NAME, THEME_NAMES, resolve_theme_name

CONFIG_SCHEMA_VERSION = 1


def resolve_config_dir(config_dir: Path | None = None) -> Path:
    """Resolve the httpchat config directory from argument, env var, or XDG default."""
    if config_dir is not None:
        return Path(config_dir).expanduser()
    if env_dir := os.environ.get("HTTPCHAT_CONFIG_DIR"):
        return Path(env_dir).expanduser()
    return (Path.home() / ".config" / "httpchat").expanduser()


def _chmod_0700(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o700)


def _chmod_0600(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


class UIConfig(BaseModel):
    """User interface preferences."""

    model_config = ConfigDict(extra="ignore")

    theme: str = DEFAULT_THEME_NAME
    pretty_output: bool = True

    @field_validator("theme", mode="before")
    @classmethod
    def _validate_theme(cls, value: Any) -> str:
        if isinstance(value, str):
            resolved = resolve_theme_name(value)
            if resolved is not None:
                return resolved
        return DEFAULT_THEME_NAME


class SessionConfig(BaseModel):
    """Session persistence preferences."""

    model_config = ConfigDict(extra="ignore")

    autosave: bool = True


class AppConfig(BaseModel):
    """Top-level persistent configuration for httpchat."""

    model_config = ConfigDict(extra="ignore")

    version: int = CONFIG_SCHEMA_VERSION
    ui: UIConfig = Field(default_factory=UIConfig)
    session: SessionConfig = Field(default_factory=SessionConfig)


def _format_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        inner = ", ".join(_format_toml_value(item) for item in value if item is not None)
        return f"[{inner}]"
    return json.dumps(str(value), ensure_ascii=False)


def _emit_toml_table(
    lines: list[str],
    data: dict[str, Any],
    prefix: tuple[str, ...] = (),
) -> None:
    scalars: list[tuple[str, Any]] = []
    tables: list[tuple[str, dict[str, Any]]] = []
    for key, value in data.items():
        if value is None:
            continue
        if isinstance(value, dict):
            tables.append((key, value))
        else:
            scalars.append((key, value))

    if prefix and scalars:
        if lines and lines[-1] != "":
            lines.append("")
        lines.append(f"[{'.'.join(prefix)}]")

    for key, value in scalars:
        lines.append(f"{key} = {_format_toml_value(value)}")

    for key, sub_dict in tables:
        _emit_toml_table(lines, sub_dict, (*prefix, key))


def serialize_config_toml(config: AppConfig) -> str:
    """Serialize an AppConfig into clean TOML using only the Python standard library."""
    lines: list[str] = [
        "# httpchat configuration",
        "# Edit directly or change settings via in-app commands (e.g. `theme dracula`).",
        "",
    ]
    _emit_toml_table(lines, config.model_dump(mode="python"))
    return "\n".join(lines).rstrip() + "\n"


def _flatten_dict(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        dotted = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(_flatten_dict(value, dotted))
        else:
            out[dotted] = value
    return out


def list_settings(config: AppConfig) -> dict[str, Any]:
    """Return all leaf configuration settings keyed by dotted path."""
    return _flatten_dict(config.model_dump(mode="python"))


def get_setting(config: AppConfig, key: str) -> Any:
    """Read a setting by dotted path (e.g. `ui.theme`). Raises KeyError if unknown."""
    parts = [p for p in key.strip().split(".") if p]
    if not parts:
        raise KeyError(f"Unknown setting: {key!r}")
    current: Any = config.model_dump(mode="python")
    for part in parts:
        if not isinstance(current, dict) or part not in current:
            raise KeyError(f"Unknown setting: {key!r}")
        current = current[part]
    return current


def set_setting(config: AppConfig, key: str, value: Any) -> AppConfig:
    """Return a validated copy of `config` with dotted `key` updated to `value`."""
    parts = [p for p in key.strip().split(".") if p]
    if not parts:
        raise KeyError(f"Unknown setting: {key!r}")

    canonical_key = ".".join(parts)
    if canonical_key == "ui.theme":
        if not isinstance(value, str):
            raise ValueError(f"Invalid theme value {value!r}. Available: {', '.join(THEME_NAMES)}")
        resolved = resolve_theme_name(value)
        if resolved is None:
            raise ValueError(f"Unknown theme '{value}'. Available: {', '.join(THEME_NAMES)}")
        value = resolved

    data = copy.deepcopy(config.model_dump(mode="python"))
    cursor: Any = data
    for part in parts[:-1]:
        if not isinstance(cursor, dict) or part not in cursor or not isinstance(cursor[part], dict):
            raise KeyError(f"Unknown setting: {key!r}")
        cursor = cursor[part]

    leaf = parts[-1]
    if not isinstance(cursor, dict) or leaf not in cursor or isinstance(cursor[leaf], dict):
        raise KeyError(f"Unknown setting: {key!r}")

    cursor[leaf] = value
    return AppConfig.model_validate(data)


class ConfigStore:
    """Loads and atomically persists `config.toml` with restrictive POSIX permissions."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = resolve_config_dir(config_dir)
        self.config_path = self.config_dir / "config.toml"
        self.last_load_error: str | None = None

    def load(self) -> AppConfig:
        """Load config from disk, recovering gracefully from malformed sections or TOML errors."""
        self.last_load_error = None
        if not self.config_path.exists():
            return AppConfig()

        try:
            raw_text = self.config_path.read_text(encoding="utf-8")
            parsed = tomllib.loads(raw_text)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            self.last_load_error = str(exc)
            return AppConfig()

        if not isinstance(parsed, dict):
            self.last_load_error = "Config root must be a TOML table"
            return AppConfig()

        try:
            return AppConfig.model_validate(parsed)
        except ValidationError as exc:
            errors: list[str] = [
                f"{'.'.join(str(p) for p in err['loc']) or 'config'}: {err['msg']}"
                for err in exc.errors()
            ]
            self.last_load_error = "; ".join(errors)

            version = parsed.get("version")
            if not isinstance(version, int) or isinstance(version, bool):
                version = CONFIG_SCHEMA_VERSION

            raw_ui = parsed.get("ui")
            try:
                ui_cfg = UIConfig.model_validate(raw_ui) if isinstance(raw_ui, dict) else UIConfig()
            except ValidationError:
                ui_cfg = UIConfig()

            raw_session = parsed.get("session")
            try:
                session_cfg = (
                    SessionConfig.model_validate(raw_session)
                    if isinstance(raw_session, dict)
                    else SessionConfig()
                )
            except ValidationError:
                session_cfg = SessionConfig()

            return AppConfig(version=version, ui=ui_cfg, session=session_cfg)

    def save(self, config: AppConfig) -> Path:
        """Atomically persist `config` to `config.toml` with 0700 dir / 0600 file perms."""
        self.config_dir.mkdir(parents=True, exist_ok=True)
        _chmod_0700(self.config_dir)

        payload = serialize_config_toml(config)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".config-",
            suffix=".tmp",
            dir=str(self.config_dir),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            _chmod_0600(tmp_path)
            os.replace(tmp_path, self.config_path)
            _chmod_0600(self.config_path)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise
        return self.config_path
