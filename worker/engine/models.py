"""
Schema of a config crawler (crawlers/<id>/config.yaml), see docs/crawler-config.md.

Unknown keys are refused, so a typo (`selecter:`, `strategy: newest`) fails when the config is loaded instead of
silently producing empty or wrong output. The models also travel through Temporal (pydantic data converter).
"""
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DURATION_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(s|m|h)?\s*$")
UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Selector(Strict):
    """One field; a plain string is the CSS selector with all defaults."""
    selector: str = ""
    attribute: str = "text"          # text or an HTML attribute (href, src, data-...)
    prefix: str = ""                 # put in front of relative URLs
    regex: Optional[str] = None      # keep the first group (or the whole match)
    exclude: Optional[str] = None    # child elements removed before reading the text
    fallback: Optional[str] = None   # selector matched nothing
    default: Optional[str] = None    # no selector or empty value
    date_format: Optional[str] = None  # published_at only: strptime pattern or epoch_ms_hex
    from_page: bool = False          # read from the whole page instead of the container
    # items.call_to_action_url of nested configs: URL built from a template and an attribute of the item
    template: Optional[str] = None
    item_id_attribute: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _plain_selector(cls, value: Any) -> Any:
        return {"selector": value} if isinstance(value, str) else value

    @field_validator("regex")
    @classmethod
    def _valid_regex(cls, value: Optional[str]) -> Optional[str]:
        if value:
            re.compile(value)
        return value


class Items(Strict):
    """Nested configs: entries inside each container."""
    selector: str
    image_url: Optional[Selector] = None
    call_to_action_url: Optional[Selector] = None


class Selectors(Strict):
    container: str = Field(min_length=1)
    title: Optional[Selector] = None
    description: Optional[Selector] = None
    image_url: Optional[Selector] = None
    call_to_action_url: Optional[Selector] = None
    published_at: Optional[Selector] = None
    category_title: Optional[Selector] = None
    items: Optional[Items] = None


class PostProcess(Strict):
    single_description_template: Optional[str] = None   # placeholders {title}, {description}, {count}


class OutputFile(Strict):
    enabled: bool = False
    filename: Optional[str] = None
    title_override: Optional[str] = None
    image_override: Optional[str] = None
    cta_override: Optional[str] = None   # placeholder {all_filename}


class Output(Strict):
    single: OutputFile = Field(default_factory=OutputFile)
    all: OutputFile = Field(default_factory=OutputFile)


class Selection(Strict):
    strategy: Literal["first", "random", "latest"] = "random"


def parse_duration(value: Any) -> float:
    """Seconds from 30, "30s", "2m" or "1h"."""
    match = DURATION_PATTERN.match(str(value))
    if not match:
        raise ValueError(f"'{value}' ist keine Dauer (z. B. 30s, 2m)")
    return float(match.group(1)) * UNIT_SECONDS[match.group(2) or "s"]


class Retry(Strict):
    """How often a run tries again (fetching, and fetching again when the page came without entries)."""
    max_attempts: int = Field(default=3, ge=1, le=10)
    initial_interval: float = 5      # seconds; also "5s", "1m"
    timeout: float = 60              # per step

    @field_validator("initial_interval", "timeout", mode="before")
    @classmethod
    def _duration(cls, value: Any) -> float:
        return parse_duration(value)


class CrawlerConfig(Strict):
    id: str = Field(pattern=r"^\d{3}_[\w-]+$")
    name: str = ""
    url: str = Field(pattern=r"^https?://")
    base_url: str = ""
    type: Literal["simple", "nested"] = "simple"
    # Only for reading old configs; the schedule that applies is the one in crawlers.yaml
    schedule: Optional[str] = None
    run_on_start: bool = True
    sort: Optional[Literal["latest"]] = None
    selectors: Selectors
    post_process: PostProcess = Field(default_factory=PostProcess)
    output: Output
    selection: Selection = Field(default_factory=Selection)
    retry: Retry = Field(default_factory=Retry)

    @model_validator(mode="after")
    def _consistent(self) -> "CrawlerConfig":
        self.name = self.name or self.id
        self.base_url = self.base_url or self.url
        if self.type == "nested" and not self.selectors.items:
            raise ValueError("type: nested braucht selectors.items")
        if self.selection.strategy == "latest" and not self.selectors.published_at:
            raise ValueError("selection.strategy: latest braucht selectors.published_at")
        if self.sort == "latest" and not self.selectors.published_at:
            raise ValueError("sort: latest braucht selectors.published_at")
        if not (self.output.single.enabled or self.output.all.enabled):
            raise ValueError("output: weder single noch all ist enabled")
        return self

    @property
    def single_filename(self) -> str:
        return self.output.single.filename or f"{self.id}.json"

    @property
    def all_filename(self) -> str:
        return self.output.all.filename or f"{self.id}-alle.json"

    def engine_dict(self) -> dict:
        """The plain dict the scraper engine works with; unset options are left out as before."""
        return self.model_dump(exclude_none=True)
