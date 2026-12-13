import pytest

from app import prompts
from app.config import get_settings

VARIABLES = {
    "classify": {"text": "t", "types": "a, b"},
    "extract": {"text": "t", "document_type": "transcript", "fields": "- gpa"},
    "verify": {
        "programme": "p",
        "today": "2026-01-01",
        "document_type": "x",
        "fields_json": "{}",
        "notes": "-",
        "context": "[S1] rule",
        "text": "t",
    },
    "report": {"programme": "p", "documents_json": "[]"},
}


def test_every_prompt_version_loads_and_renders():
    listed = prompts.list_prompts()
    assert set(listed) == set(VARIABLES)
    for name, info in listed.items():
        assert info["active"] in [v["version"] for v in info["versions"]]
        for version in info["versions"]:
            system, user = prompts.load_template(name, version["version"]).render(**VARIABLES[name])
            assert system and user
            assert "$" not in system + user, f"{name}/{version['version']} has an unfilled variable"


def test_prompts_ask_for_json_only():
    for name in VARIABLES:
        assert "JSON only" in prompts.get_active(name).system


def test_version_override_from_environment(monkeypatch):
    monkeypatch.setattr(get_settings(), "prompt_versions", "verify=v1")
    assert prompts.active_versions()["verify"] == "v1"


def test_missing_variable_raises():
    with pytest.raises(KeyError):
        prompts.get_active("classify").render(text="only text")
