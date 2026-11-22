from .base import SiteAdapter
from .pazar3 import Pazar3Adapter

# Register new sites here.
SITES: dict[str, type[SiteAdapter]] = {
    Pazar3Adapter.name: Pazar3Adapter,
}

__all__ = ["SITES", "SiteAdapter"]
