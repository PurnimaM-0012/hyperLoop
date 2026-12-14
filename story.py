# story.py
# Story pieces that live in a level (Step 14):
#   Intro     the start sequence: an NPC wakes you, talks, then runs off
#   Keypad    a locked door's code panel: fingerprints, 3 tries, then an ambush
#   draw_hint a drawing scratched on a wall, with its inscription
#
# The words, the password and positions all come from the level file
# ("intro", "keypad", "hints"), so they can change without touching code.
# Everything here is LOOP state: each new loop starts them fresh.

import math

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_centre(col, row):
    return pygame.Vector2(col * TILE + TILE / 2, row * TILE + TILE / 2)


def draw_text_box(screen, fonts, lines, title=None):
    """A box along the bottom of the screen for dialogue and inscriptions."""
    box = pygame.Rect(40, settings.SCREEN_HEIGHT - 150, settings.SCREEN_WIDTH - 80, 120)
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


# ---------------- the keypad ----------------

KEYS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class Keypad:
    """The code panel on a locked door. Some keys are smudged with
    fingerprints: they're in the code, but the smudges don't tell you the order.
    Three wrong codes and the police robots ambush you (the loop resets)."""

    def __init__(self, data):
        self.password = data["password"].upper()
        self.smudged = data["smudged"].upper()
        self.reset()

    def reset(self):
        self.typed = ""
        self.tries_left = settings.KEYPAD_TRIES
        self.message = ""

    def handle_event(self, event):
        """Returns "close", "correct", "ambush" or None."""
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key == pygame.K_BACKSPACE:
            self.typed = self.typed[:-1]
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if not self.typed:
                return None
            if self.typed == self.password:
                return "correct"
            self.tries_left -= 1
            self.typed = ""
            if self.tries_left == 0:
                return "ambush"
            self.message = f"Wrong code. {self.tries_left} tr{'y' if self.tries_left == 1 else 'ies'} left."
        elif event.unicode and event.unicode.upper() in KEYS and len(self.typed) < len(self.password):
            # event.unicode is the character the key typed, like "s" or "7".
            self.typed += event.unicode.upper()
            self.message = ""
        return None

    def draw(self, screen, fonts):
        panel = pygame.Rect(0, 0, 520, 380)
        panel.center = (settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2 + 20)
        pygame.draw.rect(screen, settings.HUD_BAR, panel, border_radius=10)
        pygame.draw.rect(screen, settings.DIM_TEXT, panel, width=2, border_radius=10)
        title = fonts["medium"].render("Door keypad", True, settings.TEXT)
        screen.blit(title, title.get_rect(midtop=(panel.centerx, panel.top + 12)))

        # The code so far: one box per character of the password.
        size, gap = 40, 10
        count = len(self.password)
        left = panel.centerx - (count * size + (count - 1) * gap) // 2
        for i in range(count):
            box = pygame.Rect(left + i * (size + gap), panel.top + 56, size, size)
            pygame.draw.rect(screen, settings.DIM_TEXT, box, width=2)
            if i < len(self.typed):
                char = fonts["medium"].render(self.typed[i], True, settings.HIGHLIGHT)
                screen.blit(char, char.get_rect(center=box.center))

        # The keys, 9 to a row. Smudged ones carry grey fingerprint blobs.
        key_size, key_gap, per_row = 40, 8, 9
        grid_left = panel.centerx - (per_row * key_size + (per_row - 1) * key_gap) // 2
        for i, char in enumerate(KEYS):
            col, row = i % per_row, i // per_row
            key = pygame.Rect(grid_left + col * (key_size + key_gap),
                              panel.top + 116 + row * (key_size + key_gap), key_size, key_size)
            pygame.draw.rect(screen, settings.KEYPAD_KEY, key, border_radius=4)
            if char in self.smudged:
                for dx, dy in ((-6, -4), (5, 3), (-2, 7)):
                    pygame.draw.circle(screen, settings.FINGERPRINT, (key.centerx + dx, key.centery + dy), 7)
            label = fonts["small"].render(char, True, settings.TEXT)
            screen.blit(label, label.get_rect(center=key.center))

        info = self.message or f"{self.tries_left} tries before the alarm"
        colour = settings.TIMER_WARNING if self.message else settings.DIM_TEXT
        line = fonts["small"].render(info, True, colour)
        screen.blit(line, line.get_rect(midbottom=(panel.centerx, panel.bottom - 34)))
        keys = fonts["small"].render("Type the code   Enter: try   Backspace: delete   Esc: step back",
                                     True, settings.DIM_TEXT)
        screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))


# ---------------- drawings on walls ----------------

def draw_hint_picture(screen, camera, hint, elapsed):
    """The inmate's drawing, scratched where the hint is. Only "sun" exists so far."""
    centre = camera.to_screen(pygame.Rect(tile_centre(*hint["tile"]), (0, 0))).topleft
    if hint.get("picture") == "sun":
        pygame.draw.circle(screen, settings.HINT_DRAWING, centre, 7, width=2)
        for i in range(8):  # eight rays
            direction = pygame.Vector2(1, 0).rotate(i * 45)
            pygame.draw.line(screen, settings.HINT_DRAWING, centre + direction * 10, centre + direction * 14, 2)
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
