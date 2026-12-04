# runtime/crawler_import.py
"""
Makes crawlers/<id>/ importable under a valid module name.

Crawler folders are named by their id (001_senioren, 004_zufaellig-nix-vor). Such names are no valid
Python identifiers, so `from crawlers.001_senioren.workflow import ...` is a syntax error. Temporal's
workflow sandbox re-imports every workflow exactly with such a statement, so workflows in crawler folders
need a valid name: crawlers.c_<id> with '-' as '_' (crawlers.c_001_senioren). This finder maps that name to
the folder; submodules (workflow, activities) are then found through the package path as usual.
"""
import importlib.abc
import importlib.util
import sys

from runtime.paths import crawlers_root

PREFIX = "crawlers.c_"


def module_name(crawler_id: str) -> str:
    return PREFIX + crawler_id.replace("-", "_")


class CrawlerFolderFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        # Only the package itself; crawlers.c_<id>.workflow is found via its __path__
        if not fullname.startswith(PREFIX) or "." in fullname[len(PREFIX):]:
            return None
        wanted = fullname[len(PREFIX):]
        for folder in crawlers_root().iterdir():
            if folder.name.replace("-", "_") == wanted and (folder / "__init__.py").exists():
                return importlib.util.spec_from_file_location(
                    fullname, folder / "__init__.py", submodule_search_locations=[str(folder)]
                )
        return None


def install() -> None:
    """Idempotent; the parent package `crawlers` (crawlers/__init__.py) must be importable too."""
    if str(crawlers_root().parent) not in sys.path:
        sys.path.append(str(crawlers_root().parent))
    if not any(isinstance(f, CrawlerFolderFinder) for f in sys.meta_path):
        sys.meta_path.append(CrawlerFolderFinder())
