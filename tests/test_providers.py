import pytest

from diff_gremlin.anthropic import build_payload, extract_text
from diff_gremlin.llm import ProviderError
from diff_gremlin.providers import choose

MESSAGES = [
    {"role": "system", "content": "be strict"},
    {"role": "user", "content": "<diff>x</diff>"},
]


def pick(**env):
    return choose(env)


def test_only_anthropic_key_uses_claude_with_default_model():
    p = pick(ANTHROPIC_API_KEY="a")
    assert (p.label, p.model) == ("Anthropic", "claude-sonnet-5-5")


def test_only_openai_key_uses_openai_with_default_model():
    p = pick(OPENAI_API_KEY="o", ANTHROPIC_API_KEY="")  # an unset secret arrives as ""
    assert (p.label, p.model) == ("OpenAI", "gpt-6-luna")


def test_both_keys_prefer_anthropic_but_explicit_provider_wins():
    assert pick(ANTHROPIC_API_KEY="a", OPENAI_API_KEY="o").label == "Anthropic"
    assert pick(ANTHROPIC_API_KEY="a", OPENAI_API_KEY="o", AI_PROVIDER="openai").label == "OpenAI"


def test_model_override_applies_to_the_chosen_provider():
    assert pick(OPENAI_API_KEY="o", AI_MODEL="gpt-x").model == "gpt-x"


@pytest.mark.parametrize(
    "env",
    [
        {},
        {"ANTHROPIC_API_KEY": "  "},
        {"AI_PROVIDER": "anthropic", "OPENAI_API_KEY": "o"},  # selected provider has no key
        {"AI_PROVIDER": "gemini", "OPENAI_API_KEY": "o"},
    ],
)
def test_missing_key_or_bad_provider_is_an_error(env):
    with pytest.raises(ProviderError):
        choose(env)


def test_error_never_contains_a_key():
    with pytest.raises(ProviderError) as err:
        choose({"AI_PROVIDER": "gemini", "OPENAI_API_KEY": "sk-secret"})
    assert "sk-secret" not in str(err.value)


def test_anthropic_payload_moves_system_prompt_to_its_own_field():
    payload = build_payload("claude-sonnet-5-5", MESSAGES)
    assert payload["system"] == "be strict"
    assert [m["role"] for m in payload["messages"]] == ["user"]
    assert payload["max_tokens"] > 0
    # Sonnet 5.5 rejects these with HTTP 400.
    assert not {"temperature", "top_p", "top_k", "thinking"} & set(payload)


def test_extract_text_skips_thinking_blocks():
    data = {
        "content": [
            {"type": "thinking", "thinking": "", "signature": "s"},
            {"type": "text", "text": "hello "},
            {"type": "text", "text": "world"},
        ]
    }
    assert extract_text(data) == "hello world"


@pytest.mark.parametrize(
    "data",
    [{}, {"content": []}, {"content": [{"type": "thinking"}], "stop_reason": "max_tokens"}],
)
def test_answer_without_text_is_an_error_not_a_clean_review(data):
    with pytest.raises(ProviderError):
        extract_text(data)
