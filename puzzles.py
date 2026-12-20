# puzzles.py
# Locked doors and the puzzles that open them (Steps 14-15).
#
# A Lock is one or more door tiles ('D' on the map) plus the puzzle that
# opens them. Press E next to the door to try the puzzle. Solve it and the
# door opens for the rest of the loop; a set number of wrong answers and the
# loop resets. Every new loop locks the door again: what carries over is
# what YOU learned, not the open door.
#
# Puzzle types (the "type" in the level file):
#   code  a keypad: type a code (letters and numbers)
#   mix   mix chemicals in the right amounts
#   lens  turn mirrors so a light beam reaches a sensor
#   flow  open and shut valves to route coolant and power
#   dial  pick one setting from a list (production steps, Step 18)
#   blueprint  put torn strips in order so their lines join up
#   gauge  calibrate a machine: test runs swing a needle (each test costs time)
# A Terminal is a readable screen of pages (it can't be failed).
#
# Every puzzle has the same three methods, like a scene:
#   reset()              fresh for a new loop
#   handle_event(event)  returns "close", "correct", "fail", None, or "spend"
#                        (a calibration test: take a little time off the clock)
#   draw(screen, fonts)  draws the puzzle panel

import pygame

import settings

TILE = settings.TILE_SIZE


def tile_rect(col, row):
    return pygame.Rect(col * TILE, row * TILE, TILE, TILE)


def draw_panel(screen, fonts, title, size=(560, 400)):
    """The puzzle window, centred. Returns its rect."""
    panel = pygame.Rect(0, 0, *size)
    panel.center = (settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2 + 20)
    pygame.draw.rect(screen, settings.HUD_BAR, panel, border_radius=10)
    pygame.draw.rect(screen, settings.DIM_TEXT, panel, width=2, border_radius=10)
    heading = fonts["medium"].render(title, True, settings.TEXT)
    screen.blit(heading, heading.get_rect(midtop=(panel.centerx, panel.top + 12)))
    return panel


def draw_footer(screen, fonts, panel, message, tries_left, keys_help):
    """The bottom two lines of a puzzle: a message (or tries left) and the keys."""
    info = message or f"{tries_left} tries before the alarm"
    colour = settings.TIMER_WARNING if message else settings.DIM_TEXT
    line = fonts["small"].render(info, True, colour)
    screen.blit(line, line.get_rect(midbottom=(panel.centerx, panel.bottom - 34)))
    keys = fonts["small"].render(keys_help, True, settings.DIM_TEXT)
    screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))


class Puzzle:
    """What every puzzle shares: a title, tries, and what a failure says."""

    def __init__(self, data):
        self.title = data.get("title", "Lock")
        self.fail_reason = data.get("fail_reason", "The alarm goes off!")
        self.wrong_message = data.get("wrong_message", "Wrong.")

    def reset(self):
        self.tries_left = settings.PUZZLE_TRIES
        self.message = ""

    def wrong(self):
        """A wrong answer: one try fewer. Returns "fail" when none are left."""
        self.tries_left -= 1
        if self.tries_left == 0:
            return "fail"
        plural = "try" if self.tries_left == 1 else "tries"
        self.message = f"{self.wrong_message} {self.tries_left} {plural} left."
        return None


# ---------------- code (keypad) ----------------

KEYS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class CodePuzzle(Puzzle):
    """A keypad. Keys in "smudged" carry fingerprint marks: they're in the
    code, but the smudges don't give the order."""

    def __init__(self, data):
        super().__init__(data)
        self.password = data["password"].upper()
        self.smudged = data.get("smudged", "").upper()
        self.reset()

    def reset(self):
        super().reset()
        self.typed = ""

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key == pygame.K_BACKSPACE:
            self.typed = self.typed[:-1]
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if not self.typed:
                return None
            if self.typed == self.password:
                return "correct"
            self.typed = ""
            return self.wrong()
        elif event.unicode and event.unicode.upper() in KEYS and len(self.typed) < len(self.password):
            # event.unicode is the character the key typed, like "s" or "7".
            self.typed += event.unicode.upper()
            self.message = ""
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (520, 380))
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
        draw_footer(screen, fonts, panel, self.message, self.tries_left,
                    "Type the code   Enter: try   Backspace: delete   Esc: step back")


