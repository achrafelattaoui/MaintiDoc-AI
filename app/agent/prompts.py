"""Prompt loader and version tracking for agent templates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class PromptTemplate(BaseModel):
    """Holds a versioned prompt definition with system and user templates."""

    name: str
    version: str
    description: str = ""
    system_prompt: str
    user_template: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    def format_user_prompt(self, **kwargs: Any) -> str:
        """Format the user template with provided variables."""
        return self.user_template.format(**kwargs)


class PromptRegistry:
    """Manages loading and version verification of YAML prompt files."""

    def __init__(self, prompts_dir: Path | str = "prompts") -> None:
        self.prompts_dir = Path(prompts_dir)
        self._cache: dict[str, PromptTemplate] = {}

    def get_prompt(self, name: str) -> PromptTemplate:
        """Load prompt by name (e.g. 'answer_v1' or 'answer_v1.yaml')."""
        key = name if name.endswith(".yaml") else f"{name}.yaml"
        if key in self._cache:
            return self._cache[key]

        file_path = self.prompts_dir / key
        if not file_path.is_file():
            raise FileNotFoundError(f"Prompt template file not found: {file_path}")

        raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
        template = PromptTemplate(
            name=raw.get("name", name),
            version=str(raw.get("version", "1.0.0")),
            description=raw.get("description", ""),
            system_prompt=raw.get("system_prompt", "").strip(),
            user_template=raw.get("user_template", "").strip(),
            metadata=raw.get("metadata", {}),
        )
        self._cache[key] = template
        return template

    def get_prompt_version(self, name: str) -> str:
        """Retrieve version string for tracking."""
        try:
            return self.get_prompt(name).version
        except Exception:
            return "unknown"
