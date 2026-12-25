import importlib

from src.config import Settings
from src.features.constants import FEATURES
from src.jobs.constants import JOB_TYPES


def test_each_feature_is_registered_under_its_key() -> None:
    assert all(key == feature.key for key, feature in FEATURES.items())


def test_every_job_type_a_feature_names_is_in_job_types() -> None:
    for feature in FEATURES.values():
        names = [*feature.job_types, *([feature.setup.job_type] if feature.setup else [])]
        assert all(name in JOB_TYPES for name in names), feature.key


def test_every_required_setting_is_a_setting() -> None:
    for feature in FEATURES.values():
        assert set(feature.required_settings) <= set(Settings.model_fields), feature.key


def test_every_ready_check_is_a_function() -> None:
    for feature in FEATURES.values():
        if feature.ready_check is not None:
            module_name, _, name = feature.ready_check.rpartition(".")
            assert callable(getattr(importlib.import_module(module_name), name)), feature.key
