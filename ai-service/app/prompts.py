"""Prompt templates are stored as versioned files in prompts/<name>/<version>.md (not in the code).

File format:
    ---              (front matter with name, version, description)
    ---
    # system
    ...
    # user
    ...  ($variables are filled in with string.Template)
"""

from dataclasses import dataclass
from pathlib import Path
from string import Template

import yaml

from app.config import get_settings


@dataclass
class PromptTemplate:
    name: str
    version: str
    description: str
    system: str
    user: str

    def render(self, **variables) -> tuple[str, str]:
        return Template(self.system).substitute(variables), Template(self.user).substitute(variables)


def prompts_dir() -> Path:
    return Path(get_settings().prompts_dir)


def load_template(name: str, version: str) -> PromptTemplate:
    raw = (prompts_dir() / name / f"{version}.md").read_text(encoding="utf-8")
    _, front, body = raw.split("---", 2)
    meta = yaml.safe_load(front) or {}
    sections = {"system": [], "user": []}
    current = None
    for line in body.splitlines():
        if line.strip().lower() in {"# system", "# user"}:
            current = line.strip()[2:].lower()
            continue
        if current:
            sections[current].append(line)
    return PromptTemplate(
        name=name,
        version=version,
        description=meta.get("description", ""),
        system="\n".join(sections["system"]).strip(),
        user="\n".join(sections["user"]).strip(),
    )


def active_versions() -> dict[str, str]:
    manifest = yaml.safe_load((prompts_dir() / "manifest.yaml").read_text(encoding="utf-8"))
    versions = dict(manifest["active"])
    # optional override from the environment, e.g. PROMPT_VERSIONS="verify=v1"
    for item in get_settings().prompt_versions.split(","):
        if "=" in item:
            key, value = item.split("=", 1)
            versions[key.strip()] = value.strip()
    return versions


def get_active(name: str) -> PromptTemplate:
    return load_template(name, active_versions()[name])


def list_prompts() -> dict:
    active = active_versions()
    result = {}
    for folder in sorted(p for p in prompts_dir().iterdir() if p.is_dir()):
        versions = []
        for file in sorted(folder.glob("v*.md")):
            template = load_template(folder.name, file.stem)
            versions.append({"version": file.stem, "description": template.description})
        result[folder.name] = {"active": active.get(folder.name), "versions": versions}
    return result
