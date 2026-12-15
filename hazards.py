# hazards.py
# The Nuclear Plant's hazards (Step 16). They are drawn on the map with tile
# symbols (see levels/tiles.json and level.py):
#   z = radiation zone   % = steam vent   f = basement that floods with coolant
# plus the reactor's temperature, a second timer that runs alongside the loop.
#
# Like the traps, all of this is LOOP state: a new loop starts it fresh.

import math

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_of(point):
    """The (column, row) of the tile under a world point."""
    return (int(point[0] // TILE), int(point[1] // TILE))


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


# ---------------- radiation ----------------

class Dosimeter:
    """How much radiation you've soaked up. It fills while you stand in a
    radiation zone and slowly drains outside one. Full = radiation sickness,
    and the loop resets. So you can dash through a zone, but not dawdle."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.dose = 0.0  # in seconds of exposure

    def update(self, dt, in_zone):
        if in_zone:
            self.dose += dt
        else:
            self.dose = max(0.0, self.dose - settings.RADIATION_RECOVERY * dt)
        return self.dose >= settings.RADIATION_LIMIT  # True = too much

    def share(self):
        return min(1.0, self.dose / settings.RADIATION_LIMIT)


def draw_radiation(screen, camera, tiles, elapsed):
    """A slow glow over radiation tiles, so they look dangerous, not just green."""
    alpha = int(40 + 25 * (math.sin(elapsed * 3) + 1))
    glow = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    glow.fill((*settings.RADIATION_GLOW, alpha))
    for col, row in tiles:
        screen.blit(glow, camera.to_screen(tile_rect(col, row)))


# ---------------- steam vents ----------------

def vent_is_bursting(col, loop_time):
    """Each vent bursts for VENT_ON_TIME seconds out of every VENT_CYCLE.
    Vents further right start a little later (VENT_WAVE seconds per column),
    so the bursts sweep across the hall like a wave you can time."""
    phase = (loop_time - col * settings.VENT_WAVE) % settings.VENT_CYCLE
    return phase < settings.VENT_ON_TIME


def draw_vents(screen, camera, vents, loop_time):
    for col, row in vents:
        box = camera.to_screen(tile_rect(col, row))
        # The grate: three slots.
        for i in range(3):
            slot = pygame.Rect(box.left + 6, box.top + 7 + i * 8, box.width - 12, 3)
            pygame.draw.rect(screen, settings.BACKGROUND, slot)
        if vent_is_bursting(col, loop_time):
            # A burst of steam: a few overlapping puffs.
            for dx, dy, r in ((0, -4, 13), (-7, 3, 10), (7, 4, 10)):
                pygame.draw.circle(screen, settings.STEAM, (box.centerx + dx, box.centery + dy), r)


# ---------------- the flooding basement ----------------

def draw_flood(screen, camera, tiles, flooded, elapsed):
    """Flooded basement tiles are deep coolant (deadly); before the flood
    they're just a damp channel."""
    if not flooded:
        return
    water = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    water.fill((*settings.COOLANT_FLOOD, 210))
    for col, row in tiles:
        box = camera.to_screen(tile_rect(col, row))
        screen.blit(water, box)
        # Ripples, so it reads as liquid.
        y = box.top + 8 + int(4 * math.sin(elapsed * 4 + col))
        pygame.draw.line(screen, settings.STEAM, (box.left + 6, y), (box.right - 6, y), 1)


# ---------------- the reactor ----------------

class Reactor:
    """The second timer. The leaking reactor heats up through every loop;
    if it reaches 100% before you route the coolant (the valve puzzle),
    it melts down and the loop resets. Once cooled, it stays safe for the
    rest of the loop."""

    def __init__(self, data):
        self.start = data["start"]                 # % at the start of a loop
        self.meltdown_after = data["meltdown_after"]  # seconds of loop time to reach 100%
        self.reset()

    def reset(self):
        self.temperature = float(self.start)
        self.cooled = False

    def update(self, dt):
        """Returns True on a meltdown."""
        if self.cooled:
            self.temperature = max(self.start, self.temperature - settings.REACTOR_COOLING * dt)
            return False
        self.temperature += (100 - self.start) / self.meltdown_after * dt
        return self.temperature >= 100

    def draw(self, screen, fonts, top_left):
        """A bar: green while cool, yellow, then red as it nears meltdown."""
        x, y = top_left
        share = min(1.0, self.temperature / 100)
        if self.cooled:
            colour = settings.WIN
        elif share < 0.6:
            colour = settings.STATUS_WARN
        else:
            colour = settings.TIMER_WARNING
        label = "Reactor: cooled" if self.cooled else f"Reactor {self.temperature:3.0f}%"
        text = fonts["small"].render(label, True, settings.TEXT)
        screen.blit(text, (x, y))
        bar = pygame.Rect(x + text.get_width() + 10, y + 4, 160, 12)
        pygame.draw.rect(screen, settings.HUD_BAR, bar.inflate(4, 4))
        filled = bar.copy()
        filled.width = round(bar.width * share)
        pygame.draw.rect(screen, colour, filled)
