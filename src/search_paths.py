"""A process handles exactly one library. Configure before loading search modules."""
from pathlib import Path
from .library import config, root_for


def use(root, data=None):
    global ROOT, DATA, CATALOG
    ROOT = Path(root).expanduser().resolve()
    DATA = Path(data).resolve() if data else ROOT / ".shanhai"
    CATALOG = DATA / "catalog.json"
    if not data and DATA.resolve() != DATA:
        raise ValueError("The search directory must be inside the library.")
    for name in ("catalog.json", "fulltext.sqlite3", "topics.sqlite3", "search-private.json", "fulltext.lock"):
        path = DATA / name
        if path.resolve() != path:
            raise ValueError("Redirected search files are unsupported.")


use(root_for(config()))
