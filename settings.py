# settings.py
# All the game's fixed numbers live here, so you can tweak them in one place.
# Level layouts (walls, parts, the machine) live in the levels/ folder.

import os

# --- Files and folders ---
# BASE_DIR is the folder this file is in, so paths work wherever you run from.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LEVELS_DIR = os.path.join(BASE_DIR, "levels")
TRACKS_DIR = os.path.join(LEVELS_DIR, "tracks")
TILES_FILE = os.path.join(LEVELS_DIR, "tiles.json")  # the tile legend
ASSETS_DIR = os.path.join(BASE_DIR, "assets")        # your tile images go in assets/tiles/
SAVE_PATH = os.path.join(BASE_DIR, "save.json")

# --- Window ---
SCREEN_WIDTH = 960
SCREEN_HEIGHT = 640
TITLE = "Time Loop"

# --- Map ---
TILE_SIZE = 32    # each map character is a 32 x 32 pixel square
HUD_HEIGHT = 64   # the bar at the top for the timer and text; the map starts below it
# Maps can be any size: the camera scrolls around maps bigger than the window.
# A map exactly 30 x 18 tiles fills the window below the HUD with no scrolling.

# --- Game loop ---
FPS = 60  # how many times per second the loop runs
MAX_DT = 0.05  # longest frame we allow, in seconds (see main.py)

# --- Player ---
PLAYER_SIZE = 24     # width and height of the player square, in pixels
PLAYER_SPEED = 200   # pixels per second

# --- Progress (what survives a loop reset) ---
START_LOOP_DURATION = 80  # seconds in the first loop (1 min 20 s, from the design doc)
START_BAG_CAPACITY = 1    # bag slots at the start of a new game
BAG_SLOTS_PER_LEVEL = 1   # extra slots for each level cleared (subject to change)
# Fixed level order = file names in levels/ (prison -> levels/prison.json).
LEVEL_ORDER = ["prison", "research_facility", "nuclear_plant", "manufacturing_unit", "dock"]

# --- Racing rules (Step 10) ---
RACE_SHARE = 0.4  # the race is the last 40% of the loop: 32 s of an 80 s loop
# Each level's loop cap is in its level file ("loop_cap"), since it's level content.

# --- Crashes and damage (Step 12: hits slow a car down; there's no health bar) ---
CAR_CRASH_RADIUS = 14       # cars count as circles this big when they hit each other
BUMP_SLOW_MIN_IMPACT = 200  # a barrier or car bump at least this fast slows you...
BUMP_SLOW_FACTOR = 0.8      # ...to 80% top speed (20% slower)...
BUMP_SLOW_TIME = 1.0        # ...for 1 s. Bumps never break a car.
HIT_STREAK_GAP = 3.0        # weapon hits add up only if each comes within 3 s of the last
HITS_TO_BREAK = 4           # 4 hits in a row (a mine counts as 2) break the car
BROKEN_SPEED_FACTOR = 0.5   # a broken car has half its top speed until repaired
SPIN_RATE = 600             # degrees per second while spinning out after a mine

# --- Weapons (Step 12). One weapon at a time, from a mystery crate. ---
CRATE_SIZE = 20             # pixels
GUN_AMMO = 10               # shots in a gun crate
GUN_COOLDOWN = 0.5          # seconds between shots
BULLET_SPEED = 900          # pixels per second, on top of the car's own speed
BULLET_LIFE = 0.8           # seconds before a bullet that hit nothing disappears
GUN_HIT_POINTS = 1          # towards breaking the car
GUN_SLOW_FACTOR = 0.75      # a gun hit: 25% slower...
GUN_SLOW_TIME = 1.5         # ...for 1.5 s
MINE_AMMO = 3               # mines in a mine crate
MINE_COOLDOWN = 1.0         # seconds between drops
MINE_RADIUS = 8             # pixels
MINE_SAFE_TIME = 1.0        # your own mine can't hit you until it's 1 s old
MINE_HIT_POINTS = 2         # a mine counts as 2 gun hits towards breaking
MINE_SLOW_FACTOR = 0.4      # a mine: 60% slower...
MINE_SLOW_TIME = 2.0        # ...for 2 s...
MINE_SPIN_TIME = 0.6        # ...after spinning out for 0.6 s
GUN_SHAKE_IMPACT = 250      # how hard the screen shakes when you're shot...
MINE_SHAKE_IMPACT = 400     # ...or hit a mine (same scale as barrier hits)

