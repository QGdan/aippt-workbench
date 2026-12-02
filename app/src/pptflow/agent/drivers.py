"""Decision-driver seam; task persistence and tool execution stay in the host loop."""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from ..providers.text import generate


class DecisionDriver(Protocol):
    def decide(self, context: dict, output_schema: dict, directory: Path) -> dict:
        """Return one decision; reuse persisted provider responses when continuing a task."""
        ...


@dataclass
class ModelDecisionDriver:
    config: dict
    key_for: Callable[[Path], str | None]
    system: str
    stable_prefix: bool = False

    def decide(self, context, output_schema, directory):
        return generate(self.config, self.system, context, output_schema, directory,
                        api_key=self.key_for(directory), resume=True,
                        prompt_layout='segmented' if self.stable_prefix else 'legacy')
