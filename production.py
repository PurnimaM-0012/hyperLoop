# production.py
# Making a destroyed part again (Step 18).
#
# A ProductionChain is a list of STEPS done at stations on the map, in
# order. Each step may have a puzzle (a dial setting, say) or just need you
# to be there. Finish the last step and the chain's part appears, ready to
# pick up. Until then, that part doesn't exist this loop.
#
# Most steps are LOOP state: the loop rewinds them. A step marked
# "persistent" (like casting a mould from the time-resistant material)
# survives every loop once done: it's saved as a flag in Progress.
#
# Torn blueprint PAGES lie around the level too: walk over one to find it.
# Finding is knowledge, so it's saved as a flag as well.

import pygame

import settings
from puzzles import make_puzzle

TILE = settings.TILE_SIZE


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


class Step:
    def __init__(self, data, level_id, area):
        self.name = data["name"]
        self.rect = tile_rect(*data["tile"])
        self.area = area
        self.persistent = data.get("persistent", False)
        self.flag = f"{level_id}:{data['id']}"   # the Progress flag, if persistent
        self.puzzle = make_puzzle(data["puzzle"]) if data.get("puzzle") else None
        self.done_message = data.get("done_message", f"{self.name}: done")
        self.done_this_loop = False

    def is_done(self, progress):
        return self.done_this_loop or (self.persistent and self.flag in progress.flags)

    def reset(self):
        self.done_this_loop = False
        if self.puzzle:
            self.puzzle.reset()


class ProductionChain:
    def __init__(self, data, level_id, area):
        self.part_symbol = data["part"]            # which part this chain makes
        self.steps = [Step(step, level_id, area) for step in data["steps"]]
        self.area = area

    def reset(self):
        for step in self.steps:
            step.reset()

    def next_step(self, progress):
        """The first step not done yet, or None when the chain is complete."""
        for step in self.steps:
            if not step.is_done(progress):
                return step
        return None

    def complete(self, progress):
        return self.next_step(progress) is None


def draw_station(screen, camera, step, progress, is_next):
    """A machine on the floor: green when its step is done, with a light
    when it's the next one to use."""
    box = camera.to_screen(step.rect).inflate(-6, -6)
    colour = settings.STATION_DONE if step.is_done(progress) else settings.STATION
    pygame.draw.rect(screen, colour, box, border_radius=4)
    pygame.draw.rect(screen, settings.BACKGROUND, box, width=2, border_radius=4)
    if is_next:
        pygame.draw.circle(screen, settings.HIGHLIGHT, box.center, 4)


class Page:
    """A torn blueprint page lying on the floor. Walk over it to find it."""

    def __init__(self, data, level_id, area):
        self.rect = tile_rect(*data["tile"])
        self.area = area
        self.flag = f"{level_id}:page{data['strip']}"

    def draw(self, screen, camera, progress):
        if self.flag in progress.flags:
            return
        sheet = camera.to_screen(self.rect).inflate(-12, -8)
        pygame.draw.polygon(screen, settings.PAGE,
                            [sheet.topleft, (sheet.right - 5, sheet.top), sheet.bottomright, sheet.bottomleft])
        for y in (sheet.top + 6, sheet.top + 11, sheet.top + 16):
            pygame.draw.line(screen, settings.BLUEPRINT, (sheet.left + 3, y), (sheet.right - 4, y), 1)