# --- Rival AI (Step 11). Same car settings as yours; these are how it DRIVES. ---
RIVAL_WAYPOINT_REACH = 3    # tiles: this close to a waypoint, it aims for the next one
RIVAL_STEER_DEADZONE = 8    # degrees: smaller errors than this aren't corrected (no wobbling)
RIVAL_BRAKE_ANGLE = 30     # degrees: brake for corners sharper than this...
RIVAL_BRAKE_SPEED = 150    # ...when going faster than this
RUBBER_BAND_DISTANCE = 6    # tiles: within this distance of you, the rival flips a coin...
RUBBER_BAND_CHANGE = 0.15   # ...and drives 15% faster or slower until it's further away
RIVAL_AIM_ANGLE = 10        # degrees: it shoots when you're this close to straight ahead...
RIVAL_AIM_RANGE = 12        # ...and within this many tiles
RIVAL_MINE_ANGLE = 30       # degrees: it drops a mine when you're this close to straight behind...
RIVAL_MINE_RANGE = 6        # ...and within this many tiles
RIVAL_REPAIR_CHANCE = 0.5   # when a rival breaks, the chance it gets repaired...
RIVAL_REPAIR_TIME = 3.0     # ...after this many seconds

# --- Prison traps and utilities (Step 13) ---
LASER_WIDTH = 4             # pixels: how thick a laser beam is (only the beam itself hurts)
ROBOT_SIZE = 22             # pixels
ROBOT_SPEED = 70            # pixels per second along its patrol route
ROBOT_VIEW_RANGE = 4        # tiles: how far a police robot sees...
ROBOT_VIEW_ANGLE = 60       # ...in a cone this many degrees wide
EMP_RADIUS = 3              # tiles: the EMP stuns every robot this close to you...
EMP_STUN_TIME = 5.0         # ...for this many seconds
ROPE_BRIDGE_TIME = 5.0      # seconds a rope bridge lasts over the moat
UTILITY_SIZE = 14           # pixels

# --- Start sequence and keypad (Step 14) ---
NPC_SPEED = 220             # pixels per second: how fast the prisoner runs off
PUZZLE_TRIES = 3            # wrong answers at a lock (keypad, mix, lens) before the loop resets

# --- Nuclear Plant hazards (Step 16) ---
RADIATION_LIMIT = 3.0       # seconds of radiation before you collapse (the loop resets)
RADIATION_RECOVERY = 0.75   # dose that drains away per second outside a zone
VENT_CYCLE = 3.0            # a steam vent bursts once every 3 s...
VENT_ON_TIME = 1.0          # ...for 1 s...
VENT_WAVE = 0.35            # ...a little later for each column to the right (a wave)
REACTOR_COOLING = 15        # % per second the reactor cools once the coolant is routed

# --- Factory hazards (Step 17) ---
BELT_SPEED = 110            # pixels per second a conveyor carries you (you walk at 200)
BELT_CAR_PUSH = 150         # pixels per second a belt shoves a car sideways on a track
PRESS_CYCLE = 2.4           # a press slams once every 2.4 s...
PRESS_DOWN = 0.6            # ...and stays down 0.6 s...
PRESS_WARN = 0.5            # ...glowing red for 0.5 s before it slams
ARM_WIDTH = 14              # pixels: how thick a robot arm is

# --- Factory puzzles (Step 19) ---
CALIBRATION_TEST_COST = 1.0 # seconds of loop time each calibration test run costs

