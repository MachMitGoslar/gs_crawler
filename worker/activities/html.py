"""HTML pages from templates in crawlers/<id>/: data as embedded JSON, text always escaped."""
import json
from html import escape
from typing import Any

from runtime.paths import crawlers_root


def json_for_script(data: Any) -> str:
    """JSON that is safe inside <script>: no </script>, no HTML entities, no JS line separators."""
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )


def render_template(crawler_id: str, template: str, json_values: dict[str, Any] | None = None,
                    text_values: dict[str, str] | None = None) -> str:
    """Fill the placeholders __NAME__ of crawlers/<id>/<template>.

    json_values are embedded with json_for_script (for <script> blocks), text_values are HTML-escaped
    (for element content and attributes). Raw HTML from a source never goes into a page this way.
    """
    html = (crawlers_root() / crawler_id / template).read_text(encoding="utf-8")
    for name, value in (json_values or {}).items():
        html = html.replace(f"__{name}__", json_for_script(value))
    for name, value in (text_values or {}).items():
        html = html.replace(f"__{name}__", escape(str(value), quote=True))
    return html
