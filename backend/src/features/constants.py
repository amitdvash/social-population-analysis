"""The registry of optional features: the one place a feature declares itself.

Core modules (accounts, projects, datasets, jobs) are always on and are not listed. A new
optional feature adds one entry to ``FEATURES`` and supports being off: its routes take
``require_feature`` and its job types are listed in ``job_types`` (ADR 0005, decision 9).
"""

from dataclasses import dataclass
from enum import StrEnum

# A deliberate exception to the dependency direction (ADR 0005, decision 9): the registry
# reads what a feature's setup installs from that module's constants, so its pins live in
# one place. A module's constants.py never imports features, so there is no import cycle.
from src.emotions.constants import MODELS_VERSION, SETUP_JOB_TYPE

FEATURE_KEY_MAX_LENGTH = 50


class FeatureStatus(StrEnum):
    OFF = "off"
    READY = "ready"
    NEEDS_SETUP = "needs_setup"
    SETTING_UP = "setting_up"


@dataclass(frozen=True)
class FeatureSetup:
    """A step that prepares the server for a feature, run as a job when it is turned on."""

    # A job type in JOB_TYPES that takes no project.
    job_type: str
    # What a finished setup installed. When the code needs something else (e.g. a new model
    # revision), the version changes and the feature needs setup again.
    version: str
    # Shown to the admin while the feature needs it.
    description: str


@dataclass(frozen=True)
class Feature:
    key: str
    name: str
    description: str
    # Refused at enqueue unless the feature is on and ready.
    job_types: tuple[str, ...] = ()
    # Settings fields that must not be empty. They come from .env, so only the operator can
    # fix them; the admin screen names them.
    required_settings: tuple[str, ...] = ()
    # Import path of a function that says why the feature cannot work now, or returns None,
    # for what only the module can check (e.g. that a model service answers). A string, so
    # the registry imports no module and the check runs only when a state is read.
    ready_check: str | None = None
    # Import path of a function that returns about how many tokens its longest prompt to a language
    # model takes, so that users can turn on only models with room for it. None: it asks none.
    longest_prompt: str | None = None
    setup: FeatureSetup | None = None
    # On until an admin turns it off, so the installer does not offer it.
    on_by_default: bool = False


FEATURES: dict[str, Feature] = {
    feature.key: feature
    for feature in (
        Feature(
            key="emotions",
            name="Emotions and sentiment",
            description="Scores every post for 28 emotions and for sentiment, with local models.",
            job_types=("emotions",),
            setup=FeatureSetup(
                job_type=SETUP_JOB_TYPE,
                version=MODELS_VERSION,
                description="The emotion models (about 2.5 GB) are not downloaded yet.",
            ),
        ),
        # The questionnaire library is part of it: without the feature it has no use.
        Feature(
            key="questionnaires",
            name="Questionnaires",
            description="Scores authors on a questionnaire, with a language model.",
            job_types=("questionnaire",),
            ready_check="src.questionnaires.service.unready_reason",
            longest_prompt="src.questionnaires.service.longest_prompt_tokens",
        ),
        # Its backend module is not on main yet; the entry lets an admin hide its pages.
        Feature(
            key="topics",
            name="Topic modeling",
            description="Finds the topics that a dataset's posts talk about.",
        ),
        Feature(
            key="password_reset_email",
            name="Password reset by email",
            description="Users who forgot their password get a reset link by email.",
            required_settings=("smtp_host",),
        ),
        Feature(
            key="update_notice",
            name="New version notice",
            description="Tells admins about a new version. The server asks GitHub once a day.",
            on_by_default=True,
        ),
    )
}
