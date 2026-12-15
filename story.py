# story.py
# Story pieces that live in a level (Step 14):
#   Intro     the start sequence: an NPC wakes you, talks, then runs off
#   draw_hint a drawing scratched on a wall, with its inscription
#
# The words, the password and positions all come from the level file
# ("intro", "hints"), so they can change without touching code.
# Locked doors and their puzzles (the keypad too) are in puzzles.py.
# Everything here is LOOP state: each new loop starts them fresh.

import math

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_centre(col, row):
    return pygame.Vector2(col * TILE + TILE / 2, row * TILE + TILE / 2)


def draw_text_box(screen, fonts, lines, title=None):
    """A box along the bottom of the screen for dialogue and inscriptions."""
    # Tall enough for the title and every line, sitting on the bottom edge.
    height = 28 + (28 if title else 0) + 26 * len(lines)
    box = pygame.Rect(40, settings.SCREEN_HEIGHT - 30 - height, settings.SCREEN_WIDTH - 80, height)
    pygame.draw.rect(screen, settings.HUD_BAR, box, border_radius=8)
    pygame.draw.rect(screen, settings.DIM_TEXT, box, width=2, border_radius=8)
    y = box.top + 14
    if title:
        screen.blit(fonts["small"].render(title, True, settings.HIGHLIGHT), (box.left + 18, y))
        y += 28
    for line, colour in lines:
        screen.blit(fonts["small"].render(line, True, colour), (box.left + 18, y))
        y += 26


# ---------------- the start sequence ----------------

class Intro:
    """Plays at the start of every loop in its level (it's the loop's first
    moment, after all). The loop timer waits until it's over.
    Enter: next line.  Space: skip the rest."""

    TALKING = "talking"
    FLEEING = "fleeing"
    DONE = "done"

    def __init__(self, data):
        self.speaker = data["npc"]
        self.lines = data["lines"]
        self.start = tile_centre(*data["npc_tile"])
        self.flee_to = tile_centre(*data["flee_to"])
        # Optional: a police bot's light glowing in the distance, from the
        # line where the NPC spots it ("bot_light": {"tile": [c, r], "from_line": n}).
        light = data.get("bot_light")
        self.bot_light = tile_centre(*light["tile"]) if light else None
        self.bot_light_line = light["from_line"] if light else 0
        self.reset()

    def reset(self):
        self.line = 0
        self.state = Intro.TALKING
        self.npc = pygame.Vector2(self.start)

    @property
    def done(self):
        return self.state == Intro.DONE

    def next_line(self):
        self.line += 1
        if self.line >= len(self.lines):
            self.state = Intro.FLEEING  # last line said: run!

    def skip(self):
        self.state = Intro.DONE

    def update(self, dt):
        if self.state != Intro.FLEEING:
            return
        to_exit = self.flee_to - self.npc
        step = settings.NPC_SPEED * dt
        if to_exit.length() <= step:
            self.state = Intro.DONE  # out of sight: the loop begins
        else:
            self.npc += to_exit.normalize() * step

    def draw_bot_light(self, screen, camera, elapsed):
        """A red police-bot light, far off in a doorway: a pulsing glow
        around a bright dot. Only the light shows, not the robot."""
        centre = camera.to_screen(pygame.Rect(self.bot_light, (0, 0))).topleft
        pulse = (math.sin(elapsed * 8) + 1) / 2  # 0..1, a few times a second
        radius = int(14 + pulse * 8)
        glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*settings.LASER, 70), (radius, radius), radius)
        screen.blit(glow, (centre[0] - radius, centre[1] - radius))
        pygame.draw.circle(screen, settings.LASER, centre, 3)

    def draw(self, screen, camera, fonts, elapsed=0.0):
        if self.state == Intro.DONE:
            return
        spotted = self.state == Intro.FLEEING or self.line >= self.bot_light_line
        if self.bot_light is not None and spotted:
            self.draw_bot_light(screen, camera, elapsed)
        body = pygame.Rect(0, 0, settings.PLAYER_SIZE, settings.PLAYER_SIZE)
        body.center = (round(self.npc.x), round(self.npc.y))
        pygame.draw.rect(screen, settings.PRISONER, camera.to_screen(body))
        if self.state == Intro.TALKING:
            draw_text_box(screen, fonts,
                          [(self.lines[self.line], settings.TEXT),
                           ("", settings.TEXT),
                           ("Enter: next     Space: skip", settings.DIM_TEXT)],
                          title=self.speaker)


# ---------------- drawings on walls ----------------

def draw_hint_picture(screen, camera, hint, elapsed):
    """A drawing where the hint is: "sun" (the Prison), "flask" (a chemistry
    whiteboard or chart), "light" (an optics diagram) or "note" (handwriting)."""
    centre = pygame.Vector2(camera.to_screen(pygame.Rect(tile_centre(*hint["tile"]), (0, 0))).topleft)
    picture = hint.get("picture")
    colour = settings.HINT_DRAWING
    if picture == "sun":
        pygame.draw.circle(screen, colour, centre, 7, width=2)
        for i in range(8):  # eight rays
            direction = pygame.Vector2(1, 0).rotate(i * 45)
            pygame.draw.line(screen, colour, centre + direction * 10, centre + direction * 14, 2)
    elif picture == "flask":
        pygame.draw.polygon(screen, colour, [centre + (-3, -10), centre + (3, -10), centre + (3, -3),
                                             centre + (9, 9), centre + (-9, 9), centre + (-3, -3)], 2)
    elif picture == "note":
        # A scrap of paper with writing on it.
        sheet = pygame.Rect(0, 0, 16, 20)
        sheet.center = centre
        pygame.draw.rect(screen, colour, sheet, width=2)
        for y in (sheet.top + 6, sheet.top + 10, sheet.top + 14):
            pygame.draw.line(screen, colour, (sheet.left + 4, y), (sheet.right - 4, y), 1)
    elif picture == "light":
        # A beam bending off a mirror.
        pygame.draw.line(screen, colour, centre + (-12, 6), centre + (0, 6), 2)
        pygame.draw.line(screen, colour, centre + (-4, 10), centre + (4, 2), 3)
        pygame.draw.line(screen, colour, centre + (0, 6), centre + (0, -10), 2)
    # A faint pulse so players notice there's something to read.
    if math.sin(elapsed * 3) > 0.6:
        pygame.draw.circle(screen, settings.HINT_DRAWING, centre, 18, width=1)


def hint_near(player_rect, hints):
    """The hint the player is standing next to, or None."""
    reach = player_rect.inflate(TILE, TILE)
    for hint in hints:
        col, row = hint["tile"]
        if reach.colliderect(pygame.Rect(col * TILE, row * TILE, TILE, TILE)):
            return hint
    return None
