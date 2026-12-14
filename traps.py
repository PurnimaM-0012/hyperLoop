# traps.py
# The Prison's traps (Step 13): laser beams, the poisonous moat (with rope
# bridges over it), and police robots. Touching any of them, or being seen
# by a robot, resets the loop.
#
# Lasers, mirror stands, the moat and rope posts are drawn on the MAP with
# tile symbols (see levels/tiles.json and level.py):
#   l = laser beam   o = mirror stand   ~ = poisonous moat   r = rope post
# Robots walk routes listed in the level file.
#
# Everything here is LOOP state: reset() puts it back for every new loop.

import math

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


# ---------------- lasers and mirrors ----------------

class LaserGroup:
    """One beam: a run of connected laser tiles that switch off together."""

    def __init__(self, tiles):
        self.tiles = tiles  # (column, row) of each laser tile
        tile_set = set(tiles)
        # The beam is a thin line through each tile, not the whole square,
        # so you can brush past the edge of a laser tile safely. It runs
        # left-right if the beam continues sideways, otherwise up-down.
        width = settings.LASER_WIDTH
        self.beams = []
        for col, row in tiles:
            rect = tile_rect(col, row)
            if (col - 1, row) in tile_set or (col + 1, row) in tile_set:
                beam = pygame.Rect(rect.left, rect.centery - width // 2, TILE, width)
            else:
                beam = pygame.Rect(rect.centerx - width // 2, rect.top, width, TILE)
            self.beams.append(beam)
        self.reset()

    def reset(self):
        self.on = True

    def touches(self, rect):
        return self.on and rect.collidelist(self.beams) != -1

    def draw(self, screen, camera, elapsed):
        if not self.on:
            return
        # A slight flicker makes it read as "energy" rather than a painted line.
        glow = 2 + int(math.sin(elapsed * 20) > 0)
        for beam in self.beams:
            on_screen = camera.to_screen(beam)
            pygame.draw.rect(screen, settings.LASER_GLOW, on_screen.inflate(glow * 2, glow * 2))
            pygame.draw.rect(screen, settings.LASER, on_screen)


class MirrorStand:
    """Put a mirror shard on it and it bounces the laser beside it away:
    that laser stays off for the rest of the loop."""

    def __init__(self, rect, laser):
        self.rect = rect
        self.laser = laser  # the LaserGroup next to it
        self.reset()

    def reset(self):
        self.has_mirror = False

    def place_mirror(self):
        self.has_mirror = True
        self.laser.on = False

    def draw(self, screen, camera):
        if self.has_mirror:
            shard = camera.to_screen(self.rect).inflate(-12, -12)
            pygame.draw.polygon(screen, settings.MIRROR,
                                [shard.midtop, shard.midright, shard.midbottom, shard.midleft])


def group_lasers(laser_tiles):
    """Split laser tiles into beams: tiles that touch (up, down, left or right)
    belong to the same beam. This is a 'flood fill': start at one tile and keep
    adding neighbours until none are left, then start the next beam."""
    remaining = set(laser_tiles)
    groups = []
    while remaining:
        start = remaining.pop()
        group, to_visit = [start], [start]
        while to_visit:
            col, row = to_visit.pop()
            for neighbour in ((col + 1, row), (col - 1, row), (col, row + 1), (col, row - 1)):
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    group.append(neighbour)
                    to_visit.append(neighbour)
        groups.append(LaserGroup(sorted(group)))
    return groups


def laser_next_to(col, row, groups):
    """The beam with a tile in any of the 8 squares around (col, row), or None."""
    for group in groups:
        for laser_col, laser_row in group.tiles:
            if abs(laser_col - col) <= 1 and abs(laser_row - row) <= 1:
                return group
    return None


# ---------------- the moat and rope posts ----------------

class RopePost:
    """Use the bedsheet rope here: a rope bridge spans the moat in a straight
    line for ROPE_BRIDGE_TIME seconds. Be off it before it goes."""

    def __init__(self, col, row, moat):
        self.rect = tile_rect(col, row)
        # Find the side the moat is on, then follow the moat across to land.
        self.bridge = []
        for step_col, step_row in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            c, r = col + step_col, row + step_row
            while (c, r) in moat:
                self.bridge.append((c, r))
                c, r = c + step_col, r + step_row
            if self.bridge:
                break
        self.reset()

    def reset(self):
        self.time_left = 0.0

    @property
    def bridge_up(self):
        return self.time_left > 0

    def raise_bridge(self):
        self.time_left = settings.ROPE_BRIDGE_TIME

    def update(self, dt):
        self.time_left = max(0.0, self.time_left - dt)

    def draw(self, screen, camera):
        if not self.bridge_up:
            return
        for col, row in self.bridge:
            planks = camera.to_screen(tile_rect(col, row)).inflate(-4, 0)
            pygame.draw.rect(screen, settings.BRIDGE, planks)
            # In its last second the bridge blinks, as a warning.
            if self.time_left > 1 or int(self.time_left * 8) % 2 == 0:
                pygame.draw.rect(screen, settings.BACKGROUND, planks, width=2)


def in_moat(point, moat, rope_posts):
    """True if a point is in the poisonous moat and no bridge covers it."""
    tile = (int(point[0] // TILE), int(point[1] // TILE))
    if tile not in moat:
        return False
    return not any(post.bridge_up and tile in post.bridge for post in rope_posts)


# ---------------- police robots ----------------

def line_is_clear(start, end, walls):
    """Can you see from start to end? Check points every 8 pixels along the
    line; if any is inside a wall, the view is blocked."""
    distance = start.distance_to(end)
    steps = max(1, int(distance // 8))
    for i in range(1, steps):
        point = start.lerp(end, i / steps)  # lerp = the point i/steps of the way along
        if pygame.Rect(round(point.x), round(point.y), 1, 1).collidelist(walls) != -1:
            return False
    return True


class PoliceBot:
    """Walks a patrol route over and over, looking where it's going.
    It sees you inside a cone in front of it (ROBOT_VIEW_RANGE tiles long,
    ROBOT_VIEW_ANGLE degrees wide) unless a wall is in the way."""

    def __init__(self, route, area):
        # The route comes in tiles; the robot walks between tile centres.
        self.route = [pygame.Vector2(tile_rect(col, row).center) for col, row in route]
        self.area = area
        self.rect = pygame.Rect(0, 0, settings.ROBOT_SIZE, settings.ROBOT_SIZE)
        self.reset()

    def reset(self):
        self.pos = pygame.Vector2(self.route[0])
        self.target = 1 % len(self.route)
        self.facing = pygame.Vector2(1, 0)
        self.look_at(self.route[self.target])
        self.stun_left = 0.0
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    def look_at(self, point):
        direction = point - self.pos
        if direction.length() > 0:
            self.facing = direction.normalize()

    @property
    def stunned(self):
        return self.stun_left > 0

    def stun(self):
        self.stun_left = settings.EMP_STUN_TIME

    def update(self, dt):
        if self.stunned:
            self.stun_left = max(0.0, self.stun_left - dt)
            return
        target = self.route[self.target]
        step = settings.ROBOT_SPEED * dt
        if self.pos.distance_to(target) <= step:
            # Reached this point of the route: head for the next one.
            # % wraps round, so the patrol repeats forever.
            self.pos = pygame.Vector2(target)
            self.target = (self.target + 1) % len(self.route)
        else:
            self.look_at(target)
            self.pos += self.facing * step
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    def sees(self, player_rect, walls):
        """Is the player inside the view cone, with no wall in between?"""
        if self.stunned:
            return False
        to_player = pygame.Vector2(player_rect.center) - self.pos
        distance = to_player.length()
        if distance > settings.ROBOT_VIEW_RANGE * TILE:
            return False
        if distance > 0:
            # angle_to() gives the turn from where it faces to the player.
            angle = (self.facing.angle_to(to_player) + 540) % 360 - 180
            if abs(angle) > settings.ROBOT_VIEW_ANGLE / 2:
                return False
        return line_is_clear(self.pos, pygame.Vector2(player_rect.center), walls)

    def touches(self, player_rect):
        return self.rect.colliderect(player_rect)

    def draw_view(self, overlay, camera):
        """The view cone, on a see-through overlay so the floor shows through."""
        if self.stunned:
            return
        centre = pygame.Vector2(camera.to_screen(self.rect).center)
        reach = settings.ROBOT_VIEW_RANGE * TILE
        half = settings.ROBOT_VIEW_ANGLE / 2
        points = [centre]
        for i in range(11):  # an arc of 11 points makes a smooth enough fan
            angle = -half + settings.ROBOT_VIEW_ANGLE * i / 10
            points.append(centre + self.facing.rotate(angle) * reach)
        pygame.draw.polygon(overlay, settings.VIEW_CONE, points)

    def draw(self, screen, camera):
        body = camera.to_screen(self.rect)
        colour = settings.ROBOT_STUNNED if self.stunned else settings.ROBOT
        pygame.draw.rect(screen, colour, body, border_radius=6)
        # The "eye": a light on the side it faces (dark while stunned).
        eye = pygame.Vector2(body.center) + self.facing * (settings.ROBOT_SIZE / 2 - 4)
        eye_colour = settings.ROBOT_STUNNED if self.stunned else settings.LASER
        pygame.draw.circle(screen, eye_colour, eye, 3)
