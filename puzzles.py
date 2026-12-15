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
# A Terminal is a readable screen of pages (it can't be failed).
#
# Every puzzle has the same three methods, like a scene:
#   reset()              fresh for a new loop
#   handle_event(event)  returns "close", "correct", "fail" or None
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


# ---------------- terminals and locks ----------------

class Terminal:
    """A computer you can read: pages of text. Left/Right turn pages."""

    def __init__(self, data, area):
        self.area = area
        self.rect = tile_rect(*data["tile"])
        self.title = data["title"]
        self.pages = data["pages"]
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
        footer = f"Page {self.page + 1} of {len(self.pages)}   Left/Right: turn page   Esc: step back"
        keys = fonts["small"].render(footer, True, settings.DIM_TEXT)
        screen.blit(keys, keys.get_rect(midbottom=(panel.centerx, panel.bottom - 10)))

    def draw_on_map(self, screen, camera):
        screen_box = camera.to_screen(self.rect).inflate(-8, -10)
        pygame.draw.rect(screen, settings.TERMINAL, screen_box, border_radius=3)
        pygame.draw.rect(screen, settings.WIN, screen_box.inflate(-8, -8), width=1)


PUZZLE_TYPES = {"code": CodePuzzle, "mix": MixPuzzle, "lens": LensPuzzle, "flow": FlowPuzzle}


class Lock:
    """Door tiles plus the puzzle that opens them."""

    def __init__(self, data, area):
        self.area = area
        self.doors = [tile_rect(col, row) for col, row in data["door"]]
        self.open_message = data.get("open_message", "The door unlocks")
        # Something extra that happens when it's solved, e.g. "cool_reactor".
        self.effect = data.get("effect")
        kind = data["puzzle"]["type"]
        if kind not in PUZZLE_TYPES:
            raise ValueError(f"unknown puzzle type '{kind}' (use one of {sorted(PUZZLE_TYPES)})")
        self.puzzle = PUZZLE_TYPES[kind](data["puzzle"])
        self.reset()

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
        # The lock's panel: a small box with a red light, on the last door tile.
        panel = camera.to_screen(self.doors[-1]).inflate(-18, -14)
        pygame.draw.rect(screen, settings.KEYPAD_KEY, panel)
        pygame.draw.circle(screen, settings.LASER, panel.center, 2)
