"""
Config loader for the generic scraper: reads a config YAML and validates it against engine/models.py.
"""
from typing import Any, Dict

import yaml
from pydantic import ValidationError

from .models import CrawlerConfig


class InvalidConfig(ValueError):
    pass


def load_model(config_path: str) -> CrawlerConfig:
    """The validated config; unknown keys, wrong values and missing fields name the place in the file."""
    with open(config_path, 'r', encoding='utf-8') as f:
        raw = yaml.safe_load(f)
    try:
        return CrawlerConfig.model_validate(raw)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(Datei)'}: {err['msg']}" for err in e.errors()
        )
        raise InvalidConfig(f"{config_path}: {problems}") from None


def load_config(config_path: str) -> Dict[str, Any]:
    """The validated config as the plain dict the scraper engine works with."""
    return load_model(config_path).engine_dict()


def get_selector_config(selectors: Dict, field: str) -> Dict[str, Any]:
    """Get selector config for a field, handling both simple and complex formats."""
    selector_def = selectors.get(field, {})

    if isinstance(selector_def, str):
        # Simple format: just the CSS selector
        return {
            'selector': selector_def,
            'attribute': 'text',
            'prefix': '',
            'fallback': None
        }
    elif isinstance(selector_def, dict):
        # Complex format with options
        return {
            'selector': selector_def.get('selector', ''),
            'attribute': selector_def.get('attribute', 'text'),
            'prefix': selector_def.get('prefix', ''),
            'regex': selector_def.get('regex'),
            'exclude': selector_def.get('exclude'),
            'date_format': selector_def.get('date_format'),
            'fallback': selector_def.get('fallback'),
            'default': selector_def.get('default'),
            'template': selector_def.get('template'),
            'item_id_attribute': selector_def.get('item_id_attribute'),
            'from_page': selector_def.get('from_page', False)
        }

    return {'selector': '', 'attribute': 'text', 'prefix': '', 'fallback': None}
