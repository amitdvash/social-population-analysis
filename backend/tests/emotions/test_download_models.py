import re
from pathlib import Path

from src.emotions.constants import EMOTIONS_MODEL, SENTIMENT_MODEL

SCRIPT = Path(__file__).resolve().parents[3] / "infra" / "download-models.sh"


def test_the_download_script_pins_the_models_the_code_loads() -> None:
    pins = re.findall(r'^\s*"([\w.-]+/[\w.-]+) ([0-9a-f]{40})"$', SCRIPT.read_text(), re.MULTILINE)

    assert sorted(pins) == sorted(
        (model.repository, model.revision) for model in (SENTIMENT_MODEL, EMOTIONS_MODEL)
    )
