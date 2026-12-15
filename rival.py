# rival.py
# The AI that drives a rival car (Step 11).
#
# The rival uses exactly the same Car as you, with the same settings. The
# only difference is WHO presses the keys: here, code decides each frame
# whether to accelerate, brake and steer, and then calls car.update() just
# like the RaceScene does for your keys.
#
# How it finds its way: the track file lists WAYPOINTS, points along the
# racing line in order. The rival steers towards the next one, and when it
# gets close, it aims for the one after. This is called "seek" steering, and
# it's how most simple racing AI works.

import math
import random

import pygame

import settings


class RivalDriver:
    def __init__(self, car, waypoints):
        self.car = car
        # Waypoints come in tiles (column, row); turn them into world pixels
        # at each tile's centre.
        size = settings.TILE_SIZE

        def centre(tile):
            return pygame.Vector2(tile[0] * size + size / 2, tile[1] * size + size / 2)

        # A waypoint is [column, row], or {"tile": [...], "alt": [...]} when
        # there's another way round if a dropped container blocks it.
        self.waypoints, self.alternatives = [], {}
        for i, point in enumerate(waypoints):
            if isinstance(point, dict):
                self.waypoints.append(centre(point["tile"]))
                self.alternatives[i] = centre(point["alt"])
            else:
                self.waypoints.append(centre(point))
        self.blocked = []          # rects of dropped containers, set by the race each frame
        self.lane_start = None     # the split (first waypoint index) we've picked a lane for
        self.use_alt = False       # ...and whether we picked the alternative lane
        self.target = 0            # index of the waypoint it's heading for
        self.near_player = False   # was it near your car last frame? (for the rubber band)
        self.repair_left = None    # seconds until a broken rival is repaired, or None

    def controls(self):
        """Decide this frame's 'keys'. Returns (throttle, brake, steer, handbrake)."""
        car = self.car
        target = self.choose(self.target)
        reach = settings.RIVAL_WAYPOINT_REACH * settings.TILE_SIZE
        if car.pos.distance_to(target) < reach:
            # Close enough: aim for the next waypoint. % wraps back to the first.
            self.target = (self.target + 1) % len(self.waypoints)
            target = self.choose(self.target)

        # Which way would it have to face to point at the target?
        # atan2 turns a direction (x, y) into an angle, in the same system
        # as car.angle (0 = right, 90 = down).
        to_target = target - car.pos
        wanted = math.degrees(math.atan2(to_target.y, to_target.x))
        # The difference, wrapped into -180..180, so it always turns the
        # short way round (+ means the target is to its right).
        error = (wanted - car.angle + 540) % 360 - 180

        steer = 0
        if error > settings.RIVAL_STEER_DEADZONE:
            steer = 1
        elif error < -settings.RIVAL_STEER_DEADZONE:
            steer = -1
        # A sharp corner at speed: lift off and brake instead of accelerating.
        sharp_corner = abs(error) > settings.RIVAL_BRAKE_ANGLE
        too_fast = car.velocity.length() > settings.RIVAL_BRAKE_SPEED
        brake = sharp_corner and too_fast
        throttle = not brake
        return throttle, brake, steer, False  # the AI never uses the handbrake

    def choose(self, index):
        """The waypoint to aim for. Waypoints with alternatives come in runs
        (two lanes side by side). The lane is picked ONCE, on the way into
        the run, so the rival never swerves across into the other lane."""
        main = self.waypoints[index]
        if index not in self.alternatives:
            self.lane_start = None
            return main
        start = index
        while start - 1 in self.alternatives:
            start -= 1
        if self.lane_start != start:        # coming up to a split: pick a lane
            self.lane_start = start
            self.use_alt = self.lane_blocked(start)
        return self.alternatives[index] if self.use_alt else main

    def lane_blocked(self, start):
        """Is anything dropped (or about to drop) along the main lane?
        clipline() gives the part of a line inside a rect: empty = clear."""
        points = [pygame.Vector2(self.car.pos)]
        i = start
        while i in self.alternatives:
            points.append(self.waypoints[i])
            i += 1
        return any(rect.clipline(a, b) for rect in self.blocked for a, b in zip(points, points[1:]))

    def rubber_band(self, player_car):
        """Near your car, flip a coin ONCE: 15% faster or 15% slower, until
        it's far from you again. (random.random() gives a number from 0 to 1,
        so '< 0.5' is true half the time: a coin flip.)"""
        distance = self.car.pos.distance_to(player_car.pos)
        near = distance < settings.RUBBER_BAND_DISTANCE * settings.TILE_SIZE
        if near and not self.near_player:
            if random.random() < 0.5:
                self.car.speed_factor = 1 + settings.RUBBER_BAND_CHANGE
            else:
                self.car.speed_factor = 1 - settings.RUBBER_BAND_CHANGE
        elif not near:
            self.car.speed_factor = 1.0
        self.near_player = near

    def wants_to_fire(self, player_car):
        """Should the rival use its weapon this frame?

        Gun: when you're nearly straight ahead and in range.
        Mines: when you're close behind it.
        It doesn't aim ahead of you ("leading" the shot), so a fast,
        swerving player can dodge.
        """
        car = self.car
        if car.weapon is None or car.cooldown > 0:
            return False
        to_player = player_car.pos - car.pos
        distance = to_player.length()
        if distance == 0:
            return False
        # angle_to() gives the turn from the car's nose to you, in degrees;
        # wrap it into -180..180 like the steering does.
        angle = (car.forward().angle_to(to_player) + 540) % 360 - 180
        if car.weapon == "gun":
            in_range = distance < settings.RIVAL_AIM_RANGE * settings.TILE_SIZE
            return in_range and abs(angle) < settings.RIVAL_AIM_ANGLE
        # Mines: you're behind when the angle is near 180 either way.
        in_range = distance < settings.RIVAL_MINE_RANGE * settings.TILE_SIZE
        return in_range and abs(angle) > 180 - settings.RIVAL_MINE_ANGLE

    def update_repair(self, dt):
        """When the rival's car breaks, flip a coin: half the time it's
        repaired after RIVAL_REPAIR_TIME seconds, otherwise it stays broken
        for the rest of the race. (Your car can't be repaired mid-race yet:
        that needs scrap and fuel, which come in a later step.)"""
        car = self.car
        if not car.broken:
            self.repair_left = None
            return
        if self.repair_left is None:  # it has only just broken: flip once
            if random.random() < settings.RIVAL_REPAIR_CHANCE:
                self.repair_left = settings.RIVAL_REPAIR_TIME
            else:
                self.repair_left = float("inf")  # never: infinity never counts down to 0
        self.repair_left -= dt
        if self.repair_left <= 0:
            car.repair()
            self.repair_left = None