# ---------------- mix (chemicals) ----------------

class MixPuzzle(Puzzle):
    """Pour the right amount of each chemical, then mix. The recipe is
    written somewhere in the level (a whiteboard hint)."""

    def __init__(self, data):
        super().__init__(data)
        self.tanks = [(tank["name"], tuple(tank["colour"])) for tank in data["tanks"]]
        self.answer = data["answer"]
        self.most = data["most"]  # the largest amount of any one chemical
        self.reset()

    def reset(self):
        super().reset()
        self.amounts = [0] * len(self.tanks)
        self.selected = 0

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(self.tanks)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.tanks)
        elif event.key in (pygame.K_LEFT, pygame.K_a):
            self.amounts[self.selected] = max(0, self.amounts[self.selected] - 1)
            self.message = ""
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self.amounts[self.selected] = min(self.most, self.amounts[self.selected] + 1)
            self.message = ""
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.amounts == self.answer:
                return "correct"
            self.amounts = [0] * len(self.tanks)  # the failed mix is poured away
            return self.wrong()
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (640, 400))
        for i, (name, colour) in enumerate(self.tanks):
            y = panel.top + 80 + i * 70
            if i == self.selected:
                pygame.draw.rect(screen, settings.KEYPAD_KEY,
                                 (panel.left + 20, y - 10, panel.width - 40, 56), border_radius=6)
            label = fonts["small"].render(name, True, settings.TEXT)
            screen.blit(label, (panel.left + 40, y + 8))
            # One block per unit poured, out of the most allowed.
            for unit in range(self.most):
                block = pygame.Rect(panel.left + 200 + unit * 46, y, 36, 36)
                if unit < self.amounts[i]:
                    pygame.draw.rect(screen, colour, block, border_radius=4)
                pygame.draw.rect(screen, settings.DIM_TEXT, block, width=1, border_radius=4)
        draw_footer(screen, fonts, panel, self.message, self.tries_left,
                    "Up/Down: chemical   Left/Right: less/more   Enter: mix   Esc: step back")


# ---------------- lens (light beam) ----------------

# How a mirror turns a beam. Directions are (dx, dy); y grows DOWNWARD.
# A "/" mirror sends a beam going right UP, and a beam going down LEFT.
# A "\" mirror sends a beam going right DOWN, and a beam going up LEFT.
TURN = {
    "/": {(1, 0): (0, -1), (-1, 0): (0, 1), (0, 1): (-1, 0), (0, -1): (1, 0)},
    "\\": {(1, 0): (0, 1), (-1, 0): (0, -1), (0, 1): (1, 0), (0, -1): (-1, 0)},
}


