# level.py
# Builds a playable level from the files in the levels/ folder.
#
# A level is made of one or more AREAS. Each area is a text map: every
# character is one TILE_SIZE x TILE_SIZE square, and a map can be any size
# (the camera scrolls around big ones). What each character means is looked
# up in levels/tiles.json (the tile legend), except these reserved symbols,
# which stand on a '.' floor tile:
#   S = where every loop starts        M = the machine (can span tiles)
#   1-9 = machine parts, described in the level file's "parts" section
#         (on a race TRACK the digits are checkpoints instead, see Track)
# The tile 'P' (portal) links the two areas of a two-area level.
# On a track, '=' tiles are the start/finish line.
# Traps (Step 13, see traps.py): 'l' laser beam, 'o' mirror stand,
# '~' poisonous moat, 'r' rope post. Police robots and utilities are listed
# in the level file ("robots" and "utilities"), not drawn on the map.
# Plant hazards (Step 16, see hazards.py): 'z' radiation zone, '%' steam vent,
# 'f' basement that floods. A level's "reactor" and "flood_after" set the timers.
# Factory hazards (Step 17, see factory.py): conveyor belts 'e' 'w' 'n' 's'
# (east, west, north, south), on levels AND race tracks; "presses" and "arms"
# are listed in the level file.
# Dock hazards (Step 19, see dock.py): 't' tidal pier boards (flooded at high
# tide), 'W' the sea and 'K' container stacks (both solid); "cranes" are
# listed in the level file. On tracks, "drops" are containers cranes lower
# onto the road.
# 'D' is a locked door. The level file's "locks" say which puzzle opens
# which door tiles (see puzzles.py); "terminals" are computers you can read.
# The level file can also hold "hints" (drawings on walls) and "intro"
# (the start sequence), see story.py.
#
# Two level-file layouts are allowed:
#   one area:   {"name": ..., "parts": {...}, "map": [rows...]}
#   several:    {"name": ..., "parts": {...}, "start_area": "machine_room",
#                "areas": {"machine_room": "areas/machine_room.json", ...}}
#   where each area file is {"map": [rows...]}.

import json
import os

import pygame

import settings
from machine import Machine, Part
from dock import Crane
from factory import BELT_DIRECTIONS, Press, RobotArm
from production import Page, ProductionChain
from puzzles import Lock, Terminal
from traps import MirrorStand, PoliceBot, RopePost, group_lasers, laser_next_to
from utilities import Utility

FLOOR_UNDER_OBJECTS = "."
PORTAL = "P"
FINISH_LINE = "="
LASER, MIRROR_STAND, MOAT, ROPE_POST = "l", "o", "~", "r"
LOCKED_DOOR = "D"
RADIATION, STEAM_VENT, FLOOD = "z", "%", "f"
TIDAL = "t"


def level_path(level_id):
    return os.path.join(settings.LEVELS_DIR, level_id + ".json")


def read_level_name(level_id):
    """Just the level's display name, e.g. 'Prison' (used by the menu)."""
    with open(level_path(level_id), encoding="utf-8") as file:
        return json.load(file)["name"]


def load_tile_types():
    """Read the tile legend: symbol -> {solid, colour, image}."""
    with open(settings.TILES_FILE, encoding="utf-8") as file:
        data = json.load(file)
    tile_types = {}
    for symbol, info in data.items():
        if len(symbol) != 1:
            continue  # skip notes like "_help"; real symbols are 1 character
        image = None
        if "image" in info:
            image_path = os.path.join(settings.ASSETS_DIR, info["image"])
            # convert_alpha() turns the image into the screen's pixel format,
            # which makes drawing it much faster. Then scale it to one tile.
            image = pygame.image.load(image_path).convert_alpha()
            image = pygame.transform.scale(image, (settings.TILE_SIZE, settings.TILE_SIZE))
        tile_types[symbol] = {
            "solid": info.get("solid", False),
            "colour": tuple(info["colour"]),
            "image": image,
            "speed": info.get("speed", 1.0),  # 1 = normal; grass is slower
            "pattern": info.get("pattern"),   # "checker" for start/finish lines
            "arrow": info.get("arrow"),       # an angle to paint an arrow, or None
        }
    return tile_types


