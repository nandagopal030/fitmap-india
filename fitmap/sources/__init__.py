"""Event sources. Each module exposes:

    NAME       short id shown in the UI
    TITLE      human name
    HOME       page to credit / link to
    fetch()    -> list of normalised events (fitmap.model.make_event); raise on failure

Add a source = add a module here and list it in ALL. A failing source never breaks the others:
the store keeps that source's last good result.
"""
from . import aims, alpha, audax, clubs, curated, itf, luma, marathonindia

# Order = priority when two sources list the same event (the first one's details are kept).
ALL = [marathonindia, aims, itf, alpha, audax, clubs, luma, curated]