class LensPuzzle(Puzzle):
    """An optical bench on a small grid. A light shines from the source;
    each mirror can be turned ("/" or "\\"). Fire the beam: if it reaches the
    sensor, the door opens; if it hits a sample jar or leaves the bench,
    it's a wrong try. You only see the path when you fire."""

    def __init__(self, data):
        super().__init__(data)
        self.width, self.height = data["size"]
        self.source = tuple(data["source"])
        self.direction = tuple(data.get("direction", [1, 0]))
        self.sensor = tuple(data["sensor"])
        self.mirror_cells = [tuple(cell) for cell in data["mirrors"]]
        self.start = data["start"]          # each mirror's starting slant
        self.jars = {tuple(cell) for cell in data.get("jars", [])}
        self.reset()

    def reset(self):
        super().reset()
        self.slants = list(self.start)
        self.selected = 0
        self.last_path = []  # the beam from the last firing, shown until you change something

    def trace(self):
        """Follow the beam cell by cell. Returns (path, reached_sensor)."""
        mirrors = dict(zip(self.mirror_cells, self.slants))
        x, y = self.source
        dx, dy = self.direction
        path = [(x, y)]
        for _ in range(self.width * self.height * 4):  # a safe limit, in case of loops
            x, y = x + dx, y + dy
            if not (0 <= x < self.width and 0 <= y < self.height):
                return path, False   # off the bench
            path.append((x, y))
            if (x, y) == self.sensor:
                return path, True
            if (x, y) in self.jars:
                return path, False   # it scorches a sample
            if (x, y) in mirrors:
                dx, dy = TURN[mirrors[(x, y)]][(dx, dy)]
        return path, False

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        count = len(self.mirror_cells)
        if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % count
        elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % count
        elif event.key == pygame.K_SPACE:
            self.slants[self.selected] = "\\" if self.slants[self.selected] == "/" else "/"
            self.last_path, self.message = [], ""
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.last_path, hit = self.trace()
            if hit:
                return "correct"
            return self.wrong()
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (620, 440))
        cell = 44
        left = panel.centerx - self.width * cell // 2
        top = panel.top + 64

        def box(col, row):
            return pygame.Rect(left + col * cell, top + row * cell, cell, cell)

        for row in range(self.height):
            for col in range(self.width):
                pygame.draw.rect(screen, settings.KEYPAD_KEY, box(col, row), width=1)
        for col, row in self.jars:
            pygame.draw.circle(screen, settings.SAMPLE_JAR, box(col, row).center, 12)
        source = box(*self.source)
        pygame.draw.rect(screen, settings.LASER, source.inflate(-18, -18))
        sensor = box(*self.sensor)
        pygame.draw.rect(screen, settings.WIN, sensor.inflate(-10, -10), width=3)
        # The last beam fired, so you can see where it went wrong.
        if len(self.last_path) > 1:
            points = [box(*c).center for c in self.last_path]
            pygame.draw.lines(screen, settings.LASER, False, points, 3)
        for i, (col, row) in enumerate(self.mirror_cells):
            area = box(col, row).inflate(-8, -8)
            if i == self.selected:
                pygame.draw.rect(screen, settings.HIGHLIGHT, box(col, row), width=3)
            if self.slants[i] == "/":
                pygame.draw.line(screen, settings.MIRROR, area.bottomleft, area.topright, 4)
            else:
                pygame.draw.line(screen, settings.MIRROR, area.topleft, area.bottomright, 4)
        draw_footer(screen, fonts, panel, self.message, self.tries_left,
                    "Arrows: choose mirror   Space: turn it   Enter: fire   Esc: step back")


# ---------------- flow (valves and switches) ----------------

