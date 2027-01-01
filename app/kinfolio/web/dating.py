"""Date photos: photos that belong together, and the clues to when they were taken. The work is in kinfolio/dating.py."""
from kinfolio import dating
from kinfolio.web import call
from kinfolio.web.many import chosen
from kinfolio.web.people import card, page_of
from kinfolio.web.timeline import covered


@call("dating/stacks")
def stacks(k, ask):
    limit, offset = page_of(ask, 20, 100)
    found = dating.stacks(k.a, limit, offset)
    return {**found, "stacks": covered(k, found["stacks"])}


@call("dating/clues")
def clues(k, ask):
    """A clue about somebody also has `who`: their card."""
    found, people = dating.clues(k.a, chosen(k, ask)), k.tree().people
    return {**found, "clues": [{**c, "who": card(k, c["id"])} if c.get("id") in people else c for c in found["clues"]]}
