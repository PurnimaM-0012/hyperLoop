# scenes.py
# The game's screens. Each SCENE has the same three methods:
#   handle_event(event)  - respond to a key press
#   update(dt)           - move things forward by dt seconds
#   draw(screen)         - draw itself
# main.py just runs whichever scene is current. To change screens, a scene
# sets game.scene to a new scene. A race works the same way: the level
# hands itself to the RaceScene, which hands control back when it's over.

import math
import random

import pygame

import settings
from bag import Bag
from camera import Camera
from car import Car, bump_cars
from level import Level, Track, read_level_name
from machine import Part
from player import Player
from rival import RivalDriver
from weapons import Crate, gun_hit, mine_hit, use_weapon
from time_loop import TimeLoop, format_time
from hazards import Dosimeter, Reactor, draw_flood, draw_radiation, draw_vents, tile_of, vent_is_bursting
from dock import draw_container, draw_lamp, draw_tide, draw_tide_meter, tide_is_high
from factory import belt_push, draw_belts
from level import centred_in, load_owned_utility
from production import draw_station
from puzzles import BlueprintPuzzle
from story import Intro, draw_hint_picture, draw_text_box, hint_near
from traps import in_moat
from utilities import Utility


# =====================================================================
#  MENU
# =====================================================================

class MenuScene:
    # The menu has three pages ("modes").
    MAIN = "main"        # Continue / New game / Replay a level / Quit
    REPLAY = "replay"    # the list of cleared levels
    CONFIRM = "confirm"  # "This erases your progress. Are you sure?"

    def __init__(self, game):
        self.game = game
        self.mode = MenuScene.MAIN
        self.selected = 0  # index of the highlighted item
        self.items = self.main_items()

    def main_items(self):
        items = []
        if self.game.save_exists():
            items.append("Continue")
        items.append("New game")
        if self.game.progress.cleared_levels:
            items.append("Replay a level")
        items.append("Quit")
        return items

    def open_page(self, mode, items):
        self.mode = mode
        self.items = items
        self.selected = 0

    def handle_event(self, event):
        if event.type != pygame.KEYDOWN:
            return

        if self.mode == MenuScene.CONFIRM:
            if event.key == pygame.K_y:
                self.start_new_game()
            elif event.key in (pygame.K_n, pygame.K_ESCAPE):
                self.open_page(MenuScene.MAIN, self.main_items())
            return

        if event.key in (pygame.K_UP, pygame.K_w):
            # % (remainder) wraps around: going up from the top lands on the bottom.
            self.selected = (self.selected - 1) % len(self.items)
        elif event.key in (pygame.K_DOWN, pygame.K_s):
            self.selected = (self.selected + 1) % len(self.items)
        elif event.key == pygame.K_RETURN:
            self.choose(self.items[self.selected])
        elif event.key == pygame.K_ESCAPE:
            if self.mode == MenuScene.MAIN:
                self.game.running = False   # Esc on the main page quits
            else:
                self.open_page(MenuScene.MAIN, self.main_items())

    def choose(self, item):
        progress = self.game.progress
        if self.mode == MenuScene.MAIN:
            if item == "Continue":
                self.game.scene = LevelScene(self.game, progress.current_level)
            elif item == "New game":
                if self.game.save_exists():
                    self.open_page(MenuScene.CONFIRM, [])  # ask first
                else:
                    self.start_new_game()
            elif item == "Replay a level":
                names = [read_level_name(level_id) for level_id in progress.cleared_levels]
                self.open_page(MenuScene.REPLAY, names + ["Back"])
            elif item == "Quit":
                self.game.running = False
        elif self.mode == MenuScene.REPLAY:
            if item == "Back":
                self.open_page(MenuScene.MAIN, self.main_items())
            else:
                level_id = progress.cleared_levels[self.selected]
                self.game.scene = LevelScene(self.game, level_id)

    def start_new_game(self):
        progress = self.game.progress
        progress.new_game()
        progress.save(settings.SAVE_PATH)  # overwrite the old save
        self.game.scene = LevelScene(self.game, progress.current_level)

    def update(self, dt):
        pass  # nothing moves on the menu

    def draw(self, screen):
        fonts = self.game.fonts
        screen.fill(settings.BACKGROUND)
        centre_x = settings.SCREEN_WIDTH // 2

        title = fonts["big"].render("TIME LOOP", True, settings.TEXT)
        screen.blit(title, title.get_rect(center=(centre_x, 150)))

        if self.mode == MenuScene.CONFIRM:
            lines = [("This erases your progress.", settings.TEXT),
                     ("Start a new game?  Y / N", settings.HIGHLIGHT)]
            for i, (text, colour) in enumerate(lines):
                surface = fonts["medium"].render(text, True, colour)
                screen.blit(surface, surface.get_rect(center=(centre_x, 280 + i * 44)))
            return

        if self.mode == MenuScene.REPLAY:
            heading = fonts["small"].render("Replay a cleared level", True, settings.DIM_TEXT)
            screen.blit(heading, heading.get_rect(center=(centre_x, 230)))

        for i, item in enumerate(self.items):
            selected = (i == self.selected)
            text = f"> {item} <" if selected else item
            colour = settings.HIGHLIGHT if selected else settings.DIM_TEXT
            surface = fonts["medium"].render(text, True, colour)
            screen.blit(surface, surface.get_rect(center=(centre_x, 280 + i * 48)))

        hint = fonts["small"].render("Up / Down: choose     Enter: select     Esc: back",
                                     True, settings.DIM_TEXT)
        screen.blit(hint, hint.get_rect(center=(centre_x, settings.SCREEN_HEIGHT - 40)))


# =====================================================================
#  PLAYING A LEVEL
# =====================================================================

def solid_rects(level, area_name, closed_doors=()):
    """Everything the player can't walk through in this area right now.

    Parts lying on the ground are solid, just like walls. Once picked up or
    installed they are no longer on the ground, so they stop blocking.
    A part you've just dropped doesn't block you until you step away from it
    (otherwise it would appear inside you and you'd be stuck).
    """
    area = level.areas[area_name]
    ground_parts = [part.rect for part in level.parts
                    if part.area == area_name and part.state == Part.ON_GROUND
                    and not part.just_dropped]
    return area.walls + ground_parts + list(closed_doors)


def update_parts(player, parts, machine):
    """Pick up parts you're touching, install them on reaching the machine.

    'parts' are the parts in the player's current area, and 'machine' is
    None when the machine is in a different area.
    Parts on the ground are solid, so the player stops exactly at their edge
    and never overlaps them. To detect "touching", we check a copy of the
    player's box grown by 2 pixels on every side (inflate(4, 4)).
    The machine is still a TRIGGER: you walk into it, it doesn't block you.
    """
    reach = player.rect.inflate(4, 4)
    bag = player.bag

    for part in parts:
        if part.state != Part.ON_GROUND:
            continue
        if part.just_dropped:
            # Stepped away from a part you dropped: it's a normal part again.
            if not reach.colliderect(part.rect):
                part.just_dropped = False
        elif bag.has_room() and reach.colliderect(part.rect):
            # Touching a part and the bag has a free slot: pick it up.
            part.state = Part.CARRIED
            bag.add(part)

    if machine is not None and player.rect.colliderect(machine.rect):
        # Touching the machine: install EVERY part in the bag.
        for part in bag.parts():
            bag.remove(part)
            machine.install(part)