def draw_tile_markings(surface, tile, tile_rect):
    """Paint extra markings on a tile: a checkerboard or a direction arrow."""
    if tile["pattern"] == "checker":
        square = settings.TILE_SIZE // 4  # a 4 x 4 checkerboard
        for row in range(4):
            for column in range(4):
                if (row + column) % 2 == 1:  # every other square is black
                    pygame.draw.rect(surface, (20, 20, 20),
                                     (tile_rect.x + column * square, tile_rect.y + row * square, square, square))
    if tile["arrow"] is not None:
        # A chevron pointing right, then rotated to the tile's angle around
        # the tile's centre. Vector2.rotate() turns a point by an angle.
        centre = pygame.Vector2(tile_rect.center)
        shape = [(-9, -13), (10, 0), (-9, 13), (-3, 0)]
        points = [centre + pygame.Vector2(p).rotate(tile["arrow"]) for p in shape]
        pygame.draw.polygon(surface, settings.ROAD_ARROW, points)


class Track:
    """A race track, loaded from levels/tracks/<track_id>.json.

    A track is a text map, built with the same Area class as level maps, so
    it uses the same tile legend. In the map:
      S       where your car starts ("start_angle" says which way it faces:
              0 = right, 90 = down, 180 = left, 270 = up)
      =       the finish line
      1 2 3   invisible CHECKPOINTS, to be driven through in that order
              before crossing the line counts as a lap. Without them you
              could just reverse over the line. Each is usually a row of
              the same digit across the road.
    And in the file, besides the map:
      "rival_starts"  [column, row] of each rival car's start tile
      "waypoints"     [column, row] points along the racing line, in order,
                      that rivals steer towards (see rival.py)
      "crates"        [column, row] of each mystery weapon crate (weapons.py)
      "steam"         steam bursts that hide the road (Step 16): a rect of tiles,
                      covered for "on" seconds of every "cycle", from "offset"
      "drops"         containers cranes lower onto the road (Step 19), same timing
      A waypoint can be {"tile": [c, r], "alt": [c, r]}: rivals use the alt
      when a dropped container blocks the way to the main one.
    """

    def __init__(self, track_id):
        file_name = os.path.join("tracks", track_id + ".json")
        with open(os.path.join(settings.LEVELS_DIR, file_name), encoding="utf-8") as file:
            data = json.load(file)
        self.name = data["name"]
        self.area = Area(track_id, data["map"], load_tile_types(), file_name)
        self.start_angle = data.get("start_angle", 0)
        if self.area.start_tile is None:
            raise ValueError(f"{file_name}: the track needs an S (car start)")
        if not self.area.finish_tiles:
            raise ValueError(f"{file_name}: the track needs a finish line (= tiles)")

        # Group the digit tiles by digit: {"1": [rect, rect...], "2": [...]}.
        # Area stores digits in part_tiles because on a level they are parts.
        by_digit = {}
        for symbol, tile_rect in self.area.part_tiles:
            by_digit.setdefault(symbol, []).append(tile_rect)
        digits = sorted(by_digit)
        # They must be 1, 2, 3... with no gaps, or a lap could never finish.
        expected = [str(n) for n in range(1, len(digits) + 1)]
        if digits != expected:
            raise ValueError(f"{file_name}: checkpoints must be numbered 1, 2, 3... "
                             f"with no gaps (found {digits})")
        # A list, checkpoint 1 first, of lists of tile rects.
        self.checkpoints = [by_digit[digit] for digit in digits]

        # Rivals: where each one starts (the centre of its tile), and the
        # waypoints they all follow.
        size = settings.TILE_SIZE
        self.rival_starts = [(col * size + size / 2, row * size + size / 2)
                             for col, row in data.get("rival_starts", [])]
        self.waypoints = data.get("waypoints", [])
        self.crates = [(col * size + size / 2, row * size + size / 2)
                       for col, row in data.get("crates", [])]
        self.steam = []
        for burst in data.get("steam", []):
            left, top, right, bottom = burst["rect"]
            rect = pygame.Rect(left * size, top * size, (right - left + 1) * size, (bottom - top + 1) * size)
            self.steam.append((rect, burst["cycle"], burst["on"], burst["offset"]))

        # Containers cranes drop onto the road (Step 19): a rect of tiles that
        # becomes a barrier for "on" seconds of every "cycle", from "offset".
        self.drops = []
        for drop in data.get("drops", []):
            left, top, right, bottom = drop["rect"]
            rect = pygame.Rect(left * size, top * size, (right - left + 1) * size, (bottom - top + 1) * size)
            self.drops.append((rect, drop["cycle"], drop["on"], drop["offset"]))

    def drops_due(self, race_time):
        """The drop rects that SHOULD be down right now (the race scene only
        lowers one when no car is underneath it)."""
        return [rect for rect, cycle, on, offset in self.drops
                if (race_time - offset) % cycle < on]

    def drops_coming(self, race_time):
        """Drops about to come down within DROP_WARN seconds: show a shadow."""
        return [rect for rect, cycle, on, offset in self.drops
                if cycle - settings.DROP_WARN <= (race_time - offset) % cycle]

    def steam_showing(self, race_time):
        """The steam rects covering the road right now."""
        return [rect for rect, cycle, on, offset in self.steam
                if (race_time - offset) % cycle < on]
        if self.rival_starts and len(self.waypoints) < 2:
            raise ValueError(f"{file_name}: rivals need at least 2 \"waypoints\" to follow")


