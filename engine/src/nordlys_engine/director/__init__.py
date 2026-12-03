"""Light director.

Scenes are data. The director changes them on phrase boundaries, plans a
build-up and a hit around ``drop_in``, and skips recently used scenes.
"""

from nordlys_engine.director.director import Decision, Director
from nordlys_engine.director.scenes import AUTOMATIC_SCENES, SCENES
from nordlys_engine.director.show import Show

__all__ = [
    "AUTOMATIC_SCENES",
    "SCENES",
    "Decision",
    "Director",
    "Show",
]
