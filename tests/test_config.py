from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.config import LookbackError, load_settings, validate_lookback_weeks


def test_default_config_loads(default_config_path: Path) -> None:
    settings = load_settings(default_config_path)
    assert settings.app.package_id == "com.nextbillion.groww"
    assert settings.app.locale == "en_IN"
    assert settings.app.lookback_weeks == 10


@pytest.mark.parametrize("weeks", [8, 9, 10, 11, 12])
def test_lookback_accepted(weeks: int) -> None:
    assert validate_lookback_weeks(weeks) == weeks


@pytest.mark.parametrize("weeks", [7, 13, 0, -1, 6])
def test_lookback_rejected_out_of_range(weeks: int) -> None:
    with pytest.raises(LookbackError):
        validate_lookback_weeks(weeks)


@pytest.mark.parametrize("value", [8.5, "ten", "10", None, True, 10.0])
def test_lookback_rejected_non_int(value: object) -> None:
    with pytest.raises(LookbackError):
        validate_lookback_weeks(value)


def test_yaml_lookback_7_and_13_rejected(tmp_path: Path) -> None:
    for weeks in (7, 13):
        path = tmp_path / f"cfg_{weeks}.yaml"
        path.write_text(
            yaml.safe_dump({"app": {"lookback_weeks": weeks}}),
            encoding="utf-8",
        )
        with pytest.raises((LookbackError, ValidationError)):
            load_settings(path)


def test_yaml_lookback_float_not_coerced(tmp_path: Path) -> None:
    path = tmp_path / "cfg.yaml"
    path.write_text("app:\n  lookback_weeks: 8.5\n", encoding="utf-8")
    with pytest.raises((LookbackError, ValidationError)):
        load_settings(path)


def test_missing_config_raises_file_not_found() -> None:
    with pytest.raises(FileNotFoundError, match="Config not found"):
        load_settings(Path("nope.yaml"))