class FlowPuzzle(Puzzle):
    """A diagram of pipes (coolant) and wires (power) with numbered valves.
    Each FLOW spreads from its source along its own kind of pipe, through
    every open valve. You win when every flow reaches its goal and none
    reaches a place it must avoid. A node listed in a flow's "needs" only
    lets that flow through if another flow reaches it too (the pump only
    moves coolant when it has power)."""

    def __init__(self, data):
        super().__init__(data)
        self.nodes = {name: tuple(pos) for name, pos in data["nodes"].items()}
        # Each pipe: [from, to, kind, valve number or None (always open)]
        self.pipes = [(a, b, kind, valve) for a, b, kind, valve in data["pipes"]]
        self.flows = data["flows"]
        self.valves = sorted({valve for *_, valve in self.pipes if valve is not None})
        self.reset()

    def reset(self):
        super().reset()
        self.open = {valve: False for valve in self.valves}  # every valve starts shut
        self.selected = 0
        self.reached = {}  # flow name -> nodes it reached on the last try (shown after a miss)

    def spread(self, flow, reached_so_far):
        """Every node one flow reaches: a 'flood fill' along open pipes of its kind."""
        needs = flow.get("needs", {})
        seen = {flow["source"]}
        to_visit = [flow["source"]]
        while to_visit:
            node = to_visit.pop()
            for a, b, kind, valve in self.pipes:
                if kind != flow["kind"] or (valve is not None and not self.open[valve]):
                    continue
                for here, there in ((a, b), (b, a)):  # pipes work both ways
                    if here != node or there in seen:
                        continue
                    other = needs.get(there)
                    if other and there not in reached_so_far.get(other, set()):
                        continue  # e.g. the pump has no power: coolant can't pass
                    seen.add(there)
                    to_visit.append(there)
        return seen

    def check(self):
        """Run every flow in order. Returns True if all are right."""
        self.reached = {}
        good = True
        for flow in self.flows:
            seen = self.spread(flow, self.reached)
            self.reached[flow["name"]] = seen
            if flow["goal"] not in seen or any(place in seen for place in flow.get("avoid", [])):
                good = False
        return good

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(self.valves)
        elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.valves)
        elif event.key == pygame.K_SPACE:
            valve = self.valves[self.selected]
            self.open[valve] = not self.open[valve]
            self.reached, self.message = {}, ""
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.check():
                return "correct"
            return self.wrong()
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (660, 520))
        cell = 66
        left, top = panel.left + 50, panel.top + 70

        def point(name):
            col, row = self.nodes[name]
            return pygame.Vector2(left + col * cell, top + row * cell)

        for a, b, kind, valve in self.pipes:
            colour = settings.PIPE_COOLANT if kind == "coolant" else settings.PIPE_POWER
            pygame.draw.line(screen, colour, point(a), point(b), 6 if kind == "coolant" else 3)
        # After a wrong try, ring every node each flow reached, so you can see what went wrong.
        for flow in self.flows:
            colour = settings.PIPE_COOLANT if flow["kind"] == "coolant" else settings.PIPE_POWER
            for name in self.reached.get(flow["name"], ()):
                pygame.draw.circle(screen, colour, point(name), 20, width=3)
        for name in self.nodes:
            centre = point(name)
            if name.islower():  # a junction: just a dot
                pygame.draw.circle(screen, settings.TEXT, centre, 5)
                continue
            label = fonts["small"].render(name, True, settings.TEXT)
            box = label.get_rect(center=centre).inflate(14, 10)
            pygame.draw.rect(screen, settings.KEYPAD_KEY, box, border_radius=4)
            screen.blit(label, label.get_rect(center=centre))
        for i, valve in enumerate(self.valves):
            a, b = next((a, b) for a, b, _, v in self.pipes if v == valve)
            centre = (point(a) + point(b)) / 2
            colour = settings.WIN if self.open[valve] else settings.TIMER_WARNING
            pygame.draw.circle(screen, colour, centre, 12)
            if i == self.selected:
                pygame.draw.circle(screen, settings.HIGHLIGHT, centre, 16, width=3)
            number = fonts["small"].render(str(valve), True, settings.BACKGROUND)
            screen.blit(number, number.get_rect(center=centre))
        draw_footer(screen, fonts, panel, self.message, self.tries_left,
                    "Arrows: choose valve   Space: open/shut   Enter: open the flow   Esc: step back")


# ---------------- dial (pick one setting) ----------------

class DialPuzzle(Puzzle):
    """One setting to choose from a list (a mould shape, a temperature).
    The right choice comes from a clue somewhere in the level."""

    def __init__(self, data):
        super().__init__(data)
        self.prompt = data["prompt"]
        self.options = data["options"]
        self.answer = data["answer"]
        self.reset()

    def reset(self):
        super().reset()
        self.choice = 0

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_UP, pygame.K_w):
            self.choice = (self.choice - 1) % len(self.options)
            self.message = ""
        elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_DOWN, pygame.K_s):
            self.choice = (self.choice + 1) % len(self.options)
            self.message = ""
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.options[self.choice] == self.answer:
                return "correct"
            return self.wrong()
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (620, 300))
        prompt = fonts["small"].render(self.prompt, True, settings.DIM_TEXT)
        screen.blit(prompt, prompt.get_rect(midtop=(panel.centerx, panel.top + 62)))
        width = 120
        left = panel.centerx - len(self.options) * width // 2
        for i, option in enumerate(self.options):
            box = pygame.Rect(left + i * width + 8, panel.top + 110, width - 16, 56)
            pygame.draw.rect(screen, settings.KEYPAD_KEY, box, border_radius=6)
            if i == self.choice:
                pygame.draw.rect(screen, settings.HIGHLIGHT, box, width=3, border_radius=6)
            label = fonts["medium"].render(option, True, settings.TEXT)
            screen.blit(label, label.get_rect(center=box.center))
        draw_footer(screen, fonts, panel, self.message, self.tries_left,
                    "Left/Right: choose   Enter: set it   Esc: step back")


