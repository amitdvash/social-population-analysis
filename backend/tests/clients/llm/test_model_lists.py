"""The models of outside providers that a user may turn on (#261)."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from src.clients.llm import openai_compatible
from src.clients.llm import openrouter as openrouter_module
from src.clients.llm.exceptions import (
    LLMKeyMissingError,
    LLMKeyRejectedError,
    LLMRequestError,
    LLMUnavailableError,
)
from src.clients.llm.groq import FREE_PLAN, GroqProvider
from src.clients.llm.ollama import OllamaProvider
from src.clients.llm.openai_compatible import MAX_REPLY_TOKENS as GROQ_REPLY_TOKENS
from src.clients.llm.openrouter import (
    FAILED_READ_KEPT_FOR,
    MAX_REPLY_TOKENS,
    MODELS_MAX_AGE,
    OpenRouterProvider,
)
from src.clients.llm.rate_limit import KeyRateLimiter
from src.clients.llm.registry import describe_model, model_id_of
from src.clients.llm.types import (
    ListedModel,
    ModelAbilities,
    ModelPrice,
    QuotaUnit,
    ReasoningLevel,
)
from src.config import settings
from src.features.status import longest_prompt_tokens
from tests.clients.llm.helpers import ALL_PARAMETERS, listed, with_models

KEY = SecretStr("sk-secret-key-0123456789")
MODEL = "maker/model"


def openrouter(*models: Any) -> OpenRouterProvider:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"Nothing else is asked, and not {request.url}")

    return OpenRouterProvider(with_models(refuse, list(models)))


def names(models: list[ListedModel]) -> list[str]:
    return [item.model for item in models]


def without(*parameters: str) -> list[str]:
    return [name for name in ALL_PARAMETERS if name not in parameters]


def test_openrouters_model_has_its_listed_price_and_context() -> None:
    assert openrouter(listed(MODEL)).list_models(None) == [
        ListedModel(
            model=MODEL,
            label="Maker: Model",
            price=ModelPrice.PAID,
            context_tokens=131_072,
            max_prompt_tokens=131_072 - MAX_REPLY_TOKENS,
            input_price=0.1,
            output_price=0.4,
        )
    ]


def test_a_price_that_changes_by_the_hour_is_told_at_its_highest() -> None:
    pricing = {
        "prompt": "0.0000001",
        "completion": "0.0000004",
        "overrides": [
            {"utc_start": 100, "utc_end": 400, "prompt": "0.0000002", "completion": "0.0000008"},
            {"utc_start": 400, "utc_end": 100, "prompt": "0.00000005", "completion": "0.0000002"},
            # Our prompts are never that long.
            {"min_prompt_tokens": 32_000, "prompt": "0.000009", "completion": "0.000009"},
            "a new form",
        ],
    }

    [model] = openrouter(listed(MODEL, pricing=pricing)).list_models(None)

    assert (model.input_price, model.output_price) == (0.2, 0.8)


@pytest.mark.parametrize("overrides", [None, "a new form"])
def test_a_price_without_readable_hours_is_the_listed_one(overrides: Any) -> None:
    pricing = {"prompt": "0.0000001", "completion": "0.0000004", "overrides": overrides}

    [model] = openrouter(listed(MODEL, pricing=pricing)).list_models(None)

    assert (model.input_price, model.output_price) == (0.1, 0.4)


@pytest.mark.parametrize(
    "unusable",
    [
        listed(MODEL, supported_parameters=without("response_format")),
        listed(MODEL, supported_parameters=without("max_tokens")),
        listed(MODEL, supported_parameters=None),
        listed(MODEL, top_provider={"max_completion_tokens": MAX_REPLY_TOKENS - 1}),
        listed(MODEL, context_length=None),
        listed(MODEL, context_length="large"),
        listed(MODEL, pricing=None),
        # It searches, though callers can give it no tool.
        listed(
            MODEL,
            supported_parameters=without("tools"),
            pricing={"prompt": "0", "completion": "0", "web_search": "0.005"},
        ),
        listed("maker/grok-multi-agent"),
        listed("maker/model:online"),
        listed("maker/deep-research"),
        listed("maker/code-search"),
        # Another, delayed API.
        listed("maker/model:batch"),
        # Not one fixed model.
        listed("~maker/model-latest"),
        listed("openrouter/free"),
        listed("maker/router", pricing={"prompt": "-1", "completion": "-1"}),
        listed("maker/" + "x" * 200),
        listed("maker/<script>"),
        listed("maker/new\nline"),
        listed(None),  # type: ignore[arg-type]
        listed(MODEL, architecture={"input_modalities": ["text"], "output_modalities": ["image"]}),
        listed(
            MODEL,
            architecture={"input_modalities": ["text"], "output_modalities": ["text", "image"]},
        ),
        listed(MODEL, architecture={"input_modalities": ["audio"], "output_modalities": ["text"]}),
        listed(MODEL, architecture={"input_modalities": 5, "output_modalities": ["text"]}),
        listed(MODEL, architecture=None),
        {},
    ],
)
def test_an_entry_that_is_unusable_or_malformed_hides_only_itself(
    unusable: dict[str, Any],
) -> None:
    provider = openrouter(unusable, listed("maker/fine"))

    assert names(provider.list_models(None)) == ["maker/fine"]


@pytest.mark.parametrize(
    "changes",
    [
        {"pricing": {"prompt": "0", "completion": "0", "web_search": "0.005"}},
        {"supported_parameters": [*ALL_PARAMETERS, "web_search_options"]},
    ],
)
def test_a_model_whose_search_a_request_must_turn_on_is_listed(changes: dict[str, Any]) -> None:
    assert names(openrouter(listed(MODEL, **changes)).list_models(None)) == [MODEL]


@pytest.mark.parametrize(
    ("name", "label"),
    [("Bad\u202egnp\x00", "Badgnp"), ("x" * 500, "x" * 100), (" ", MODEL), (7, MODEL)],
)
def test_a_models_label_is_bounded_and_has_no_invisible_characters(name: Any, label: str) -> None:
    assert openrouter(listed(MODEL, name=name)).list_models(None)[0].label == label


@pytest.mark.parametrize("models", [None, [], "models", [1]])
def test_openrouters_unreadable_models_are_an_error_and_not_an_empty_list(models: Any) -> None:
    provider = OpenRouterProvider(with_models(lambda _: httpx.Response(500), models))

    with pytest.raises(LLMUnavailableError, match="did not report its models"):
        provider.list_models(None)


def test_an_answer_without_an_end_is_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(openai_compatible, "MAX_RESPONSE_BYTES", 100)

    with pytest.raises(LLMRequestError):
        openrouter(listed(MODEL)).list_models(None)


def test_openrouters_models_are_read_once_an_hour_and_an_old_copy_serves_an_outage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 50.0
    monkeypatch.setattr(openrouter_module.clock, "monotonic", lambda: now)
    answers = [
        httpx.Response(200, json={"data": [listed(MODEL)]}),
        httpx.Response(503),
        httpx.Response(200, json={"data": [listed("maker/new")]}),
    ]
    asked = 0

    def answer(_: httpx.Request) -> httpx.Response:
        nonlocal asked
        asked += 1
        return answers[asked - 1]

    provider = OpenRouterProvider(httpx.MockTransport(answer))
    seen = []
    for passed in (0, MODELS_MAX_AGE - 1, 1, 1, MODELS_MAX_AGE):
        now += passed
        seen.append((names(provider.list_models(None)), asked))

    assert seen == [([MODEL], 1), ([MODEL], 1), ([MODEL], 2), ([MODEL], 2), (["maker/new"], 3)]


def test_a_model_gets_only_the_options_it_takes() -> None:
    provider = openrouter(
        listed("maker/all"),
        listed("maker/no-temperature", supported_parameters=without("temperature")),
        listed("maker/plain", supported_parameters=without("temperature", "reasoning")),
    )

    sent = {name: provider.request_options(f"maker/{name}") for name in ("all", "no-temperature")}

    assert sent["all"] == provider.options
    assert provider.options.keys() - sent["no-temperature"].keys() == {"temperature"}
    assert provider.options.keys() - provider.request_options("maker/plain").keys() == {
        "temperature",
        "reasoning",
    }


@pytest.mark.parametrize("reasoning", [{"supported_efforts": ["max", "high"]}, {}, None])
def test_an_effort_the_model_does_not_take_is_left_to_the_model(reasoning: Any) -> None:
    options = openrouter(listed(MODEL, reasoning=reasoning)).request_options(MODEL)

    assert options["reasoning"] == {"exclude": True}


LOW, MEDIUM, HIGH = ReasoningLevel


@pytest.mark.parametrize(
    ("changes", "levels"),
    [
        ({}, {LOW: 4096, MEDIUM: 8192, HIGH: 16_384}),
        ({"reasoning": {"supported_efforts": ["max", "high", "none"]}}, {HIGH: 16_384}),
        ({"reasoning": {"supported_efforts": ["low", "max"]}}, {LOW: 4096}),
        ({"reasoning": {"supported_efforts": None}}, {}),
        ({"reasoning": None}, {}),
        ({"supported_parameters": without("reasoning")}, {}),
        # The reasoning and the reply do not fit in what the model may write.
        ({"top_provider": {"max_completion_tokens": 16_383}}, {LOW: 4096, MEDIUM: 8192}),
        (
            {"top_provider": {"max_completion_tokens": None}},
            {LOW: 4096, MEDIUM: 8192, HIGH: 16_384},
        ),
        # Nor next to the prompt.
        ({"context_length": 32_767}, {LOW: 4096, MEDIUM: 8192}),
        ({"context_length": 10_000}, {LOW: 4096}),
    ],
)
def test_openrouter_offers_the_levels_a_model_takes_and_has_room_for(
    changes: dict[str, Any], levels: dict[ReasoningLevel, int]
) -> None:
    abilities = openrouter(listed(MODEL, **changes)).abilities(MODEL)

    assert list(abilities.reasoning.items()) == list(levels.items())
    context = changes.get("context_length", 131_072)
    assert abilities.max_prompt_tokens == context - max(levels.values(), default=4096)
    # A level above low always leaves room for a prompt of the usual length.
    if levels.keys() - {LOW}:
        assert abilities.max_prompt_tokens >= longest_prompt_tokens()


def test_the_lowest_level_sends_the_request_of_a_run_without_a_choice() -> None:
    provider = openrouter(listed(MODEL))

    as_before = json.dumps(provider.request_options(MODEL))

    assert json.dumps(provider.request_options(MODEL, LOW)) == as_before
    assert as_before == json.dumps(
        {
            "temperature": 0,
            "max_tokens": 4096,
            "response_format": {"type": "json_object"},
            "reasoning": {"effort": "low", "exclude": True},
            "provider": {"require_parameters": True},
            "plugins": [{"id": "web", "enabled": False}],
        }
    )


@pytest.mark.parametrize(("level", "tokens"), [(MEDIUM, 8192), (HIGH, 16_384)])
def test_a_higher_level_changes_only_the_effort_and_its_room(
    level: ReasoningLevel, tokens: int
) -> None:
    provider = openrouter(listed(MODEL))

    assert provider.request_options(MODEL, level) == provider.request_options(MODEL) | {
        "max_tokens": tokens,
        "reasoning": {"effort": level.value, "exclude": True},
    }


def test_abilities_do_not_wait_for_a_list_that_just_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 50.0
    monkeypatch.setattr(openrouter_module.clock, "monotonic", lambda: now)
    asked = 0
    answers = [httpx.Response(503), httpx.Response(200, json={"data": [listed(MODEL)]})]

    def answer(_: httpx.Request) -> httpx.Response:
        nonlocal asked
        asked += 1
        return answers[asked - 1]

    provider = OpenRouterProvider(httpx.MockTransport(answer))
    for _ in range(3):
        with pytest.raises(LLMUnavailableError):
            provider.abilities(MODEL)
    assert asked == 1

    now += FAILED_READ_KEPT_FOR
    assert provider.abilities(MODEL).reasoning
    assert asked == 2


def test_other_providers_offer_only_what_every_run_sends() -> None:
    provider = GroqProvider()
    known = "openai/gpt-oss-20b"

    assert provider.abilities(known) == ModelAbilities(reasoning={LOW: GROQ_REPLY_TOKENS})
    assert provider.request_options(known, LOW) == provider.options
    assert provider.abilities("llama-3.3-70b-versatile") == ModelAbilities()
    assert OllamaProvider().abilities("llama3.1:8b") == ModelAbilities()


def test_a_model_openrouter_removed_stops_the_run_with_a_clear_message() -> None:
    with pytest.raises(LLMRequestError, match="may have stopped offering the model"):
        openrouter(listed("maker/other")).request_options(MODEL)


def groq(answer: httpx.Response) -> GroqProvider:
    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.groq.com/openai/v1/models"
        assert request.headers["authorization"] == f"Bearer {KEY.get_secret_value()}"
        return answer

    return GroqProvider(httpx.MockTransport(handle))


def groq_model(model: Any, **changes: Any) -> dict[str, Any]:
    return {"id": model, "object": "model", "active": True, "context_window": 131_072, **changes}


def test_groq_lists_its_models_without_what_it_does_not_say() -> None:
    models = [
        groq_model("llama-3.3-70b-versatile"),
        groq_model("groq/compound"),
        groq_model("compound-beta"),
        groq_model("old-model", active=False),
        groq_model("no-context", context_window=None),
        groq_model("short-replies", max_completion_tokens=512),
        groq_model("bad name"),
        groq_model(None),
    ]

    models_listed = groq(httpx.Response(200, json={"data": models})).list_models(KEY)

    assert models_listed == [
        ListedModel(
            model="llama-3.3-70b-versatile",
            label="llama-3.3-70b-versatile",
            price=ModelPrice.FREE_UP_TO_DAILY_LIMIT,
            context_tokens=131_072,
            max_prompt_tokens=131_072 - GROQ_REPLY_TOKENS,
        )
    ]


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (httpx.Response(401), LLMKeyRejectedError),
        (httpx.Response(500), LLMUnavailableError),
        (httpx.Response(200, json={"data": []}), LLMUnavailableError),
        (httpx.Response(200, text=KEY.get_secret_value()), LLMUnavailableError),
    ],
)
def test_groqs_unreadable_list_is_an_error(
    answer: httpx.Response, error: type[LLMRequestError]
) -> None:
    with pytest.raises(error) as caught:
        groq(answer).list_models(KEY)

    assert KEY.get_secret_value() not in str(caught.value)


def test_groqs_list_needs_the_users_key() -> None:
    with pytest.raises(LLMKeyMissingError):
        GroqProvider().list_models(None)


def test_a_groq_model_we_do_not_know_gets_no_reasoning_option() -> None:
    provider = GroqProvider()

    known = provider.request_options("openai/gpt-oss-20b")
    unknown = provider.request_options("llama-3.3-70b-versatile")

    assert known == provider.options
    assert known.keys() - unknown.keys() == {"reasoning_effort", "include_reasoning"}


def ask_groq(answer: httpx.Response) -> GroqProvider:
    provider = GroqProvider(httpx.MockTransport(lambda _: answer))
    model = "llama-3.3-70b-versatile"
    provider.complete(
        model=model,
        system="s",
        user="u",
        options=provider.request_options(model),
        api_key=KEY,
    )
    return provider


@pytest.mark.usefixtures("redis_server")
def test_a_higher_limit_of_an_unknown_model_does_not_prove_a_paid_plan() -> None:
    reported = {
        "x-ratelimit-limit-tokens": "12000",
        "x-ratelimit-limit-requests": "1000",
        "x-ratelimit-remaining-requests": "999",
        "x-ratelimit-reset-requests": "1m26s",
    }
    body = {"choices": [{"message": {"content": "{}"}}]}
    provider = ask_groq(httpx.Response(200, headers=reported, json=body))

    # Still held back, like every other model on the key.
    for model in ("llama-3.3-70b-versatile", "openai/gpt-oss-20b"):
        assert provider.parallel_requests(model, KEY) == 1
    usage = provider.usage(KEY, ["llama-3.3-70b-versatile"])
    assert [(quota.models, quota.remaining) for quota in usage.quotas] == [
        (("llama-3.3-70b-versatile",), 999)
    ]
    assert usage.is_paid is None


@pytest.mark.usefixtures("redis_server")
def test_an_unknown_model_rises_once_the_limit_shows_a_paid_account(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "llm_parallel_requests", 8)
    model = "llama-3.3-70b-versatile"
    assert GroqProvider().parallel_requests(model, KEY) == 1

    reported = {"x-ratelimit-limit-tokens": "300000", "x-ratelimit-limit-requests": "500000"}
    body = {"choices": [{"message": {"content": "{}"}}]}
    provider = ask_groq(httpx.Response(200, headers=reported, json=body))

    assert provider.parallel_requests(model, KEY) == 8
    # Far more tokens than the free limits: no wait for a place.
    assert KeyRateLimiter("Groq", KEY, provider.free_plan_of(model)).reserve(0, 90_000, 0) == 0


@pytest.mark.usefixtures("redis_server")
@pytest.mark.parametrize("status", [400, 422])
def test_a_model_that_cannot_chat_or_return_json_is_named_as_the_problem(status: int) -> None:
    error = {"error": {"code": "other", "message": "quotes the posts"}}

    with pytest.raises(
        LLMRequestError, match="cannot chat or return JSON.*another model"
    ) as raised:
        ask_groq(httpx.Response(status, json=error))

    assert "quotes" not in str(raised.value)


@pytest.mark.usefixtures("redis_server")
@pytest.mark.parametrize(
    ("status", "code"), [(400, "model_decommissioned"), (404, "model_not_found")]
)
def test_a_model_groq_removed_fails_with_a_clear_message(status: int, code: str) -> None:
    with pytest.raises(LLMRequestError, match="stopped offering it. Start a run with another"):
        ask_groq(httpx.Response(status, json={"error": {"code": code}}))


def test_openrouters_limits_cover_added_models_by_their_group() -> None:
    info = {
        "free_model_daily_requests": {"limit": 50, "remaining": 40},
        "effective_budget": {"limit_usd": 5, "remaining_usd": 4, "resets_at": None},
    }
    provider = OpenRouterProvider(
        httpx.MockTransport(lambda _: httpx.Response(200, json={"data": info}))
    )

    both = provider.usage(KEY, [MODEL, f"{MODEL}:free"])
    only_paid = provider.usage(KEY, [MODEL])

    assert [(quota.unit, quota.models) for quota in both.quotas] == [
        (QuotaUnit.DAILY_REQUESTS, (f"{MODEL}:free",)),
        (QuotaUnit.USD, (MODEL,)),
    ]
    assert [quota.models for quota in only_paid.quotas] == [(MODEL,)]


@pytest.mark.parametrize(
    ("provider", "model", "model_id"),
    [
        ("openrouter", "maker/model", "openrouter/maker/model"),
        ("groq", "maker/model", "groq/maker/model"),
        # A paid and a free variant run the same weights.
        ("openrouter", "maker/model:free", "openrouter/maker/model"),
        ("openrouter", "z-ai/glm-5.3", "glm-5.3"),
        ("groq", "openai/gpt-oss-20b", "gpt-oss-20b"),
        ("openrouter", "openai/gpt-oss-20b", "gpt-oss-20b"),
        ("ollama", "gpt-oss:20b", "ollama/gpt-oss:20b"),
        ("removed", "model", "removed/model"),
    ],
)
def test_a_model_shares_its_id_with_another_provider_only_where_we_know_it(
    provider: str, model: str, model_id: str
) -> None:
    assert model_id_of(provider, model) == model_id


def test_an_added_models_free_limits_are_told_only_where_they_are_known() -> None:
    free = describe_model("openrouter", "maker/model:free", "Model")
    paid = describe_model("openrouter", "maker/model")
    groq_model = describe_model("groq", "maker/model")

    assert (free.label, free.price) == ("Model", ModelPrice.FREE)
    assert free.free_plan is not None
    assert free.free_plan.requests_per_day == 50
    assert (paid.label, paid.price, paid.free_plan) == ("maker/model", ModelPrice.PAID, None)
    assert groq_model.free_plan is not None
    assert (groq_model.free_plan.requests_per_day, groq_model.free_plan.tokens_per_day) == (
        None,
        None,
    )
    assert groq_model.free_plan.requests_per_minute == FREE_PLAN.requests_per_minute


def test_a_local_provider_has_nothing_to_add() -> None:
    assert OllamaProvider().list_models(None) == []


def request_sent(
    provider_options: Callable[[OpenRouterProvider], dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the options a run stored, and the request it sent with them, without its prompt."""
    sent: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    plain = listed(MODEL, supported_parameters=without("reasoning", "temperature"))
    provider = OpenRouterProvider(with_models(answer, [plain]))
    options = provider_options(provider)
    provider.complete(model=MODEL, system="s", user="u", options=options, api_key=KEY)
    return options, {key: sent[0][key] for key in sent[0].keys() - {"model", "messages"}}


@pytest.mark.usefixtures("redis_server")
def test_the_whole_request_is_what_the_run_stores_with_web_search_off() -> None:
    stored, sent = request_sent(lambda provider: provider.request_options(MODEL))

    assert sent == stored
    assert sent["plugins"] == [{"id": "web", "enabled": False}]
    assert sent["provider"] == {"require_parameters": True}


@pytest.mark.usefixtures("redis_server")
def test_a_run_from_before_this_rule_keeps_its_companies_and_does_not_search() -> None:
    # What a run on the main branch stored until #261.
    old = {
        "temperature": 0,
        "max_tokens": MAX_REPLY_TOKENS,
        "response_format": {"type": "json_object"},
        "reasoning": {"effort": "low", "exclude": True},
        "provider": {
            "data_collection": "deny",
            "zdr": True,
            "only": ["deepinfra", "groq"],
            "require_parameters": True,
        },
    }

    _, sent = request_sent(lambda _: old)

    assert sent == old | {"plugins": [{"id": "web", "enabled": False}]}
