# factory.py
# The Manufacturing Unit's hazards (Step 17):
#   conveyor belts  map tiles e w n s (east, west, north, south): they carry
#                   you, and on a race track they push cars sideways
#   presses         slam down on a rhythm; under one when it slams = the loop resets
#   robot arms      swing round a pivot; touching an arm = the loop resets
# Presses and arms are listed in the level file ("presses", "arms").
#
# Presses and arms run on loop time only, so every loop they're in exactly
# the same place at the same moment: their rhythm is something you learn.

import math

import pygame

import settings

TILE = settings.TILE_SIZE

# Which way each belt symbol pushes, as (x, y) with y growing downward.
BELT_DIRECTIONS = {"e": (1, 0), "w": (-1, 0), "n": (0, -1), "s": (0, 1)}


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


# ---------------- conveyor belts ----------------

def belt_push(belts, point):
    """The direction the belt under a world point pushes, or None."""
    tile = (int(point[0] // TILE), int(point[1] // TILE))
    return belts.get(tile)


def draw_belts(screen, camera, belts, elapsed):
    """Chevrons that slide along each belt, so you can see which way it runs."""
    shift = (elapsed * settings.BELT_SPEED) % TILE  # how far the chevrons have moved
    for (col, row), (dx, dy) in belts.items():
        box = camera.to_screen(tile_rect(col, row))
        pygame.draw.rect(screen, settings.BELT, box)
        centre = pygame.Vector2(box.center) + pygame.Vector2(dx, dy) * (shift - TILE / 2)
        forward = pygame.Vector2(dx, dy)
        side = pygame.Vector2(-dy, dx)
        tip = centre + forward * 5
        points = [tip - forward * 9 + side * 7, tip, tip - forward * 9 - side * 7]
        if box.collidepoint(centre):
            pygame.draw.lines(screen, settings.BELT_ARROW, False, points, 2)


# ---------------- presses ----------------

class Press:
    """A press over a block of tiles. Every PRESS_CYCLE seconds it slams down
    for PRESS_DOWN seconds; for PRESS_WARN seconds before that, it glows red
    as a warning. 'offset' shifts its rhythm, so a row of presses can slam
    one after another."""

    def __init__(self, data, area):
        left, top, right, bottom = data["rect"]
        self.rect = pygame.Rect(left * TILE, top * TILE, (right - left + 1) * TILE, (bottom - top + 1) * TILE)
        self.offset = data.get("offset", 0.0)
        self.area = area

    def phase(self, loop_time):
        return (loop_time - self.offset) % settings.PRESS_CYCLE

    def is_down(self, loop_time):
        return self.phase(loop_time) < settings.PRESS_DOWN

    def is_warning(self, loop_time):
        return self.phase(loop_time) >= settings.PRESS_CYCLE - settings.PRESS_WARN

    def crushes(self, player_rect, loop_time):
        # Only the player's middle counts, so brushing the edge is safe.
        return self.is_down(loop_time) and self.rect.collidepoint(player_rect.center)

    def draw(self, screen, camera, loop_time):
        box = camera.to_screen(self.rect)
        if self.is_down(loop_time):
            pygame.draw.rect(screen, settings.PRESS, box)
            pygame.draw.rect(screen, settings.BACKGROUND, box, width=3)
        else:
            # Raised: just its shadow, turning red when it's about to slam.
            colour = settings.PRESS_WARN_COLOUR if self.is_warning(loop_time) else settings.PRESS
            pygame.draw.rect(screen, colour, box, width=3)
            for x in range(box.left + 6, box.right - 4, 10):  # hazard stripes on the shadow
                pygame.draw.line(screen, colour, (x, box.top + 3), (x + 6, box.top + 9), 2)


# ---------------- robot arms ----------------

class RobotArm:
    """An assembly-line arm swinging round a pivot at a steady speed
    (degrees per second; negative = anticlockwise). Deadly along its length."""

    def __init__(self, data, area):
        col, row = data["pivot"]
        self.pivot = pygame.Vector2(tile_rect(col, row).center)
        self.length = data["length"] * TILE
        self.speed = data["speed"]
        self.start = data.get("start", 0)
        self.area = area

    def tip(self, loop_time):
        angle = self.start + self.speed * loop_time
        return self.pivot + pygame.Vector2(self.length, 0).rotate(angle)

    def hits(self, player_rect, loop_time):
        """Is the player's middle within reach of the arm? We measure the
        distance from a point to a line SEGMENT (pivot to tip)."""
        point = pygame.Vector2(player_rect.center)
        tip = self.tip(loop_time)
        arm = tip - self.pivot
        share = max(0.0, min(1.0, (point - self.pivot).dot(arm) / arm.length_squared()))
        closest = self.pivot + arm * share
        return point.distance_to(closest) < settings.ARM_WIDTH / 2 + settings.PLAYER_SIZE / 2

    def draw(self, screen, camera, loop_time):
        pivot = pygame.Vector2(camera.to_screen(pygame.Rect(self.pivot, (0, 0))).topleft)
        tip = pivot + (self.tip(loop_time) - self.pivot)
        pygame.draw.line(screen, settings.ARM, pivot, tip, settings.ARM_WIDTH)
        pygame.draw.circle(screen, settings.ARM_JOINT, pivot, 12)
        # The claw at the end.
        direction = (tip - pivot).normalize()
        for turn in (40, -40):
            pygame.draw.line(screen, settings.ARM_JOINT, tip, tip + direction.rotate(turn) * 12, 4)


def arm_sweep_seconds(arm):
    """How long one full turn takes (handy for tests and level design)."""
    return 360 / abs(arm.speed) if arm.speed else math.inf