def update_utilities(player, utilities):
    """Pick up utilities you walk over (if the bag has room).
    Returns the ones picked up this frame. Unlike parts they aren't solid,
    so we test the player's own box."""
    picked = []
    for utility in utilities:
        if utility.state != Utility.ON_GROUND:
            continue
        if utility.just_dropped:
            if not player.rect.colliderect(utility.rect):
                utility.just_dropped = False  # stepped away: it can be picked up again
        elif player.bag.has_room() and player.rect.colliderect(utility.rect):
            utility.state = Utility.CARRIED
            player.bag.add(utility)
            picked.append(utility)
    return picked


def darken(screen):
    """Dim everything already drawn, so an overlay's text stands out."""
    # SRCALPHA gives the surface see-through pixels; the 4th number
    # in the colour is opacity (0 = invisible, 255 = solid).
    shade = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 170))
    screen.blit(shade, (0, 0))


class LevelScene:
    PLAYING = "playing"
    RACE_PROMPT = "race_prompt"  # "Race? Y / N" is on screen; the timer is paused
    CLEARED = "cleared"
    INTRO = "intro"              # the start sequence; the timer waits
    PUZZLE = "puzzle"            # at a lock's puzzle or a terminal; the timer keeps running

    def __init__(self, game, level_id):
        self.game = game
        self.progress = game.progress  # PERSISTENT: never reset below

        # LOOP state: everything reset_loop() puts back.
        self.level = Level(level_id)
        # The bag's SIZE is persistent (it grows as you clear levels); its
        # loop items (parts) are emptied by every loop reset.
        self.player = Player(self.level.start, Bag(self.progress.bag_capacity))
        self.time_loop = TimeLoop(self.loop_length())
        # One race per loop: set once you race (or say no), cleared by reset_loop().
        self.race_done = False
        self.area_name = self.level.start_area  # the area (map) the player is in
        # A portal only works once you've stepped OFF a portal. Without this,
        # you'd arrive standing on the other portal and bounce straight back.
        self.portal_ready = True
        self.link_ready = True

        # A replay is playing any level other than the one you're up to.
        # Replays don't show sub-parts built in other levels on the machine.
        self.is_replay = (level_id != self.progress.current_level)
        # Race bonuses only count on your FIRST visit to a level, before you
        # leave it cleared (design doc). Checked once, when the visit starts,
        # so racing from the "cleared" screen of that same visit still counts,
        # but a replay of a cleared level is only practice.
        self.bonus_counts = level_id not in self.progress.cleared_levels

        self.camera = Camera()
        self.state = LevelScene.PLAYING
        self.next_level = None  # set when a level is cleared and another follows
        self.elapsed = 0        # seconds since the scene began (for the portal glow)
        self.message_text = ""
        self.message_colour = settings.TEXT
        self.message_time_left = 0

        # Utilities used during THIS loop (their ids). If the loop resets
        # they come back; if you clear the level in this loop, they're gone.
        self.used_this_loop = set()
        # Utilities you own from earlier levels that carry over (by id),
        # loaded once from their level files.
        self.carried_over = {}
        self.setup_utilities()
        self.setup_production()

        # The start sequence (Step 14). Locks and terminals live in the
        # level (LOOP state: doors lock again every loop). 'active' is the
        # puzzle or terminal on screen while in the PUZZLE state.
        self.intro = Intro(self.level.intro) if self.level.intro else None
        # The Nuclear Plant's hazards (Step 16), LOOP state like the rest.
        self.dosimeter = Dosimeter()
        self.reactor = Reactor(self.level.reactor) if self.level.reactor else None
        self.coolant_routed = False  # the valve puzzle solved: no flood, reactor cools
        self.loop_elapsed = 0.0      # seconds since this loop began (vents, flood)
        self.active = None
        self.active_lock = None
        if self.intro:
            self.state = LevelScene.INTRO

    # ---------------- helpers ----------------

    @property
    def area(self):
        """The Area object the player is in. A @property is read like a
        variable (self.area) but works it out each time it's used."""
        return self.level.areas[self.area_name]

    def loop_length(self):
        """This level's loop length, worked out from Progress (see progress.py)."""
        return self.progress.loop_length(self.level.id, self.level.loop_cap)

    def can_race(self):
        """True if this level has a race and you haven't had this loop's yet.
        (The Prison has no race: its level file has "track": null.)"""
        return self.level.track is not None and not self.race_done

    def race_slot(self):
        """The race gets the last 40% of the loop: 32 s of an 80 s loop."""
        return settings.RACE_SHARE * self.time_loop.duration

    def show_message(self, text, colour=settings.TEXT):
        self.message_text, self.message_colour = text, colour
        self.message_time_left = settings.MESSAGE_TIME

    def reset_loop(self, announce=True, reason=None):
        """Reset EVERYTHING that belongs to this loop only. Never 'progress'.
        'reason' is shown instead of "The loop resets..." (e.g. a trap)."""
        self.area_name = self.level.start_area  # every loop starts at the machine
        self.player.reset()  # back to S; parts leave the bag (they go home below)
        self.portal_ready = True
        self.link_ready = True
        self.race_done = False  # a new loop brings a new race
        # Each new loop lasts as long as Progress says, so race wins make
        # the NEXT loop longer.
        self.time_loop.duration = self.loop_length()
        self.time_loop.reset()
        self.level.machine.reset()
        for part in self.level.parts:
            part.reset()
        # Traps: lasers back on, mirrors and bridges gone, robots back to
        # the start of their routes.
        for area in self.level.areas.values():
            area.reset_traps()
        for robot in self.level.robots:
            robot.reset()
        self.used_this_loop = set()
        self.setup_utilities()
        self.setup_production()
        for lock in self.level.locks:
            lock.reset()      # locked again, tries back
        for terminal in self.level.terminals:
            terminal.reset()
        self.active = self.active_lock = None
        self.dosimeter.reset()
        if self.reactor:
            self.reactor.reset()
        self.coolant_routed = False
        self.loop_elapsed = 0.0
        # A new loop always starts in normal play, even if the old one ended
        # while a puzzle was open (time ran out, a meltdown, a robot saw you).
        # Otherwise the scene would still think a puzzle is on screen.
        self.state = LevelScene.PLAYING
        if self.intro:
            # Every loop starts the same way: the prisoner wakes you.
            self.intro.reset()
            self.state = LevelScene.INTRO
        if announce:
            self.show_message(reason or "The loop resets...", settings.TIMER_WARNING)

    def setup_utilities(self):
        """Start of a loop: utilities you own go into your bag (while there's
        room); every other utility lies where it was found.

        Only THIS level's utilities go in the bag for now. Ones you own from
        other levels wait until the locker at the machine exists (design doc).
        """
        bag = self.player.bag
        bag.items = [item for item in bag.items if item.kind != "utility"]
        for utility in self.level.utilities:
            utility.reset()
            if utility.id in self.progress.utilities and bag.has_room():
                utility.state = Utility.CARRIED
                bag.add(utility)
        # Then owned utilities from OTHER levels that carry over (the power
        # cell from the Prison's dead robot), if there's still room.
        this_level = {utility.id for utility in self.level.utilities}
        for utility_id in self.progress.utilities:
            if utility_id in this_level:
                continue
            if utility_id not in self.carried_over:
                self.carried_over[utility_id] = load_owned_utility(utility_id)
            utility = self.carried_over[utility_id]
            if utility is None or not utility.carries_over:
                continue
            utility.reset()
            if bag.has_room():
                utility.state = Utility.CARRIED
                bag.add(utility)

    def setup_production(self):
        """Start of a loop: production steps rewind (except persistent ones),
        and a part made by an unfinished chain doesn't exist yet."""
        self.active_step = None
        for chain in self.level.production:
            chain.reset()
            if not chain.complete(self.progress):
                self.chain_part(chain).state = Part.UNMADE

    def chain_part(self, chain):
        return next(part for part in self.level.parts if part.symbol == chain.part_symbol)

    def near_station(self):
        """(chain, step) of the production station you're next to, or None."""
        reach = self.player.rect.inflate(settings.TILE_SIZE, settings.TILE_SIZE)
        for chain in self.level.production:
            for step in chain.steps:
                if step.area == self.area_name and reach.colliderect(step.rect):
                    return chain, step
        return None

    def use_station(self, chain, step):
        """E at a production station: do this step, if its turn has come."""
        if step.is_done(self.progress):
            self.show_message(f"{step.name}: already done")
            return
        waiting_for = chain.next_step(self.progress)
        if waiting_for is not step:
            self.show_message(f"Not yet: {waiting_for.name} comes first")
            return
        if step.puzzle:
            self.active, self.active_lock, self.active_step = step.puzzle, None, (chain, step)
            self.state = LevelScene.PUZZLE
        else:
            self.complete_step(chain, step)

    def complete_step(self, chain, step):
        step.done_this_loop = True
        if step.persistent and self.progress.set_flag(step.flag):
            self.progress.save(settings.SAVE_PATH)  # made of chrono-alloy: it outlasts the loop
        self.show_message(step.done_message, settings.WIN)
        if chain.complete(self.progress):
            part = self.chain_part(chain)
            part.reset()  # it appears where the chain delivers it
            self.show_message(f"The {part.name} is ready!", settings.WIN)

    def pages_found(self):
        return sum(1 for page in self.level.pages if page.flag in self.progress.flags)

    def all_utilities(self):
        """This level's utilities plus any carried in from earlier levels."""
        others = [u for u in self.carried_over.values() if u is not None and u.carries_over]
        return self.level.utilities + others

    def closed_doors(self):
        """The door tiles of every lock in this area that's still locked."""
        return [door for lock in self.level.locks
                if lock.area == self.area_name and not lock.is_open for door in lock.doors]

    def near_lock(self):
        """The locked lock the player is standing next to, or None."""
        reach = self.player.rect.inflate(settings.TILE_SIZE, settings.TILE_SIZE)
        for lock in self.level.locks:
            if lock.area == self.area_name and not lock.is_open and reach.collidelist(lock.reach_rects()) != -1:
                return lock
        return None

    def near_terminal(self):
        reach = self.player.rect.inflate(settings.TILE_SIZE, settings.TILE_SIZE)
        for terminal in self.level.terminals:
            if terminal.area == self.area_name and reach.colliderect(terminal.rect):
                return terminal
        return None

    def hints_here(self):
        return [hint for hint in self.level.hints if hint["area"] == self.area_name]

    def use_utility(self):
        """C: use a utility from the bag on whatever it works on here.
        The newest one that can do something here is used."""
        bag = self.player.bag
        carried = [item for item in bag.items if item.kind == "utility"]
        if not carried:
            self.show_message("No utility in the bag")
            return
        for utility in reversed(carried):
            if self.apply_utility(utility):
                bag.remove(utility)
                utility.state = Utility.USED
                self.used_this_loop.add(utility.id)
                self.show_message(f"Used the {utility.name}")
                return
        self.show_message("Nothing here to use it on")

    def apply_utility(self, utility):
        """Try a utility here. Returns True if it did something."""
        # 'reach' = the player's box grown by one tile, so standing next to
        # a stand or post is close enough.
        reach = self.player.rect.inflate(settings.TILE_SIZE, settings.TILE_SIZE)
        if utility.type == "mirror":
            for stand in self.area.mirror_stands:
                if reach.colliderect(stand.rect) and not stand.has_mirror:
                    stand.place_mirror()  # the laser beside it switches off
                    return True
        elif utility.type == "rope":
            for post in self.area.rope_posts:
                if reach.colliderect(post.rect) and not post.bridge_up:
                    post.raise_bridge()
                    return True
        elif utility.type == "emp":
            centre = pygame.Vector2(self.player.rect.center)
            radius = settings.EMP_RADIUS * settings.TILE_SIZE
            close = [robot for robot in self.robots_here()
                     if robot.pos.distance_to(centre) <= radius]
            for robot in close:
                robot.stun()
            return len(close) > 0  # don't waste it when no robot is near
        return False

    def robots_here(self):
        return [robot for robot in self.level.robots if robot.area == self.area_name]

    def check_traps(self):
        """Lasers, the moat and robots. Any of them ends the loop.
        Returns the reason as text, or None if you're safe."""
        player_box = self.player.rect
        area = self.area
        for laser in area.laser_groups:
            if laser.touches(player_box):
                return "Zapped by a laser!"
        if in_moat(player_box.center, area.moat, area.rope_posts):
            return "You fell into the poisonous moat!"
        for robot in self.robots_here():
            if robot.touches(player_box) or robot.sees(player_box, area.walls):
                return "A police robot spotted you!"
        for press in self.level.presses:
            if press.area == self.area_name and press.crushes(player_box, self.loop_elapsed):
                return "Crushed by a press!"
        for arm in self.level.arms:
            if arm.area == self.area_name and arm.hits(player_box, self.loop_elapsed):
                return "Hit by a robot arm!"
        for crane in self.level.cranes:
            if crane.area == self.area_name and crane.crushes(player_box, self.loop_elapsed):
                return "Crushed by a swinging container!"
        if tide_is_high(self.loop_elapsed) and tile_of(player_box.center) in area.tide:
            return "Swept off the pier by the tide!"
        standing_on = tile_of(player_box.center)
        if standing_on in area.vents and vent_is_bursting(standing_on[0], self.loop_elapsed):
            return "Scalded by a steam vent!"
        if self.flooded() and standing_on in area.flood:
            return "Swept away by the coolant flood!"
        return None

    def flooded(self):
        """Has the leaking coolant flooded the basement yet this loop?"""
        if self.level.flood_after is None or self.coolant_routed:
            return False
        return self.loop_elapsed >= self.level.flood_after

    def use_portal(self):
        """Travel to the other area when the player stands on a portal."""
        portal = self.area.portal
        if portal is None or not self.level.portal_links:
            return
        standing_on_it = portal.collidepoint(self.player.rect.center)
        if not standing_on_it:
            self.portal_ready = True  # stepped off: portals work again
        elif self.portal_ready:
            destination = self.level.portal_links[self.area_name]
            self.area_name = destination
            # Arrive on the destination's portal, with everything in the bag.
            self.player.teleport(self.level.portal_arrival(destination))
            self.portal_ready = False  # must step off before it works again

    def use_links(self):
        """Stairs and doorways (Step 20): step onto one end of a link and you
        come out on the other end, in the other area. Like portals, a link
        only works again once you've stepped off one, or you'd bounce back."""
        on_a_link = False
        for ends in self.level.links:
            for here, there in ((ends[0], ends[1]), (ends[1], ends[0])):
                if here["area"] == self.area_name and here["rect"].collidepoint(self.player.rect.center):
                    on_a_link = True
                    if self.link_ready:
                        self.area_name = there["area"]
                        self.player.teleport(centred_in(there["rect"], settings.PLAYER_SIZE))
                        self.link_ready = False
                        return
        if not on_a_link:
            self.link_ready = True

    def draw_links(self, screen):
        """Each link end: a doorway with a small label, like "Up" or "Ship"."""
        fonts = self.game.fonts
        for ends in self.level.links:
            for end in ends:
                if end["area"] != self.area_name:
                    continue
                box = self.camera.to_screen(end["rect"])
                pygame.draw.rect(screen, settings.LINK, box.inflate(-4, -4), width=3, border_radius=4)
                if end["label"]:
                    label = fonts["small"].render(end["label"], True, settings.LINK)
                    screen.blit(label, label.get_rect(midbottom=(box.centerx, box.top - 2)))

    def drop_item(self):
        """Q: put the most recently picked-up item on the ground where you stand."""
        bag = self.player.bag
        if not bag.items:
            self.show_message("The bag is empty")
            return
        item = bag.take_last()
        item.drop_at(self.player.rect.center, self.area_name)
        self.show_message(f"Dropped {item.name}")

    def clear_level(self):
        """The level's sub-part is built: record it, save, and find what's next."""
        was_current = (self.level.id == self.progress.current_level)
        # Utilities used in the loop that cleared the level are gone for good.
        self.progress.utilities = [uid for uid in self.progress.utilities
                                   if uid not in self.used_this_loop]
        self.progress.clear_level(self.level.id)
        # Save at once, so a cleared level can never be lost.
        self.progress.save(settings.SAVE_PATH)
        # Clearing your current level unlocks the next one. A replay of an
        # earlier level doesn't, so it just goes back to the menu.
        if was_current and self.progress.current_level != self.level.id:
            self.next_level = self.progress.current_level
        self.state = LevelScene.CLEARED

    # ---------------- racing ----------------

    def start_race(self):
        """Hand over to the race track. This scene waits, paused, until
        the RaceScene calls race_over()."""
        self.race_done = True
        self.game.scene = RaceScene(self.game, self, self.level.track, self.race_slot())

    def record_race_win(self, bonus):
        """Called by the RaceScene on a win. Keeps the bonus if it's this
        level's best, and saves at once. Returns True for a new best.
        A practice race (a replay of a cleared level) changes nothing."""
        if not self.bonus_counts:
            return False
        new_best = self.progress.record_race_win(self.level.id, bonus)
        self.progress.save(settings.SAVE_PATH)
        return new_best

    def race_over(self, won, bonus):
        """Called by the RaceScene when the player leaves the result screen."""
        self.game.scene = self
        if self.state == LevelScene.CLEARED:
            return  # raced after clearing the level: back to the cleared screen
        self.state = LevelScene.PLAYING
        if won:
            # Future loops are longer (if this was a new best)...
            self.time_loop.duration = self.loop_length()
            # ...and THIS loop goes on, with the clock SET to the bonus
            # (not the time left + the bonus: the race used up that time).
            self.time_loop.time_left = bonus
            self.show_message(f"{format_time(bonus)} on the clock", settings.WIN)
        else:
            # The race was the end of the loop: no time is left.
            self.reset_loop()

    # ---------------- the three scene methods ----------------

    def handle_event(self, event):
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE and self.state != LevelScene.PUZZLE:
            self.game.scene = MenuScene(self.game)
        elif event.key == pygame.K_F5 and self.state != LevelScene.PUZZLE:   # save progress
            self.progress.save(settings.SAVE_PATH)
            self.show_message("Game saved")
        elif self.state == LevelScene.INTRO:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.intro.next_line()
            elif event.key == pygame.K_SPACE:
                self.intro.skip()
        elif self.state == LevelScene.PUZZLE:
            result = self.active.handle_event(event)
            if result == "close":
                self.state = LevelScene.PLAYING
            elif result == "spend":
                # A calibration test run: it takes a little of the loop.
                self.time_loop.time_left -= settings.CALIBRATION_TEST_COST
            elif result == "correct" and self.active_step:
                self.state = LevelScene.PLAYING
                chain, step = self.active_step
                self.active_step = None
                self.complete_step(chain, step)
            elif result == "correct":
                self.active_lock.is_open = True
                if self.active_lock.effect == "cool_reactor":
                    self.coolant_routed = True
                    if self.reactor:
                        self.reactor.cooled = True
                self.state = LevelScene.PLAYING
                self.show_message(self.active_lock.open_message, settings.WIN)
            elif result == "fail":
                reason = self.active.fail_reason
                self.state = LevelScene.PLAYING
                self.reset_loop(reason=reason)
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_e:
            lock, station, terminal = self.near_lock(), self.near_station(), self.near_terminal()
            if lock:
                if isinstance(lock.puzzle, BlueprintPuzzle):
                    lock.puzzle.found = self.pages_found()
                self.active, self.active_lock, self.active_step = lock.puzzle, lock, None
                self.state = LevelScene.PUZZLE
            elif station:
                self.use_station(*station)
            elif terminal:
                self.active, self.active_lock, self.active_step = terminal, None, None
                self.state = LevelScene.PUZZLE
            else:
                self.show_message("Nothing to use here")
        elif self.state == LevelScene.RACE_PROMPT:
            if event.key == pygame.K_y:
                self.start_race()
            elif event.key == pygame.K_n:
                # No race this loop: stay in town until the loop ends.
                self.race_done = True
                self.state = LevelScene.PLAYING
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_q:
            self.drop_item()
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_c:
            self.use_utility()
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_x:
            # Skip to the race: the time until the race slot is lost.
            if self.level.track is None:
                self.show_message("There's no race in this level")
            elif self.race_done:
                self.show_message("Only one race per loop")
            else:
                self.time_loop.time_left = self.race_slot()
                self.start_race()
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_r:
            self.reset_loop()                      # DEBUG: reset right away
        elif self.state == LevelScene.PLAYING and event.key == pygame.K_b:
            # DEBUG: one more bag slot, saved like real progress.
            self.progress.bag_capacity += 1
            self.player.bag.capacity = self.progress.bag_capacity
            self.show_message(f"Bag: {self.player.bag.capacity} slots")
        elif self.state == LevelScene.CLEARED and event.key == pygame.K_r and self.can_race():
            # Sub-part built before the race: you may still race for the bonus.
            self.start_race()
        elif self.state == LevelScene.CLEARED and event.key == pygame.K_RETURN:
            if self.next_level is not None:
                self.game.scene = LevelScene(self.game, self.next_level)
            else:
                self.game.scene = MenuScene(self.game)
        elif self.state == LevelScene.CLEARED and event.key == pygame.K_m:
            self.game.scene = MenuScene(self.game)

    def update(self, dt):
        self.elapsed += dt
        if self.state == LevelScene.INTRO:
            # The start sequence: the world (and the loop timer) waits.
            self.intro.update(dt)
            if self.intro.done:
                self.state = LevelScene.PLAYING
        elif self.state in (LevelScene.PLAYING, LevelScene.PUZZLE):
            level = self.level
            # At a puzzle you stand still, but the clock and robots don't wait.
            if self.state == LevelScene.PLAYING:
                self.move_and_collect(dt)

            # Traps: robots patrol, bridges count down; then has anything got you?
            for robot in level.robots:
                robot.update(dt)
            for post in self.area.rope_posts:
                post.update(dt)
            caught = self.check_traps()

            # The plant's hazards (Step 16).
            self.loop_elapsed += dt
            standing_on = tile_of(self.player.rect.center)
            if self.dosimeter.update(dt, standing_on in self.area.radiation):
                caught = caught or "Radiation sickness! You collapse."
            if self.reactor and self.reactor.update(dt):
                caught = caught or "MELTDOWN! The reactor explodes."

            if caught:
                self.reset_loop(reason=caught)
            elif level.machine.is_complete():
                self.clear_level()
            # Count down; update() returns True on the frame time runs out.
            elif self.time_loop.update(dt):
                self.reset_loop()
            elif (self.state == LevelScene.PLAYING and self.can_race()
                  and self.time_loop.time_left <= self.race_slot()):
                # The race slot has begun: ask. Snap the clock to exactly the
                # slot so the race gets its full time, whatever the frame timing.
                # In RACE_PROMPT this method stops counting down, so the timer
                # is paused while the question is on screen.
                self.time_loop.time_left = self.race_slot()
                self.state = LevelScene.RACE_PROMPT

        self.message_time_left = max(0, self.message_time_left - dt)

    def move_and_collect(self, dt):
        """Walk, use portals, pick things up and install parts."""
        level = self.level
        walls = solid_rects(level, self.area_name, self.closed_doors())
        self.player.update(dt, walls)
        self.use_links()
        # A conveyor belt carries you along, on top of your own walking.
        push = belt_push(self.area.belts, self.player.rect.center)
        if push:
            self.player.move(push, dt, walls, speed=settings.BELT_SPEED)
        self.use_portal()

        # Only the parts in this area can be picked up, and the machine
        # only works if it's in this area too.
        parts_here = [part for part in level.parts if part.area == self.area_name]
        machine_here = level.machine if self.area_name == level.machine_area else None
        update_parts(self.player, parts_here, machine_here)

        # Torn blueprint pages: finding one is knowledge, so it's saved for good.
        for page in level.pages:
            if (page.area == self.area_name and page.flag not in self.progress.flags
                    and page.rect.colliderect(self.player.rect)):
                self.progress.set_flag(page.flag)
                self.progress.save(settings.SAVE_PATH)
                self.show_message(f"A torn blueprint page ({self.pages_found()} of {len(level.pages)})",
                                  settings.WIN)

        # Utilities: picking one up makes it yours for good, so save.
        utilities_here = [u for u in self.all_utilities() if u.area == self.area_name]
        for utility in update_utilities(self.player, utilities_here):
            if utility.id not in self.progress.utilities:
                self.progress.utilities.append(utility.id)
                self.progress.save(settings.SAVE_PATH)
            self.show_message(f"Picked up the {utility.name}  (C: use)")

    def draw(self, screen):
        level, player, camera, area = self.level, self.player, self.camera, self.area

        # Point the camera at the player, then draw the WORLD through it.
        camera.follow(player.rect, area.width, area.height)
        screen.fill(settings.BACKGROUND)  # shows around maps smaller than the window
        screen.blit(area.background, camera.to_screen(area.background.get_rect()))

        if area.portal is not None and level.portal_links:
            self.draw_portal_glow(screen, camera.to_screen(area.portal))
        if self.area_name == level.machine_area:
            # Sub-parts from OTHER cleared levels (persistent) sit on the
            # machine, but only when playing your current level, not a replay.
            if self.is_replay:
                built = 0
            else:
                built = len([lid for lid in self.progress.cleared_levels if lid != level.id])
            level.machine.draw(screen, camera, built)
        for part in level.parts:
            if part.area == self.area_name:
                part.draw(screen, camera)
        draw_belts(screen, camera, area.belts, self.elapsed)
        draw_tide(screen, camera, area.tide, self.loop_elapsed)
        draw_radiation(screen, camera, area.radiation, self.elapsed)
        draw_vents(screen, camera, area.vents, self.loop_elapsed)
        draw_flood(screen, camera, area.flood, self.flooded(), self.elapsed)
        self.draw_traps(screen)
        self.draw_doors_and_hints(screen)
        self.draw_links(screen)
        for lamp in level.lamps:
            if lamp["area"] == self.area_name:
                draw_lamp(screen, camera, lamp["tile"], lamp["message"], self.loop_elapsed)
        for utility in self.all_utilities():
            if utility.area == self.area_name:
                utility.draw(screen, camera)
        player.draw(screen, camera)
        for press in level.presses:
            if press.area == self.area_name:
                press.draw(screen, camera, self.loop_elapsed)
        for arm in level.arms:
            if arm.area == self.area_name:
                arm.draw(screen, camera, self.loop_elapsed)
        for crane in level.cranes:
            if crane.area == self.area_name:
                crane.draw(screen, camera, self.loop_elapsed)
        if self.state == LevelScene.INTRO:
            self.intro.draw(screen, camera, self.game.fonts, self.elapsed)
        # Show what's in the bag as a row of small squares above the player.
        items = player.bag.items
        if items:
            on_screen = camera.to_screen(player.rect)
            spacing = settings.PART_SIZE + 2
            first_x = on_screen.centerx - (len(items) - 1) * spacing / 2
            for i, item in enumerate(items):
                item.draw_at(screen, (first_x + i * spacing, on_screen.top - 12))

        # SCREEN things (they don't scroll): the HUD and the overlays.
        self.draw_hud(screen)
        self.draw_plant_meters(screen)
        if self.state == LevelScene.PLAYING:
            hint = hint_near(player.rect, self.hints_here())
            if hint:
                draw_text_box(screen, self.game.fonts, [(line, settings.TEXT) for line in hint["text"].split("\n")],
                              title=hint.get("title", "Scratched on the wall, next to a drawing:"))
        if self.state == LevelScene.PUZZLE:
            darken(screen)
            self.active.draw(screen, self.game.fonts)
        elif self.state == LevelScene.RACE_PROMPT:
            self.draw_race_prompt(screen)
        elif self.state == LevelScene.CLEARED:
            self.draw_cleared(screen)
        if self.message_time_left > 0:
            message = self.game.fonts["medium"].render(self.message_text, True, self.message_colour)
            centre = (settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2 - 100)
            screen.blit(message, message.get_rect(center=centre))

    def draw_plant_meters(self, screen):
        """Just under the HUD: the reactor's temperature (the second timer),
        and your radiation dose while you have any."""
        fonts = self.game.fonts
        y = settings.HUD_HEIGHT + 8
        if self.reactor:
            self.reactor.draw(screen, fonts, (16, y))
            y += 26
        if self.area.tide:
            draw_tide_meter(screen, fonts, (16, y), self.loop_elapsed)
            y += 26
        if self.dosimeter.dose > 0:
            label = fonts["small"].render("Radiation", True, settings.TEXT)
            screen.blit(label, (16, y))
            bar = pygame.Rect(16 + label.get_width() + 10, y + 4, 160, 12)
            pygame.draw.rect(screen, settings.HUD_BAR, bar.inflate(4, 4))
            filled = bar.copy()
            filled.width = round(bar.width * self.dosimeter.share())
            colour = settings.TIMER_WARNING if self.dosimeter.share() > 0.6 else settings.RADIATION_GLOW
            pygame.draw.rect(screen, colour, filled)

    def draw_doors_and_hints(self, screen):
        camera = self.camera
        for lock in self.level.locks:
            if lock.area == self.area_name:
                lock.draw_on_map(screen, camera)
                lock.draw_station(screen, camera)
        for chain in self.level.production:
            waiting_for = chain.next_step(self.progress)
            for step in chain.steps:
                if step.area == self.area_name:
                    draw_station(screen, camera, step, self.progress, step is waiting_for)
        for page in self.level.pages:
            if page.area == self.area_name:
                page.draw(screen, camera, self.progress)
        for terminal in self.level.terminals:
            if terminal.area == self.area_name:
                terminal.draw_on_map(screen, camera)
        for hint in self.hints_here():
            draw_hint_picture(screen, camera, hint, self.elapsed)

    def draw_traps(self, screen):
        camera, area = self.camera, self.area
        for post in area.rope_posts:
            post.draw(screen, camera)
        for laser in area.laser_groups:
            laser.draw(screen, camera, self.elapsed)
        for stand in area.mirror_stands:
            stand.draw(screen, camera)
        robots = self.robots_here()
        if robots:
            # View cones go on one see-through layer, drawn under the robots.
            overlay = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT), pygame.SRCALPHA)
            for robot in robots:
                robot.draw_view(overlay, camera)
            screen.blit(overlay, (0, 0))
            for robot in robots:
                robot.draw(screen, camera)

    def draw_portal_glow(self, screen, portal_rect):
        # math.sin swings smoothly between -1 and 1; turn that into 0..1
        # so the ring grows and shrinks about once a second.
        pulse = (math.sin(self.elapsed * 6) + 1) / 2
        ring = portal_rect.inflate(4 + pulse * 8, 4 + pulse * 8)
        pygame.draw.rect(screen, settings.PORTAL_GLOW, ring, width=2, border_radius=6)

    def draw_hud(self, screen):
        """The bar at the top: level, timer, loop length, parts."""
        fonts = self.game.fonts
        bar = pygame.Rect(0, 0, settings.SCREEN_WIDTH, settings.HUD_HEIGHT)
        pygame.draw.rect(screen, settings.HUD_BAR, bar)

        # Centre: the countdown, red in the last few seconds.
        if self.time_loop.time_left <= settings.WARNING_TIME:
            timer_colour = settings.TIMER_WARNING
        else:
            timer_colour = settings.TEXT
        timer_text = fonts["timer"].render(self.time_loop.display_text(), True, timer_colour)
        # get_rect(midtop=...) positions the text by its top-centre point.
        timer_rect = timer_text.get_rect(midtop=(settings.SCREEN_WIDTH // 2, 4))
        screen.blit(timer_text, timer_rect)
        loop_text = fonts["small"].render(f"Loop: {format_time(self.time_loop.duration)}",
                                          True, settings.DIM_TEXT)
        screen.blit(loop_text, loop_text.get_rect(midtop=(timer_rect.centerx, timer_rect.bottom)))

        # Left: the level name, plus the area when the level has several.
        name = self.level.name
        area_label = self.area_name.replace("_", " ").capitalize()
        if len(self.level.areas) > 1 and area_label.lower() != name.lower():
            name += " - " + area_label
        level_text = fonts["small"].render(name, True, settings.TEXT)
        screen.blit(level_text, (16, 36))
        hints = []
        if self.near_lock():
            hints.append("E: unlock")
        elif self.near_station():
            hints.append("E: use machine")
        elif self.near_terminal():
            hints.append("E: read")
        if any(item.kind == "utility" for item in self.player.bag.items):
            hints.append("C: use utility")
        if self.can_race():
            hints.append("X: race now")
        if hints:
            # Top row, beside the FPS counter: long level names on the row
            # below would otherwise push the hints into the timer.
            hint = fonts["small"].render("   ".join(hints), True, settings.DIM_TEXT)
            screen.blit(hint, (96, 12))

        # Right: the bag's slots, the parts counter beside them, and below,
        # the names of what's in the bag.
        right = settings.SCREEN_WIDTH - 16
        bag = self.player.bag
        slots_left = bag.draw_slots(screen, (right, 8))
        machine = self.level.machine
        counter = fonts["small"].render(f"Parts installed: {len(machine.installed)}/{machine.total_parts}",
                                        True, settings.TEXT)
        screen.blit(counter, counter.get_rect(topright=(slots_left - 16, 12)))
        if bag.items:
            names = ", ".join(item.name for item in bag.items)
        else:
            names = f"Bag: empty ({bag.capacity} slot{'s' if bag.capacity != 1 else ''})"
        bag_text = fonts["small"].render(names, True, settings.DIM_TEXT)
        screen.blit(bag_text, bag_text.get_rect(topright=(right, 36)))

    def draw_race_prompt(self, screen):
        fonts = self.game.fonts
        darken(screen)
        centre_x, centre_y = settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2
        title = fonts["big"].render("Race?", True, settings.HIGHLIGHT)
        screen.blit(title, title.get_rect(center=(centre_x, centre_y - 30)))
        lines = [f"Y: race, with {format_time(self.time_loop.time_left)} to finish a lap",
                 "N: stay in town until the loop ends"]
        for i, line in enumerate(lines):
            text = fonts["small"].render(line, True, settings.TEXT)
            screen.blit(text, text.get_rect(center=(centre_x, centre_y + 22 + i * 28)))

    def draw_cleared(self, screen):
        fonts = self.game.fonts
        darken(screen)
        centre_x, centre_y = settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2
        title = fonts["big"].render(f"{self.level.name} cleared!", True, settings.WIN)
        screen.blit(title, title.get_rect(center=(centre_x, centre_y - 30)))
        saved = fonts["small"].render("Sub-part built. Progress saved.", True, settings.TEXT)
        screen.blit(saved, saved.get_rect(center=(centre_x, centre_y + 22)))
        if self.next_level is not None:
            hint_text = f"Enter: continue to the {read_level_name(self.next_level)}     M: menu"
        else:
            hint_text = "Enter: back to the menu"
        hint = fonts["small"].render(hint_text, True, settings.TEXT)
        screen.blit(hint, hint.get_rect(center=(centre_x, centre_y + 50)))
        if self.can_race():
            race = fonts["small"].render("R: race for a time bonus first", True, settings.HIGHLIGHT)
            screen.blit(race, race.get_rect(center=(centre_x, centre_y + 78)))


# =====================================================================
#  RACING (one lap against a rival and the clock, with weapons)
# =====================================================================

class TrackSurface:
    """What a car needs from the track this frame: the barriers (including
    containers the cranes have dropped) and how fast each tile lets it go."""

    def __init__(self, area, dropped):
        self.walls = area.walls + dropped
        self.speed_at = area.speed_at


class RaceScene:
    RACING = "racing"
    WON = "won"          # first over the line
    LOST = "lost"        # out of time, gave up, or a rival finished first

    def __init__(self, game, return_to, track_id, slot):
        self.game = game
        self.return_to = return_to  # the paused LevelScene; we report back to it
        self.track = Track(track_id)
        area = self.track.area
        self.car = Car(area.start_tile.center, self.track.start_angle)
        # Rivals: the same Car with the same settings, in another colour,
        # each driven by a RivalDriver instead of the keyboard.
        self.rivals = []
        for start in self.track.rival_starts:
            rival_car = Car(start, self.track.start_angle, settings.RIVAL_BODY, settings.RIVAL_FRONT)
            self.rivals.append(RivalDriver(rival_car, self.track.waypoints))
        self.camera = Camera()
        # Weapons (Step 12): mystery crates on the track, and every bullet
        # and mine in play. Each race starts fresh: all crates back, no shots.
        self.crates = [Crate(centre) for centre in self.track.crates]
        self.bullets = []
        self.mines = []

        # The race clock. The race slot is the time left in the loop, so
        # running out here means the loop is over.
        self.slot = slot
        self.time_left = slot
        # Each car's next checkpoint (0 = checkpoint 1). When it equals the
        # number of checkpoints, that car's next crossing of the line wins.
        # A dictionary can use any object as a key, here each Car.
        self.next_checkpoint = {car: 0 for car in self.all_cars()}
        self.race_time = 0.0  # seconds since the start (for the steam bursts)
        self.dropped = []     # containers lying on the road right now (Step 19)
        self.state = RaceScene.RACING
        self.lost_reason = ""
        self.bonus = 0
        self.new_best = False

        # Skid marks are drawn straight onto a copy of the track picture, so
        # they stay forever (for this visit) and cost nothing to redraw.
        self.track_picture = area.background.copy()
        # Dust puffs: each is [x, y, velocity_x, velocity_y, seconds_left].
        self.dust = []

    def all_cars(self):
        return [self.car] + [rival.car for rival in self.rivals]

    # ---------------- race rules ----------------

    def crossed_line(self, car):
        """Checkpoints in order, then the finish line. True when 'car' finishes."""
        checkpoints = self.track.checkpoints
        index = self.next_checkpoint[car]
        if index < len(checkpoints):
            # collidelist() gives the index of the first rect touched, or -1.
            if car.rect.collidelist(checkpoints[index]) != -1:
                self.next_checkpoint[car] = index + 1
            return False
        return car.rect.collidelist(self.track.area.finish_tiles) != -1

    def check_result(self):
        """Has the race been decided this frame?"""
        if self.crossed_line(self.car):
            self.win()
            return
        for rival in self.rivals:
            if self.crossed_line(rival.car):
                self.lose("The rival finished first")
                return

    def win(self):
        # Design doc: bonus = the race slot + the time left in it at the finish.
        # A 32 s slot finished in 16 s earns 32 + 16 = 48 s.
        self.bonus = round(self.slot + self.time_left, 1)
        self.new_best = self.return_to.record_race_win(self.bonus)
        self.end(RaceScene.WON)

    def lose(self, reason):
        self.lost_reason = reason
        self.end(RaceScene.LOST)

    def end(self, result):
        self.state = result
        self.game.tuning.close()  # so Enter goes to the result screen, not the panel

    # ---------------- the three scene methods ----------------

    def handle_event(self, event):
        # The live tuning panel gets first look at every key (see tuning.py).
        if self.game.tuning.handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        if self.state == RaceScene.RACING and event.key == pygame.K_ESCAPE:
            self.lose("You gave up")
        elif self.state != RaceScene.RACING and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.return_to.race_over(self.state == RaceScene.WON, self.bonus)

    def player_controls(self):
        """Your keys. key.get_pressed() says which keys are HELD now."""
        keys = pygame.key.get_pressed()
        throttle = keys[pygame.K_w] or keys[pygame.K_UP]
        brake = keys[pygame.K_s] or keys[pygame.K_DOWN]
        steer = 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            steer -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            steer += 1
        return throttle, brake, steer, keys[pygame.K_SPACE]

    def player_fires(self):
        """Shift (either one) uses your weapon. Holding it keeps firing,
        as fast as the weapon's cooldown allows."""
        keys = pygame.key.get_pressed()
        return keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]

    def barriers(self):
        """The track's barriers plus any containers on the road right now."""
        return self.track.area.walls + self.dropped

    def update_drops(self):
        """Cranes lower containers on a schedule, and lift them again. One is
        only lowered when no car is underneath it: it waits for a gap."""
        due = self.track.drops_due(self.race_time)
        still_down = [rect for rect in self.dropped if rect in due]
        for rect in due:
            if rect not in still_down and rect.collidelist([car.rect for car in self.all_cars()]) == -1:
                still_down.append(rect)
        self.dropped = still_down
        # Rivals avoid containers that are down AND ones about to drop.
        coming = self.track.drops_coming(self.race_time)
        for rival in self.rivals:
            rival.blocked = self.dropped + coming

    def drive(self, car, controls, dt):
        """Move one car for this frame. A hard barrier hit slows it for a
        moment. Returns how hard it hit a barrier."""
        throttle, brake, steer, handbrake = controls
        impact = car.update(dt, throttle, brake, steer, handbrake, TrackSurface(self.track.area, self.dropped))
        car.bump(impact)
        # A conveyor strip shoves the car across it. If that would push it
        # into a barrier, the barrier wins and the car stays put.
        push = belt_push(self.track.area.belts, car.pos)
        if push:
            before = pygame.Vector2(car.pos)
            car.pos += pygame.Vector2(push) * settings.BELT_CAR_PUSH * dt
            car.sync_rect()
            if car.rect.collidelist(self.barriers()) != -1:
                car.pos = before
                car.sync_rect()
        return impact

    def update_weapons(self, dt, racing):
        """Crates, firing, and everything bullets and mines hit.
        Returns how hard YOUR car was hit, for the screen shake."""
        cars = self.all_cars()
        felt = 0
        if racing:
            # Driving over a crate opens it (and replaces your weapon).
            for car in cars:
                for crate in self.crates:
                    if crate.touches(car):
                        crate.open_for(car)
            # Fire: Shift for you, the AI's choice for each rival.
            if self.player_fires():
                use_weapon(self.car, self.bullets, self.mines)
            for rival in self.rivals:
                if rival.wants_to_fire(self.car):
                    use_weapon(rival.car, self.bullets, self.mines)

        # Bullets fly until they hit a car or a barrier, or run out of life.
        # We build a NEW list of the bullets still flying, because removing
        # items from a list while looping over it skips some of them.
        flying = []
        for bullet in self.bullets:
            bullet.update(dt)
            target = next((car for car in cars if bullet.hits(car)), None)
            if target is not None:
                gun_hit(target)
                if target is self.car:
                    felt = max(felt, settings.GUN_SHAKE_IMPACT)
            elif bullet.life > 0 and not bullet.hit_wall(self.barriers()):
                flying.append(bullet)
        self.bullets = flying

        # Mines wait where they were dropped until a car touches one.
        waiting = []
        for mine in self.mines:
            mine.update(dt)
            target = next((car for car in cars if mine.hits(car)), None)
            if target is not None:
                mine_hit(target)
                if target is self.car:
                    felt = max(felt, settings.MINE_SHAKE_IMPACT)
            else:
                waiting.append(mine)
        self.mines = waiting
        return felt

    def update(self, dt):
        self.race_time += dt
        self.update_drops()
        racing = (self.state == RaceScene.RACING)
        if racing:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0
                self.lose("Out of time")
                racing = False

        # 1. Drive every car. After the race they get no input and coast to
        # a stop behind the result screen instead of freezing.
        no_input = (False, False, 0, False)
        impact = self.drive(self.car, self.player_controls() if racing else no_input, dt)
        for rival in self.rivals:
            if racing:
                rival.rubber_band(self.car)
            rival.update_repair(dt)
            self.drive(rival.car, rival.controls() if racing else no_input, dt)

        # 2. Car-to-car crashes: check every PAIR of cars once. A hard crash
        # slows both cars for a moment, like a hard barrier hit.
        cars = self.all_cars()
        for i in range(len(cars)):
            for j in range(i + 1, len(cars)):
                crash = bump_cars(cars[i], cars[j])
                if crash > 0:
                    cars[i].bump(crash)
                    cars[j].bump(crash)
                    if cars[i] is self.car:
                        impact = max(impact, crash)  # you feel your own crashes

        # 3. Weapons: crates, firing, bullets and mines.
        impact = max(impact, self.update_weapons(dt, racing))

        # 4. The rules: checkpoints and the finish.
        if racing:
            self.check_result()

        # Game feel: the camera aims slightly AHEAD of the car (where it will be
        # in a moment), so you see more of the road you're driving towards.
        look_ahead = self.car.pos + self.car.velocity * settings.CAMERA_LOOKAHEAD
        area = self.track.area
        self.camera.follow_smoothly(look_ahead, area.width, area.height, dt)

        # Game feel: shake the screen on hard hits, harder for faster hits.
        if impact > settings.SHAKE_MIN_IMPACT:
            self.camera.shake(min(settings.SHAKE_MAX, impact * settings.SHAKE_PER_SPEED))
        self.camera.update_shake(dt)

        # Game feel: skid marks and dust while sliding sideways.
        for car in cars:
            if abs(car.sideways_speed()) > settings.SKID_SPEED:
                self.leave_skid_marks(car)
        self.update_dust(dt)

    def leave_skid_marks(self, car):
        for wheel in car.rear_wheels():
            pygame.draw.circle(self.track_picture, settings.SKID_MARK, wheel, 2)
            if random.random() < 0.3:  # a puff now and then, not every frame
                drift = pygame.Vector2(random.uniform(-30, 30), random.uniform(-30, 30))
                self.dust.append([wheel.x, wheel.y, drift.x, drift.y, 0.6])

    def update_dust(self, dt):
        for puff in self.dust:
            puff[0] += puff[2] * dt
            puff[1] += puff[3] * dt
            puff[4] -= dt
        self.dust = [puff for puff in self.dust if puff[4] > 0]  # remove faded puffs

    def draw(self, screen):
        camera = self.camera
        screen.fill(settings.BACKGROUND)
        screen.blit(self.track_picture, camera.to_screen(self.track_picture.get_rect()))
        draw_belts(screen, camera, self.track.area.belts, self.race_time)
        # Crane drops: a shadow just before one comes down, then the container.
        for rect in self.track.drops_coming(self.race_time):
            if rect not in self.dropped:
                pygame.draw.rect(screen, settings.CRANE_RAIL, camera.to_screen(rect), width=3)
        for rect in self.dropped:
            draw_container(screen, camera.to_screen(rect))
        for x, y, _, _, life in self.dust:
            spot = camera.to_screen(pygame.Rect(round(x), round(y), 0, 0)).topleft
            pygame.draw.circle(screen, settings.DUST, spot, 2 + life * 6)  # shrinks as it fades
        for thing in self.crates + self.mines:
            thing.draw(screen, camera)
        for rival in self.rivals:
            rival.car.draw(screen, camera)
        self.car.draw(screen, camera)  # yours last, so it's on top
        for bullet in self.bullets:
            bullet.draw(screen, camera)
        self.draw_steam(screen)
        self.draw_hud(screen)
        if self.state != RaceScene.RACING:
            self.draw_result(screen)
        self.game.tuning.draw(screen, self.game.fonts)

    def draw_steam(self, screen):
        """Steam bursts drawn OVER the cars and road, so they hide what's
        underneath: you drive through on memory. A cloud of overlapping puffs,
        drifting a little so it looks alive."""
        for rect in self.track.steam_showing(self.race_time):
            area = self.camera.to_screen(rect)
            cloud = pygame.Surface(area.size, pygame.SRCALPHA)
            step = settings.TILE_SIZE
            for x in range(0, area.width + step, step):
                for y in range(0, area.height + step, step):
                    wobble = math.sin(self.race_time * 2 + x * 0.05 + y * 0.07) * 6
                    pygame.draw.circle(cloud, (*settings.STEAM, 235), (x + wobble, y), step * 0.9)
            screen.blit(cloud, area)

    def draw_car_status(self, screen):
        """Top left: your weapon and ammo, then hits in a row and the car's
        state. (The FPS counter, drawn by main.py, sits to the left of line 1.)"""
        fonts = self.game.fonts
        car = self.car
        if car.weapon == "gun":
            weapon = f"Gun: {car.ammo} shot{'s' if car.ammo != 1 else ''}   Shift: fire"
        elif car.weapon == "mine":
            weapon = f"Mines: {car.ammo}   Shift: drop"
        else:
            weapon = "No weapon: drive over a crate"
        screen.blit(fonts["small"].render(weapon, True, settings.TEXT), (96, 12))

        # Line 2: "Hits 2/4" only while a streak is still live (within 3 s).
        x = 16
        parts = []
        if car.hit_streak > 0 and car.time_since_hit <= settings.HIT_STREAK_GAP:
            parts.append((f"Hits {car.hit_streak}/{settings.HITS_TO_BREAK}", settings.TEXT))
        if car.broken:
            parts.append(("BROKEN: half speed", settings.STATUS_BAD))
        if car.slow_left > 0:
            parts.append(("SLOWED", settings.STATUS_WARN))
        if not parts:
            parts.append(("Car OK", settings.DIM_TEXT))
        for text, colour in parts:
            surface = fonts["small"].render(text, True, colour)
            screen.blit(surface, (x, 36))
            x += surface.get_width() + 16

    def draw_hud(self, screen):
        fonts = self.game.fonts
        pygame.draw.rect(screen, settings.HUD_BAR, (0, 0, settings.SCREEN_WIDTH, settings.HUD_HEIGHT))
        self.draw_car_status(screen)

        # Centre: the race clock, red in the last few seconds, and what's next.
        colour = settings.TIMER_WARNING if self.time_left <= settings.WARNING_TIME else settings.TEXT
        clock = fonts["timer"].render(format_time(self.time_left), True, colour)
        clock_rect = clock.get_rect(midtop=(settings.SCREEN_WIDTH // 2, 4))
        screen.blit(clock, clock_rect)
        done = self.next_checkpoint[self.car]
        total = len(self.track.checkpoints)
        goal = f"Checkpoint {done + 1} of {total}" if done < total else "To the finish line!"
        goal_text = fonts["small"].render(goal, True, settings.DIM_TEXT)
        screen.blit(goal_text, goal_text.get_rect(midtop=(clock_rect.centerx, clock_rect.bottom)))

        # Right: the controls, and the speed under them.
        right = settings.SCREEN_WIDTH - 16
        hint = fonts["small"].render("WASD drive   Space drift   Tab tune   Esc give up",
                                     True, settings.DIM_TEXT)
        screen.blit(hint, hint.get_rect(topright=(right, 12)))
        # Total speed (length of the velocity), so sliding sideways still counts.
        speed = self.car.velocity.length() * settings.SPEED_DISPLAY_SCALE
        speed_text = fonts["small"].render(f"{speed:3.0f} km/h", True, settings.TEXT)
        screen.blit(speed_text, speed_text.get_rect(topright=(right, 36)))

    def draw_result(self, screen):
        fonts = self.game.fonts
        darken(screen)
        centre_x, centre_y = settings.SCREEN_WIDTH // 2, settings.SCREEN_HEIGHT // 2
        after_clearing = (self.return_to.state == LevelScene.CLEARED)
        if self.state == RaceScene.WON:
            title, colour = "You won!", settings.WIN
            lines = [f"Lap {self.slot - self.time_left:.1f} s.  "
                     f"Bonus: {self.slot:.1f} + {self.time_left:.1f} = {self.bonus:.1f} s"]
            if not self.return_to.bonus_counts:
                lines.append("Practice: this level is already cleared, so loops don't get longer")
            elif self.new_best:
                lines.append(f"New best! Loops here now last {format_time(self.return_to.loop_length())}")
            else:
                best = self.game.progress.best_bonus[self.return_to.level.id]
                lines.append(f"Your best is still {best:.1f} s, so loops don't get longer")
            if after_clearing:
                lines.append("Enter: back")
            else:
                lines.append(f"Enter: back to town with {format_time(self.bonus)} on the clock")
        else:
            title, colour = self.lost_reason + "!", settings.TIMER_WARNING
            if after_clearing:
                lines = ["No bonus this time.", "Enter: back"]
            else:
                lines = ["No bonus. The loop resets.", "Enter: back to the start of the loop"]
        title_text = fonts["big"].render(title, True, colour)
        screen.blit(title_text, title_text.get_rect(center=(centre_x, centre_y - 40)))
        for i, line in enumerate(lines):
            text = fonts["small"].render(line, True, settings.TEXT)
            screen.blit(text, text.get_rect(center=(centre_x, centre_y + 14 + i * 28)))
