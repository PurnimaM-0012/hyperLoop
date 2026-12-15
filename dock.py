# dock.py
# The Dock's hazards (Step 19):
#   tides     't' tiles are low pier boards: every TIDE_CYCLE seconds the
#             tide comes in and covers them for TIDE_HIGH seconds. Caught on
#             them then = swept off the pier, and the loop resets.
#   cranes    a crane swings a container back and forth along its rail;
#             under the container = crushed.
# On the race track, cranes DROP containers that block one lane at a time
# (see Track.drops in level.py and RaceScene).
#
# All of it runs on loop time, so each loop the sea and the cranes move
# exactly the same way: their timing is something you learn.

import math

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


# ---------------- tides ----------------

def tide_phase(loop_time):
    """Where the tide is in its cycle, from 0 to TIDE_CYCLE seconds.
    The last TIDE_HIGH seconds of each cycle are high water."""
    return loop_time % settings.TIDE_CYCLE


def tide_is_high(loop_time):
    return tide_phase(loop_time) >= settings.TIDE_CYCLE - settings.TIDE_HIGH


def tide_is_rising(loop_time):
    """The few seconds before high water: the boards start to get wet."""
    phase = tide_phase(loop_time)
    high_starts = settings.TIDE_CYCLE - settings.TIDE_HIGH
    return high_starts - settings.TIDE_WARN <= phase < high_starts


def draw_tide(screen, camera, tiles, loop_time):
    if tide_is_high(loop_time):
        water = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        water.fill((*settings.SEA, 235))
        for col, row in tiles:
            screen.blit(water, camera.to_screen(tile_rect(col, row)))
    elif tide_is_rising(loop_time):
        # Puddles creeping over the boards: a warning.
        for col, row in tiles:
            box = camera.to_screen(tile_rect(col, row))
            pygame.draw.ellipse(screen, settings.SEA, box.inflate(-14, -20))


def draw_tide_meter(screen, fonts, top_left, loop_time):
    """'Tide' and a bar that fills as the next high water comes in."""
    x, y = top_left
    if tide_is_high(loop_time):
        label, colour, share = "Tide: HIGH", settings.TIMER_WARNING, 1.0
    else:
        share = tide_phase(loop_time) / (settings.TIDE_CYCLE - settings.TIDE_HIGH)
        rising = tide_is_rising(loop_time)
        label = "Tide: rising" if rising else "Tide: low"
        colour = settings.STATUS_WARN if rising else settings.SEA
    text = fonts["small"].render(label, True, settings.TEXT)
    screen.blit(text, (x, y))
    bar = pygame.Rect(x + text.get_width() + 10, y + 4, 160, 12)
    pygame.draw.rect(screen, settings.HUD_BAR, bar.inflate(4, 4))
    filled = bar.copy()
    filled.width = round(bar.width * share)
    pygame.draw.rect(screen, colour, filled)


# ---------------- cranes ----------------

class Crane:
    """A container hanging from a crane, swinging between two points along
    its rail and back again every 'period' seconds. It slows at the ends and
    is fastest in the middle (an easing curve), like a real swinging load."""

    def __init__(self, data, area):
        size = data.get("size", [2, 2])
        self.size = (size[0] * TILE, size[1] * TILE)
        self.start = pygame.Vector2(tile_rect(*data["from"]).topleft)
        self.end = pygame.Vector2(tile_rect(*data["to"]).topleft)
        self.period = data["period"]
        self.offset = data.get("offset", 0.0)
        self.area = area

    def rect(self, loop_time):
        # (1 - cos) / 2 goes smoothly 0 -> 1 -> 0 over one period.
        share = (1 - math.cos(2 * math.pi * (loop_time + self.offset) / self.period)) / 2
        corner = self.start.lerp(self.end, share)
        return pygame.Rect(round(corner.x), round(corner.y), *self.size)

    def crushes(self, player_rect, loop_time):
        return self.rect(loop_time).collidepoint(player_rect.center)

    def draw(self, screen, camera, loop_time):
        # The rail it runs along, then the container itself.
        half = pygame.Vector2(self.size) / 2
        a = camera.to_screen(pygame.Rect(self.start + half, (0, 0))).topleft
        b = camera.to_screen(pygame.Rect(self.end + half, (0, 0))).topleft
        pygame.draw.line(screen, settings.CRANE_RAIL, a, b, 2)
        box = camera.to_screen(self.rect(loop_time))
        draw_container(screen, box)


def draw_container(screen, box):
    """A shipping container seen from above: a box with ribs."""
    pygame.draw.rect(screen, settings.CONTAINER, box)
    for x in range(box.left + 6, box.right - 2, 8):
        pygame.draw.line(screen, settings.CONTAINER_RIB, (x, box.top + 3), (x, box.bottom - 3), 2)
    pygame.draw.rect(screen, settings.BACKGROUND, box, width=2)