class Area:
    """One map of a level. Everything here is in WORLD coordinates."""

    def __init__(self, name, rows, tile_types, source):
        self.name = name
        if not rows or any(len(line) != len(rows[0]) for line in rows):
            raise ValueError(f"{source}: every map row must be the same length")

        size = settings.TILE_SIZE
        self.width = len(rows[0]) * size
        self.height = len(rows) * size

        self.walls = []          # rects of every solid tile
        self.portal = None       # the rect of this area's P tile, if any
        self.start_tile = None   # the S tile, if this area has it
        self.machine_tiles = []  # the M tiles, if this area has the machine
        self.part_tiles = []     # (symbol, tile rect) for each digit (parts, or a track's checkpoints)
        self.finish_tiles = []   # the '=' tiles (a race track's finish line)
        # The "speed" of every tile, row by row, so cars can ask how fast
        # they're allowed to go where they are (grass is slower than road).
        self.speed_grid = []
        # Trap tiles, as (column, row), sorted out after the map is read.
        laser_tiles, stand_tiles, post_tiles = [], [], []
        self.moat = set()        # a set makes "is this tile in the moat?" instant
        self.door_tiles = []     # rects of the 'D' tiles: solid until the keypad opens them
        self.radiation = set()   # Step 16 hazards, as (column, row)
        self.vents = []
        self.flood = set()
        self.belts = {}          # (column, row) -> the (x, y) direction that belt pushes
        self.tide = set()        # tidal pier boards (Step 19)

        # The map never changes while playing, so we draw it ONCE onto this
        # surface and just copy that picture every frame.
        self.background = pygame.Surface((self.width, self.height))

        for row, line in enumerate(rows):
            self.speed_grid.append([])
            for column, symbol in enumerate(line):
                tile_rect = pygame.Rect(column * size, row * size, size, size)
                where = f"{source}, map row {row + 1}, column {column + 1}"

                tile_symbol = symbol
                if symbol == "S":
                    if self.start_tile is not None:
                        raise ValueError(f"{where}: only one S (start) is allowed")
                    self.start_tile = tile_rect
                    tile_symbol = FLOOR_UNDER_OBJECTS
                elif symbol == "M":
                    self.machine_tiles.append(tile_rect)
                    tile_symbol = FLOOR_UNDER_OBJECTS
                elif symbol.isdigit():
                    self.part_tiles.append((symbol, tile_rect))
                    tile_symbol = FLOOR_UNDER_OBJECTS
                elif symbol == PORTAL:
                    if self.portal is not None:
                        raise ValueError(f"{where}: only one P (portal) per area")
                    self.portal = tile_rect
                elif symbol == FINISH_LINE:
                    self.finish_tiles.append(tile_rect)
                elif symbol == LASER:
                    laser_tiles.append((column, row))
                elif symbol == MIRROR_STAND:
                    stand_tiles.append((column, row))
                elif symbol == MOAT:
                    self.moat.add((column, row))
                elif symbol == ROPE_POST:
                    post_tiles.append((column, row))
                elif symbol == LOCKED_DOOR:
                    self.door_tiles.append(tile_rect)
                elif symbol == RADIATION:
                    self.radiation.add((column, row))
                elif symbol == STEAM_VENT:
                    self.vents.append((column, row))
                elif symbol == FLOOD:
                    self.flood.add((column, row))
                elif symbol in BELT_DIRECTIONS:
                    self.belts[(column, row)] = BELT_DIRECTIONS[symbol]
                elif symbol == TIDAL:
                    self.tide.add((column, row))

                if tile_symbol not in tile_types:
                    raise ValueError(f"{where}: unknown symbol '{symbol}'. "
                                     f"Add it to levels/tiles.json")
                tile = tile_types[tile_symbol]
                if tile["image"] is not None:
                    self.background.blit(tile["image"], tile_rect)
                else:
                    pygame.draw.rect(self.background, tile["colour"], tile_rect)
                draw_tile_markings(self.background, tile, tile_rect)
                if tile["solid"]:
                    self.walls.append(tile_rect)
                self.speed_grid[row].append(tile["speed"])

        # --- Traps (Step 13) ---
        # Laser tiles that touch form one beam; each mirror stand belongs to
        # the beam beside it, and each rope post bridges the moat beside it.
        self.laser_groups = group_lasers(laser_tiles)
        self.mirror_stands = []
        for col, row in stand_tiles:
            laser = laser_next_to(col, row, self.laser_groups)
            if laser is None:
                raise ValueError(f"{source}: the mirror stand at column {col + 1}, "
                                 f"row {row + 1} has no laser next to it")
            self.mirror_stands.append(MirrorStand(pygame.Rect(col * size, row * size, size, size), laser))
        self.rope_posts = []
        for col, row in post_tiles:
            post = RopePost(col, row, self.moat)
            if not post.bridge:
                raise ValueError(f"{source}: the rope post at column {col + 1}, "
                                 f"row {row + 1} isn't beside the moat")
            self.rope_posts.append(post)

    def reset_traps(self):
        """New loop: lasers back on, mirrors and bridges gone."""
        for group in self.laser_groups:
            group.reset()
        for thing in self.mirror_stands + self.rope_posts:
            thing.reset()

    def speed_at(self, point):
        """The speed multiplier of the tile under a world point (1 = normal)."""
        column = int(point[0] // settings.TILE_SIZE)
        row = int(point[1] // settings.TILE_SIZE)
        if 0 <= row < len(self.speed_grid) and 0 <= column < len(self.speed_grid[0]):
            return self.speed_grid[row][column]
        return 1.0


def centred_in(tile_rect, item_size):
    """Top-left position that centres a smaller square inside a tile."""
    offset = (settings.TILE_SIZE - item_size) // 2
    return (tile_rect.x + offset, tile_rect.y + offset)


def make_utility(level_id, info, position, area):
    """A Utility from its entry in a level file. Its id is "<level>:<id>"
    (the id defaults to its type, e.g. "prison:mirror"); Progress remembers it."""
    utility = Utility(f"{level_id}:{info.get('id', info['type'])}", info["type"], info["name"],
                      tuple(info["colour"]), position, area)
    utility.carries_over = info.get("carries_over", False)
    utility.on_wreck = info.get("on_wreck", False)
    return utility


def load_owned_utility(utility_id):
    """A utility you own from ANOTHER level, looked up in that level's file.
    It has no place to lie in this level (position None): it only exists in
    your bag. Returns None if the file no longer lists it."""
    level_id, short_id = utility_id.split(":", 1)
    with open(level_path(level_id), encoding="utf-8") as file:
        data = json.load(file)
    for info in data.get("utilities", []):
        if info.get("id", info["type"]) == short_id:
            return make_utility(level_id, info, None, None)
    return None


class Level:
    def __init__(self, level_id):
        self.id = level_id
        source = f"{level_id}.json"
        with open(level_path(level_id), encoding="utf-8") as file:
            data = json.load(file)
        self.name = data["name"]
        # The level's race track (levels/tracks/<track>.json), or None
        # ("track": null) for a level with no race, like the Prison. And its
        # loop cap: the longest a loop can ever get in this level, however
        # good your race bonuses (see Progress.loop_length).
        self.track = data["track"]
        self.loop_cap = data["loop_cap"]
        tile_types = load_tile_types()

        # --- Build the areas ---
        if "map" in data:                      # a one-area level
            self.areas = {"main": Area("main", data["map"], tile_types, source)}
            self.start_area = "main"
        else:                                  # a level made of several areas
            self.areas = {}
            for area_name, file_name in data["areas"].items():
                with open(os.path.join(settings.LEVELS_DIR, file_name), encoding="utf-8") as file:
                    rows = json.load(file)["map"]
                self.areas[area_name] = Area(area_name, rows, tile_types, file_name)
            self.start_area = data["start_area"]
            if self.start_area not in self.areas:
                raise ValueError(f"{source}: start_area '{self.start_area}' isn't in \"areas\"")

        # --- The start point: exactly one S, in the start area ---
        starts = [area for area in self.areas.values() if area.start_tile is not None]
        if len(starts) != 1 or starts[0].name != self.start_area:
            raise ValueError(f"{source}: there must be exactly one S, in the "
                             f"start area '{self.start_area}'")
        self.start = centred_in(starts[0].start_tile, settings.PLAYER_SIZE)

        # --- The machine: all its M tiles in one area ---
        machine_areas = [area for area in self.areas.values() if area.machine_tiles]
        if len(machine_areas) != 1:
            raise ValueError(f"{source}: the M tiles (machine) must all be in one area")
        self.machine_area = machine_areas[0].name
        tiles = machine_areas[0].machine_tiles
        # unionall() returns the smallest rect that contains every rect in the list.
        machine_rect = tiles[0].unionall(tiles[1:])

        # --- Parts: each listed part appears exactly once, in any area ---
        self.parts = []
        for area in self.areas.values():
            for symbol, tile_rect in area.part_tiles:
                if symbol not in data["parts"]:
                    raise ValueError(f"{source}: part '{symbol}' is on the map "
                                     f"but isn't listed in \"parts\"")
                info = data["parts"][symbol]
                part = Part(info["name"], centred_in(tile_rect, settings.PART_SIZE),
                            tuple(info["colour"]), area.name)
                part.symbol = symbol
                self.parts.append(part)
        symbols = sorted(part.symbol for part in self.parts)
        if symbols != sorted(data["parts"]):
            raise ValueError(f"{source}: each part in \"parts\" must appear exactly "
                             f"once on the maps (found {symbols})")
        self.parts.sort(key=lambda part: part.symbol)  # 1, 2, 3...
        self.machine = Machine(machine_rect, len(self.parts))

        # --- Portals: the P tiles join two areas. In a two-area level that's
        # automatic; with more areas, "portal": [area, area] says which two.
        self.portal_links = {}
        if len(self.areas) == 2:
            pair = list(self.areas)
        else:
            pair = data.get("portal", [])
        if pair:
            first, second = (self.areas[name] for name in pair)
            if first.portal is None or second.portal is None:
                raise ValueError(f"{source}: both portal areas need a P (portal) tile")
            self.portal_links = {first.name: second.name, second.name: first.name}

        # --- Links (Step 20): stairs and doorways between areas. Each joins a
        # tile in one area to a tile in another, both ways. Step on one end
        # and you come out at the other.
        self.links = []
        for info in data.get("links", []):
            ends = []
            for end in (info["a"], info["b"]):
                if end["area"] not in self.areas:
                    raise ValueError(f"{source}: a link goes to an unknown area '{end['area']}'")
                col, row = end["tile"]
                rect = pygame.Rect(col * settings.TILE_SIZE, row * settings.TILE_SIZE,
                                   settings.TILE_SIZE, settings.TILE_SIZE)
                ends.append({"area": end["area"], "rect": rect, "label": end.get("label", "")})
            self.links.append(ends)

        # --- Police robots and utilities (Step 13), listed in the level file.
        # Positions are [column, row] tiles; "area" is only needed in a
        # level with several areas (it defaults to the start area).
        self.robots = []
        for info in data.get("robots", []):
            area = info.get("area", self.start_area)
            self.robots.append(PoliceBot(info["route"], area))
        self.utilities = []
        for info in data.get("utilities", []):
            area = info.get("area", self.start_area)
            col, row = info["tile"]
            here = pygame.Rect(col * settings.TILE_SIZE, row * settings.TILE_SIZE,
                               settings.TILE_SIZE, settings.TILE_SIZE)
            self.utilities.append(make_utility(level_id, info, centred_in(here, settings.UTILITY_SIZE), area))

        # --- The reactor (a second timer) and when the basement floods
        # (Step 16), both optional: only the Nuclear Plant has them.
        self.reactor = data.get("reactor")
        self.flood_after = data.get("flood_after")

        # --- Presses and robot arms (Step 17), both optional.
        self.presses = [Press(info, info.get("area", self.start_area)) for info in data.get("presses", [])]
        self.arms = [RobotArm(info, info.get("area", self.start_area)) for info in data.get("arms", [])]
        self.cranes = [Crane(info, info.get("area", self.start_area)) for info in data.get("cranes", [])]
        # Lamps that flash a message in Morse code (the lighthouse, Step 20).
        self.lamps = [dict(info, area=info.get("area", self.start_area)) for info in data.get("lamps", [])]

        # --- The start sequence and wall hints (Step 14), both optional.
        self.intro = data.get("intro")
        self.hints = data.get("hints", [])
        for hint in self.hints:
            hint.setdefault("area", self.start_area)

        # --- Locked doors and their puzzles, and readable terminals (Step 15).
        self.locks = []
        for info in data.get("locks", []):
            area = info.get("area", self.start_area)
            try:
                lock = Lock(info, area)
            except ValueError as problem:
                raise ValueError(f"{source}: {problem}")
            for door in lock.doors:
                if door not in self.areas[area].door_tiles:
                    raise ValueError(f"{source}: lock door at column {door.x // settings.TILE_SIZE + 1}, "
                                     f"row {door.y // settings.TILE_SIZE + 1} isn't a D on the '{area}' map")
            self.locks.append(lock)
        for area in self.areas.values():
            locked = [door for lock in self.locks if lock.area == area.name for door in lock.doors]
            if any(door not in locked for door in area.door_tiles):
                raise ValueError(f"{source}: every D on the '{area.name}' map needs a lock in \"locks\"")
        self.terminals = [Terminal(info, info.get("area", self.start_area))
                          for info in data.get("terminals", [])]

        # --- Making destroyed parts again (Step 18): production chains, and
        # torn blueprint pages to find. A part made by a chain doesn't exist
        # until its chain is finished (see LevelScene.setup_production).
        self.production = [ProductionChain(info, level_id, info.get("area", self.start_area))
                           for info in data.get("production", [])]
        symbols = {part.symbol for part in self.parts}
        for chain in self.production:
            if chain.part_symbol not in symbols:
                raise ValueError(f"{source}: production makes part '{chain.part_symbol}', "
                                 f"which isn't on the map")
        self.pages = [Page(info, level_id, info.get("area", self.start_area))
                      for info in data.get("pages", [])]

    def portal_arrival(self, area_name):
        """Where the player lands when arriving in an area through its portal."""
        return centred_in(self.areas[area_name].portal, settings.PLAYER_SIZE)
