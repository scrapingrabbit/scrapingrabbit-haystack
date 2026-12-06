"""ScrapingRabbit endpoints as Haystack Tools, built from the SDK's ENDPOINTS list."""
import json
from typing import Any, Callable, Dict, List, Optional

from haystack.core.serialization import generate_qualified_class_name
from haystack.tools import Tool, Toolset
from haystack.utils import Secret, deserialize_secrets_inplace
from scrapingrabbit import ENDPOINTS, ScrapingRabbit, ScrapingRabbitError

API_KEY_ENV = "SCRAPINGRABBIT_API_KEY"
DEFAULT_MAX_CHARS = 60_000
_NOT_CHARGED = " (failed calls are not charged)"
_BY_NAME = {endpoint["name"]: endpoint for endpoint in ENDPOINTS}


def _parameters(endpoint: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {p["name"]: {"type": "string", "description": p["description"]} for p in endpoint["params"]},
        "required": [p["name"] for p in endpoint["params"] if p["required"]],
        "additionalProperties": False,
    }


def _fit(data: Any, max_chars: int) -> str:
    """The result as JSON text, cut to max_chars with a note so one call can't flood the model's context."""
    text = json.dumps(data, ensure_ascii=False)
    if len(text) <= max_chars:
        return text
    note = (
        f"\n[Cut: showing {max_chars} of {len(text)} characters of JSON. The last record is incomplete. "
        "Ask for less (a narrower query or fewer items) to see the rest.]"
    )
    return text[: max_chars - len(note)] + note


class ScrapingRabbitToolset(Toolset):
    """One Tool per ScrapingRabbit endpoint (youtube_transcript, tiktok_profile_viewer, amazon_product_search, ...).

    Pass it to a Haystack Agent or chat generator as `tools`. The API key is read when a tool is first called, so
    building the toolset never fails for a missing key. Refusals raise `CODE: message (failed calls are not
    charged)`; an Agent hands that to the model as a tool error.
    """

    def __init__(
        self,
        api_key: Secret = Secret.from_env_var(API_KEY_ENV),
        include: Optional[List[str]] = None,
        max_chars: int = DEFAULT_MAX_CHARS,
    ) -> None:
        unknown = [name for name in include or [] if name not in _BY_NAME]
        if unknown:
            raise ValueError(f"Unknown tool name(s): {', '.join(unknown)}")
        if not isinstance(max_chars, int) or max_chars < 1000:
            raise ValueError("max_chars must be an integer of at least 1000")
        self.api_key = api_key
        self.include = list(include) if include is not None else None
        self.max_chars = max_chars
        self._client: Optional[ScrapingRabbit] = None
        wanted = self.include if self.include is not None else list(_BY_NAME)
        super().__init__(tools=[self._tool(_BY_NAME[name]) for name in wanted])

    def _get_client(self) -> ScrapingRabbit:
        if self._client is None:
            self._client = ScrapingRabbit(api_key=self.api_key.resolve_value())
        return self._client

    def _tool(self, endpoint: Dict[str, Any]) -> Tool:
        return Tool(
            name=endpoint["name"],
            # The API's description already says what a call costs.
            description=endpoint["description"] or endpoint["summary"],
            parameters=_parameters(endpoint),
            function=self._runner(endpoint),
        )

    def _runner(self, endpoint: Dict[str, Any]) -> Callable[..., str]:
        known = {p["name"] for p in endpoint["params"]}

        def run(**kwargs: Any) -> str:
            unknown = sorted(set(kwargs) - known)
            if unknown:
                raise ValueError(f"Unknown argument(s): {', '.join(unknown)}. Allowed: {', '.join(sorted(known)) or 'none'}.")
            # Every API parameter is a string; models sometimes send ids as numbers.
            params = {k: str(v) for k, v in kwargs.items() if v is not None}
            try:
                data = getattr(self._get_client(), endpoint["name"])(**params)
            except ScrapingRabbitError as error:
                # Only a refusal from the API (it has an HTTP status) is known to be free; a client-side timeout may still be charged.
                suffix = _NOT_CHARGED if error.status is not None else ""
                raise RuntimeError(f"{error}{suffix}") from error
            return _fit(data, self.max_chars)

        run.__name__ = endpoint["name"]
        return run

    def to_dict(self) -> Dict[str, Any]:
        # Serialize the settings, not the tools: they are rebuilt from the SDK's endpoint list on load.
        return {
            "type": generate_qualified_class_name(type(self)),
            "data": {"api_key": self.api_key.to_dict(), "include": self.include, "max_chars": self.max_chars},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScrapingRabbitToolset":
        init = dict(data["data"])
        deserialize_secrets_inplace(init, keys=["api_key"])
        return cls(**init)