# ---------------- blueprint (torn strips) ----------------

class BlueprintPuzzle(Puzzle):
    """A blueprint torn into vertical strips. Each strip has circuit lines
    running across it; in the right order, every line leaving one strip's
    right edge carries on at the same height on the next strip's left edge.
    Pages are found around the level; you need them all first.
    It's research, so wrong orders cost nothing: they just don't line up."""

    def __init__(self, data):
        super().__init__(data)
        self.strips = data["strips"]          # in the CORRECT order
        self.start = data["start"]            # the shuffled order the table starts in
        self.found = len(self.strips)         # set by the scene: how many pages you've found
        self.reset()

    def reset(self):
        super().reset()
        self.order = list(self.start)         # which strip is in each slot
        self.selected = 0

    def lines_up(self, order):
        """True if every neighbouring pair of strips joins up."""
        for a, b in zip(order, order[1:]):
            right = sorted(line[1] for line in self.strips[a]["lines"])
            left = sorted(line[0] for line in self.strips[b]["lines"])
            if right != left:
                return False
        return True

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if self.found < len(self.strips):
            return None  # nothing to arrange until every page is found
        count = len(self.order)
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self.selected = (self.selected - 1) % count
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self.selected = (self.selected + 1) % count
        elif event.key == pygame.K_SPACE:
            # Swap the chosen strip with the one to its right.
            i, j = self.selected, (self.selected + 1) % count
            self.order[i], self.order[j] = self.order[j], self.order[i]
            self.selected = j
            self.message = ""
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.lines_up(self.order):
                return "correct"
            self.message = "The lines don't join up."
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (640, 420))
        if self.found < len(self.strips):
            text = f"Only {self.found} of {len(self.strips)} pages found. Search the factory."
            line = fonts["small"].render(text, True, settings.TIMER_WARNING)
            screen.blit(line, line.get_rect(center=panel.center))
            keys = fonts["small"].render("Esc: step back", True, settings.DIM_TEXT)
            screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))
            return
        width, height = 110, 230
        left = panel.centerx - len(self.order) * width // 2
        top = panel.top + 60
        for slot, strip_index in enumerate(self.order):
            strip = self.strips[strip_index]
            box = pygame.Rect(left + slot * width, top, width, height)
            pygame.draw.rect(screen, settings.BLUEPRINT, box)
            for start_y, end_y in strip["lines"]:
                pygame.draw.line(screen, settings.BLUEPRINT_LINE,
                                 (box.left, top + start_y), (box.right, top + end_y), 3)
            digit = fonts["big"].render(strip["digit"], True, settings.BLUEPRINT_LINE)
            screen.blit(digit, digit.get_rect(center=(box.centerx, top + height // 2)))
            colour = settings.HIGHLIGHT if slot == self.selected else settings.BACKGROUND
            pygame.draw.rect(screen, colour, box, width=3)
        info = self.message or "Match the lines across the torn edges"
        colour = settings.TIMER_WARNING if self.message else settings.DIM_TEXT
        line = fonts["small"].render(info, True, colour)
        screen.blit(line, line.get_rect(midbottom=(panel.centerx, panel.bottom - 34)))
        keys = fonts["small"].render("Left/Right: choose   Space: swap with next   Enter: check   Esc: back",
                                     True, settings.DIM_TEXT)
        screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))


# ---------------- gauge (calibrating a machine) ----------------

class GaugePuzzle(Puzzle):
    """Calibrate a machine. Set its dials, then run a TEST: one gauge needle
    shows how far the result is from spec (0 = calibrated). Every dial moves
    the needle by a different amount, so change one at a time and watch
    which way the needle goes. Each test costs loop time (the scene takes it
    off the clock when handle_event returns "spend")."""

    def __init__(self, data):
        super().__init__(data)
        self.dials = data["dials"]          # [{"name": ...}, ...], each 0-9
        self.target = data["target"]        # the calibrated settings
        self.weights = data["weights"]      # how hard each dial pulls the needle
        self.worst = sum(w * 9 for w in self.weights)  # the needle's full scale
        self.reset()

    def reset(self):
        super().reset()
        self.values = [0] * len(self.dials)
        self.selected = 0
        self.reading = None   # the last test's result (None = not tested yet)
        self.history = []     # (settings, reading) of the last few tests

    def measure(self, values):
        """How far off spec these settings make the part (0 = perfect)."""
        return sum(w * abs(v - t) for v, t, w in zip(values, self.target, self.weights))

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_UP, pygame.K_w):
            self.selected = (self.selected - 1) % len(self.dials)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.dials)
        elif event.key in (pygame.K_LEFT, pygame.K_a):
            self.values[self.selected] = max(0, self.values[self.selected] - 1)
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self.values[self.selected] = min(9, self.values[self.selected] + 1)
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.reading = self.measure(self.values)
            self.history = ([(list(self.values), self.reading)] + self.history)[:4]
            return "correct" if self.reading == 0 else "spend"
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (660, 440))
        # The dials, on the left.
        for i, dial in enumerate(self.dials):
            y = panel.top + 70 + i * 60
            box = pygame.Rect(panel.left + 24, y, 280, 46)
            pygame.draw.rect(screen, settings.KEYPAD_KEY, box, border_radius=6)
            if i == self.selected:
                pygame.draw.rect(screen, settings.HIGHLIGHT, box, width=3, border_radius=6)
            screen.blit(fonts["small"].render(dial["name"], True, settings.TEXT), (box.left + 12, y + 14))
            value = fonts["medium"].render(str(self.values[i]), True, settings.HIGHLIGHT)
            screen.blit(value, value.get_rect(midright=(box.right - 16, box.centery)))
        # The gauge, on the right: a half circle, 0 (calibrated) on the right.
        centre = pygame.Vector2(panel.left + 480, panel.top + 220)
        radius = 120
        pygame.draw.arc(screen, settings.DIM_TEXT, (centre.x - radius, centre.y - radius, radius * 2, radius * 2),
                        0, 3.1416, 4)
        pygame.draw.circle(screen, settings.WIN, centre + (radius, 0), 7)       # the target mark
        if self.reading is not None:
            share = min(1.0, self.reading / self.worst)          # 0 = right end, 1 = left end
            tip = centre + pygame.Vector2(radius - 12, 0).rotate(-180 * share)
            pygame.draw.line(screen, settings.TIMER_WARNING, centre, tip, 4)
            label = fonts["medium"].render(f"{self.reading}", True, settings.TEXT)
            screen.blit(label, label.get_rect(midtop=(centre.x, centre.y + 10)))
        else:
            label = fonts["small"].render("Run a test", True, settings.DIM_TEXT)
            screen.blit(label, label.get_rect(midtop=(centre.x, centre.y + 10)))
        # The last few tests, so you can compare.
        for i, (values, reading) in enumerate(self.history):
            line = fonts["small"].render(f"{'-'.join(map(str, values))}  ->  {reading}", True, settings.DIM_TEXT)
            screen.blit(line, (panel.left + 30, panel.top + 260 + i * 24))
        cost = settings.CALIBRATION_TEST_COST
        footer = f"Up/Down: dial   Left/Right: set   Enter: test ({cost:g} s)   Esc: back"
        keys = fonts["small"].render(footer, True, settings.DIM_TEXT)
        screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))


