"""P0 edge cases from docs/edgecase.md (EC-P0-*, XC-01)."""

from pathlib import Path

from src.config import load_settings
from tests.conftest import invoke


def test_ec_p0_01_missing_env_cli_still_runs(
    default_config_path: Path, tmp_path: Path, monkeypatch
) -> None:
    """EC-P0-01: unset LLM_API_KEY — CLI --help and run still work (ingest Path A)."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    help_code, help_out, help_err = invoke(["--help"])
    assert help_code == 0
    assert "usage" in (help_out + help_err).lower() or "Groww" in (help_out + help_err)

    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "sample.json").write_text("[]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code, out, err = invoke(
        ["run", "--config", str(default_config_path), "--ingest-mode", "file"]
    )
    # Missing LLM key must not crash the CLI; empty dump fails volume gate (P1).
    # Force file mode so public_client network success cannot mask the empty dump.
    assert "week_id=" in out
    assert "traceback" not in (out + err).lower()
    assert code == 1
    assert "insufficient_volume" in err


def test_ec_p0_02_lookback_junk_rejected(default_config_path: Path) -> None:
    """EC-P0-02: 0, negative, 8.5, 'ten' rejected; not coerced to 10."""
    cfg = str(default_config_path)
    for extra in (
        ["--lookback-weeks", "0"],
        ["--lookback-weeks", "-1"],
        ["--lookback-weeks", "8.5"],
        ["--lookback-weeks", "ten"],
    ):
        code, out, err = invoke(["run", "--config", cfg, *extra])
        combined = out + err
        assert code != 0, extra
        assert "not implemented" not in combined


def test_xc_01_lookback_7_and_13(default_config_path: Path) -> None:
    """XC-01: lookback 7 or 13 is a config/CLI error; no run."""
    cfg = str(default_config_path)
    for weeks in ("7", "13"):
        code, out, err = invoke(["run", "--config", cfg, "--lookback-weeks", weeks])
        assert code != 0
        assert "not implemented" not in (out + err)


def test_ec_p0_03_week_garbage(default_config_path: Path) -> None:
    """EC-P0-03: --week garbage errors and mentions ISO YYYY-Www."""
    cfg = str(default_config_path)
    for week in ("2026-W99", "week11"):
        code, out, err = invoke(["run", "--config", cfg, "--week", week])
        combined = (out + err).lower()
        assert code != 0
        assert "yyyy-www" in combined or "iso" in combined


def test_ec_p0_04_config_path_missing() -> None:
    """EC-P0-04: --config nope.yaml → file-not-found, non-zero exit."""
    code, out, err = invoke(["run", "--config", "nope.yaml"])
    combined = out + err
    assert code != 0
    assert "not found" in combined.lower() or "nope.yaml" in combined


def test_ec_p0_05_env_gitignored(repo_root: Path) -> None:
    """EC-P0-05: .env is ignored; .env.example is placeholders only."""
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore
    example = (repo_root / ".env.example").read_text(encoding="utf-8")
    assert "LLM_API_KEY=" in example
    assert "sk-" not in example
    for line in example.splitlines():
        if line.startswith("LLM_API_KEY="):
            assert line.strip() == "LLM_API_KEY="


def test_ec_p0_06_default_package_and_locale(default_config_path: Path) -> None:
    """EC-P0-06: committed default remains Groww en_IN."""
    settings = load_settings(default_config_path)
    assert settings.app.package_id == "com.nextbillion.groww"
    assert settings.app.locale == "en_IN"


def test_gitignore_keeps_data_gitkeep(repo_root: Path) -> None:
    gitignore = (repo_root / ".gitignore").read_text(encoding="utf-8")
    for folder in ("raw", "cleaned", "runs"):
        assert f"data/{folder}/*" in gitignore
        assert f"!data/{folder}/.gitkeep" in gitignore
