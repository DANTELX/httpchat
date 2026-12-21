"""Unit tests for persistent TOML configuration, permissions, and dotted-key helpers."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from httpchat.config import (
    AppConfig,
    ConfigStore,
    SessionConfig,
    UIConfig,
    get_setting,
    list_settings,
    resolve_config_dir,
    serialize_config_toml,
    set_setting,
)


def test_config_store_default_and_roundtrip_permissions(tmp_path: Path) -> None:
    store = ConfigStore(config_dir=tmp_path / "cfg")
    assert not store.config_path.exists()

    default_cfg = store.load()
    assert default_cfg == AppConfig()
    assert store.last_load_error is None

    custom = AppConfig(
        ui=UIConfig(theme="dracula", pretty_output=False),
        session=SessionConfig(autosave=False),
    )
    saved_path = store.save(custom)
    assert saved_path == store.config_path
    assert saved_path.exists()
    if os.name == "posix":
        assert stat.S_IMODE(store.config_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(saved_path.stat().st_mode) == 0o600

    reloaded = store.load()
    assert store.last_load_error is None
    assert reloaded.version == 1
    assert reloaded.ui.theme == "dracula"
    assert reloaded.ui.pretty_output is False
    assert reloaded.session.autosave is False


def test_config_store_forward_compat_and_error_recovery(tmp_path: Path) -> None:
    store = ConfigStore(config_dir=tmp_path / "cfg")
    store.config_dir.mkdir(parents=True, exist_ok=True)

    # Extra unknown keys/sections are ignored, unknown theme falls back to default
    store.config_path.write_text(
        "version = 1\nfuture_flag = true\n\n"
        '[ui]\ntheme = "unknown-palette"\npretty_output = false\nexperimental = 42\n\n'
        '[future_section]\nhello = "world"\n',
        encoding="utf-8",
    )
    cfg = store.load()
    assert store.last_load_error is None
    assert cfg.ui.theme == "default"
    assert cfg.ui.pretty_output is False
    assert cfg.session.autosave is True

    # Invalid value in one section recovers other valid sections & records error
    store.config_path.write_text(
        'version = 1\n\n[ui]\ntheme = "nord"\npretty_output = true\n\n'
        '[session]\nautosave = "not-a-bool"\n',
        encoding="utf-8",
    )
    partial = store.load()
    assert store.last_load_error is not None
    assert partial.ui.theme == "nord"
    assert partial.session.autosave is True

    # Malformed TOML falls back to defaults & records error
    store.config_path.write_text("[ui\nbroken = ", encoding="utf-8")
    broken = store.load()
    assert store.last_load_error is not None
    assert broken == AppConfig()


def test_dotted_key_helpers_and_serializer() -> None:
    cfg = AppConfig()
    assert list_settings(cfg) == {
        "version": 1,
        "ui.theme": "default",
        "ui.pretty_output": True,
        "session.autosave": True,
    }
    assert get_setting(cfg, "ui.theme") == "default"

    updated = set_setting(cfg, "ui.theme", "gruvbox")
    assert updated.ui.theme == "gruvbox-dark"
    assert cfg.ui.theme == "default"  # original unchanged

    updated2 = set_setting(updated, "session.autosave", False)
    assert updated2.session.autosave is False

    toml_text = serialize_config_toml(updated2)
    assert "version = 1" in toml_text
    assert 'theme = "gruvbox-dark"' in toml_text
    assert "autosave = false" in toml_text
    # Scalar `version` must appear before the first `[section]` header
    assert toml_text.index("version = 1") < toml_text.index("[ui]")

    with pytest.raises(ValueError, match="Unknown theme"):
        set_setting(cfg, "ui.theme", "not-a-theme")

    with pytest.raises(KeyError):
        get_setting(cfg, "ui.does_not_exist")

    with pytest.raises(KeyError):
        set_setting(cfg, "ui.does_not_exist", 123)


def test_resolve_config_dir_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_target = tmp_path / "env-cfg"
    monkeypatch.setenv("HTTPCHAT_CONFIG_DIR", str(env_target))
    assert resolve_config_dir() == env_target
    explicit = tmp_path / "explicit-cfg"
    assert resolve_config_dir(explicit) == explicit