# ---------------- terminals and locks ----------------

class Terminal:
    """A computer you can read: pages of text. Left/Right turn pages."""

    def __init__(self, data, area):
        self.area = area
        self.rect = tile_rect(*data["tile"])
        self.title = data["title"]
        self.pages = data.get("pages", [[]])
        # Optional signal flags shown under the text (the Dock): each has two
        # colours (top and bottom half) and, on a chart, the letter it means.
        self.flags = data.get("flags", [])
        self.reset()

    def reset(self):
        self.page = 0

    def handle_event(self, event):
        if event.key == pygame.K_ESCAPE:
            return "close"
        if event.key in (pygame.K_RIGHT, pygame.K_d):
            self.page = min(len(self.pages) - 1, self.page + 1)
        elif event.key in (pygame.K_LEFT, pygame.K_a):
            self.page = max(0, self.page - 1)
        return None

    def draw(self, screen, fonts):
        panel = draw_panel(screen, fonts, self.title, (680, 420))
        for i, line in enumerate(self.pages[self.page]):
            text = fonts["small"].render(line, True, settings.TEXT)
            screen.blit(text, (panel.left + 30, panel.top + 66 + i * 28))
        self.draw_flags(screen, fonts, panel)
        footer = f"Page {self.page + 1} of {len(self.pages)}   Left/Right: turn page   Esc: step back"
        keys = fonts["small"].render(footer, True, settings.DIM_TEXT)
        screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))

    def draw_flags(self, screen, fonts, panel):
        """A row of signal flags (two colours each), with letters if given."""
        if not self.flags:
            return
        size = 56
        left = panel.centerx - len(self.flags) * (size + 14) // 2
        top = panel.bottom - 170
        for i, flag in enumerate(self.flags):
            box = pygame.Rect(left + i * (size + 14), top, size, size)
            top_colour, bottom_colour = (tuple(c) for c in flag["colours"])
            pygame.draw.rect(screen, top_colour, (box.left, box.top, size, size // 2))
            pygame.draw.rect(screen, bottom_colour, (box.left, box.centery, size, size // 2))
            pygame.draw.rect(screen, settings.TEXT, box, width=1)
            if flag.get("label"):
                label = fonts["medium"].render(flag["label"], True, settings.TEXT)
                screen.blit(label, label.get_rect(midtop=(box.centerx, box.bottom + 6)))

    def draw_on_map(self, screen, camera):
        screen_box = camera.to_screen(self.rect).inflate(-8, -10)
        pygame.draw.rect(screen, settings.TERMINAL, screen_box, border_radius=3)
        pygame.draw.rect(screen, settings.WIN, screen_box.inflate(-8, -8), width=1)


PUZZLE_TYPES = {"code": CodePuzzle, "mix": MixPuzzle, "lens": LensPuzzle, "flow": FlowPuzzle,
                "dial": DialPuzzle, "blueprint": BlueprintPuzzle, "gauge": GaugePuzzle}


def make_puzzle(data):
    kind = data["type"]
    if kind not in PUZZLE_TYPES:
        raise ValueError(f"unknown puzzle type '{kind}' (use one of {sorted(PUZZLE_TYPES)})")
    return PUZZLE_TYPES[kind](data)


class Lock:
    """Door tiles plus the puzzle that opens them."""

    def __init__(self, data, area):
        self.area = area
        self.doors = [tile_rect(col, row) for col, row in data["door"]]
        self.open_message = data.get("open_message", "The door unlocks")
        # Something extra that happens when it's solved, e.g. "cool_reactor".
        self.effect = data.get("effect")
        self.puzzle = make_puzzle(data["puzzle"])
        # Usually you work the puzzle at the door itself. A lock can instead
        # have a separate "station" (like a drafting table) that opens a
        # door somewhere else.
        self.station = tile_rect(*data["station"]) if "station" in data else None
        self.reset()

    def reach_rects(self):
        """Where you stand to work this lock: the station, or the door."""
        return [self.station] if self.station else self.doors

    def reset(self):
        self.is_open = False
        self.puzzle.reset()

    def draw_on_map(self, screen, camera):
        if self.is_open:
            return
        for door in self.doors:
            box = camera.to_screen(door)
            pygame.draw.rect(screen, settings.DOOR, box)
            pygame.draw.rect(screen, settings.BACKGROUND, box, width=2)
        # The lock's panel: a small box with a red light, on the last door
        # tile (unless the puzzle is worked at a separate station).
        if self.station is None:
            panel = camera.to_screen(self.doors[-1]).inflate(-18, -14)
            pygame.draw.rect(screen, settings.KEYPAD_KEY, panel)
            pygame.draw.circle(screen, settings.LASER, panel.center, 2)

    def draw_station(self, screen, camera):
        """A drafting table, for locks worked away from their door."""
        if self.station is None:
            return
        table = camera.to_screen(self.station).inflate(-4, -10)
        pygame.draw.rect(screen, settings.BLUEPRINT, table, border_radius=3)
        pygame.draw.rect(screen, settings.BLUEPRINT_LINE, table, width=1, border_radius=3)