# --- Dock hazards (Step 19) ---
TIDE_CYCLE = 12.0           # the tide comes in once every 12 s...
TIDE_HIGH = 4.0             # ...and covers the low boards for 4 s...
TIDE_WARN = 2.0             # ...with puddles creeping in 2 s before
MORSE_UNIT = 0.25           # seconds per Morse "unit" (a dot); a dash is 3 units
DROP_WARN = 1.0             # on a track, a crane's shadow shows 1 s before a container drops

# --- Time loop ---
WARNING_TIME = 10         # the timer turns red at or below this many seconds
MESSAGE_TIME = 1.5        # how long a short message stays on screen

# --- Machine, parts and the bag ---
PART_SIZE = 16
BAG_SLOT_SIZE = 22   # the slot boxes in the HUD, in pixels

# --- Car (Step 9). Speeds in pixels per second; "rates" are per second. ---
# These numbers ARE the car's feel. Arcade = quick, grippy, easy to drift.
CAR_LENGTH = 36
CAR_WIDTH = 20
CAR_HITBOX = 22             # square used for barrier collisions (simpler than a rotated box)
CAR_MAX_SPEED = 400         # was 520: felt too fast
CAR_ACCELERATION = 330      # was 420
CAR_BRAKE = 900             # braking is much stronger than accelerating
CAR_REVERSE_MAX_SPEED = 160
CAR_REVERSE_ACCELERATION = 300
CAR_DRAG = 0.6              # how fast speed fades when you let go (rolling resistance)
CAR_TURN_RATE = 120         # degrees per second at full steering (was 200, then 150: too twitchy)
CAR_FULL_STEER_SPEED = 120  # below this speed, steering is weaker (a parked car can't spin)
CAR_STEER_RESPONSE = 6      # how fast steering builds up / eases off: 1 / 6 s = about 0.17 s to full
CAR_HIGH_SPEED_STEER = 0.6  # at top speed you get 60% of the turn rate (calmer on straights)
CAR_GRIP = 8.0              # how fast sideways sliding is cancelled (high = grippy)
CAR_HANDBRAKE_GRIP = 1.2    # much lower grip with the handbrake on = drift
CAR_HANDBRAKE_DRAG = 1.5    # the handbrake also scrubs off some forward speed
CAR_HANDBRAKE_STEER = 1.3   # and lets you turn a little harder, to kick the back out
CAR_BOUNCE = 0.4            # fraction of speed kept (reversed) when hitting a barrier
OFFROAD_DRAG = 2.0          # extra drag on slow tiles like grass (was 1.5)
OFFROAD_SLOWDOWN = 3.0      # how fast speed above the limit fades (driving onto grass, or just hit)
SKID_SPEED = 90             # sideways speed above which tyres leave skid marks and dust
SPEED_DISPLAY_SCALE = 0.25  # pixels/second -> the "km/h" shown on the speedometer

# --- Race camera and effects ---
CAMERA_LOOKAHEAD = 0.4      # the camera aims where the car will be in 0.4 s (more room ahead now the track is vertical)
CAMERA_SMOOTHING = 6.0      # how quickly the camera catches up (higher = snappier)
SHAKE_MIN_IMPACT = 120      # hits slower than this don't shake the screen
SHAKE_PER_SPEED = 1 / 40    # shake (pixels) per unit of impact speed
SHAKE_MAX = 10              # strongest shake, in pixels
SHAKE_DECAY = 30            # pixels of shake lost per second

