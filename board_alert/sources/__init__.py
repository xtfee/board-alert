"""Where listings come from. A source has a name, search() and complete()."""
from .olx import Olx
from .vinted import Vinted

SOURCES = {"olx": Olx, "vinted": Vinted}