# --- Colours (red, green, blue), each from 0 to 255 ---
# Tile colours (walls, floor...) are in levels/tiles.json instead.
BACKGROUND = (24, 22, 20)   # dark, dusty brown-black for a ruined town
HUD_BAR = (16, 15, 14)      # the bar behind the timer
TEXT = (220, 210, 190)      # pale, faded white
DIM_TEXT = (130, 122, 110)  # hints and unselected menu items
HIGHLIGHT = (214, 120, 52)  # the selected menu item
PLAYER = (214, 120, 52)     # rusty orange, easy to spot
TIMER_WARNING = (225, 60, 50)  # red for the last seconds of a loop
MACHINE = (160, 150, 135)      # outline of the machine
EMPTY_SLOT = (55, 50, 46)      # a machine slot with no part in it
WIN = (120, 210, 110)          # green "cleared" text and built sub-parts
PORTAL_GLOW = (190, 140, 255)  # the pulsing ring around a portal
CAR_BODY = (214, 120, 52)      # same rusty orange as the player
CAR_FRONT = (120, 60, 25)      # darker front, so you can see which way it points
SKID_MARK = (22, 20, 18)       # tyre marks burnt into the road
ROAD_ARROW = (175, 160, 120)   # direction arrows painted on the track
DUST = (150, 135, 110)         # dust puffs when sliding
RIVAL_BODY = (70, 130, 200)    # the rival's car: steel blue, easy to tell from yours
RIVAL_FRONT = (30, 60, 100)
STATUS_WARN = (230, 200, 60)   # "SLOWED" in the race HUD
STATUS_BAD = (225, 60, 50)     # "BROKEN" in the race HUD
CRATE = (150, 110, 60)         # mystery weapon crates
BULLET = (255, 230, 140)
MINE = (40, 38, 36)
MINE_LIGHT = (225, 60, 50)     # the blinking light on a mine
LASER = (255, 70, 80)          # laser beams...
LASER_GLOW = (120, 25, 35)     # ...and the glow around them
ROBOT = (90, 120, 175)         # police robots
ROBOT_STUNNED = (75, 75, 85)
VIEW_CONE = (255, 230, 120, 50)  # a robot's view: the 4th number is see-through-ness (0-255)
BRIDGE = (150, 105, 60)        # rope bridge planks
MIRROR = (200, 230, 255)       # a mirror shard on its stand
PRISONER = (170, 160, 120)     # the prisoner who wakes you
DOOR = (95, 85, 75)            # a locked door
KEYPAD_KEY = (60, 58, 56)      # keypad keys
FINGERPRINT = (120, 115, 105)  # smudges on the keys that are in the code
HINT_DRAWING = (215, 200, 160) # drawings scratched on walls
SAMPLE_JAR = (150, 110, 170)   # sample jars on the optical bench
TERMINAL = (30, 50, 45)        # a lab computer screen
RADIATION_GLOW = (190, 230, 60)  # the pulsing glow over radiation zones
STEAM = (225, 228, 232)        # steam bursts (vents, and over the Cooling Ring track)
COOLANT_FLOOD = (60, 150, 190) # the flooded basement
PIPE_COOLANT = (70, 140, 220)  # valve puzzle: coolant pipes...
PIPE_POWER = (230, 200, 60)    # ...and power wires
BELT = (60, 58, 54)            # conveyor belts...
BELT_ARROW = (150, 140, 120)   # ...and their moving chevrons
PRESS = (120, 115, 108)        # a press (raised: its outline; down: solid)
PRESS_WARN_COLOUR = (225, 80, 50)  # a press about to slam
ARM = (200, 150, 60)           # robot arms
ARM_JOINT = (90, 85, 80)
BLUEPRINT = (40, 70, 120)      # blueprint paper and drafting tables...
BLUEPRINT_LINE = (200, 225, 255) # ...and its lines
STATION = (110, 100, 85)       # production stations (Step 18)
STATION_DONE = (120, 210, 110) # a station whose step is done
PAGE = (230, 225, 210)         # a torn blueprint page on the floor
SEA = (40, 90, 140)            # high tide over the boards
CONTAINER = (175, 85, 55)      # swinging / dropped containers...
CONTAINER_RIB = (130, 60, 40)  # ...and their ribs
CRANE_RAIL = (90, 90, 95)      # the rail a crane runs along
LINK = (200, 190, 150)         # stairs and doorways between areas (Step 20)
LAMP = (255, 240, 170)         # the lighthouse lamp, when it's lit
