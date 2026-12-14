# car.py
# A top-down arcade car. Unlike the player (who moves exactly where the keys
# say), a car has:
#   - an ANGLE: which way it points (0 = right, 90 = down, in degrees)
#   - a VELOCITY: where it's actually going, which is NOT always where it points
# The gap between the two is what makes sliding and drifting possible.

import math

import pygame

import settings


def fade(value, rate, dt):
    """Shrink 'value' towards 0 at 'rate' per second, the same at any frame rate.

    Multiplying by a fixed number each frame (say 0.9) would fade faster at
    120 FPS than at 60 FPS. math.exp(-rate * dt) gives the same fade per
    SECOND no matter how many frames that second is split into.
    """
    return value * math.exp(-rate * dt)


def car_picture(body_colour, front_colour):
    """The car drawn once, pointing right (angle 0). Each frame we rotate a
    copy. SRCALPHA keeps the corners see-through when rotated."""
    image = pygame.Surface((settings.CAR_LENGTH, settings.CAR_WIDTH), pygame.SRCALPHA)
    image.fill(body_colour)
    front = pygame.Rect(settings.CAR_LENGTH - 9, 0, 9, settings.CAR_WIDTH)
    pygame.draw.rect(image, front_colour, front)
    return image


class Car:
    def __init__(self, start_centre, start_angle, body_colour=None, front_colour=None):
        self.pos = pygame.Vector2(start_centre)  # centre of the car, world coordinates
        self.angle = start_angle                 # degrees
        self.velocity = pygame.Vector2(0, 0)     # pixels per second
        # How far the "steering wheel" is turned: -1 (full left) to 1 (full
        # right). Keys are on/off, so instead of jumping to full lock we
        # move this towards the key's value a little each frame.
        self.steering = 0.0
        self.rect = pygame.Rect(0, 0, settings.CAR_HITBOX, settings.CAR_HITBOX)
        self.rect.center = (round(self.pos.x), round(self.pos.y))

        # Multiplies the top speed. 1 = normal. The rival's rubber band
        # changes it (rival.py); the player's car always keeps 1.
        self.speed_factor = 1.0

        # --- Damage (Step 12). There is no health bar: hits SLOW the car
        # for a while, and enough hits close together BREAK it.
        self.slow_factor = 1.0       # top speed share while slowed (0.75 = 25% slower)
        self.slow_left = 0.0         # seconds until the slow-down wears off
        self.spin_left = 0.0         # seconds of spinning out (mine hits); no control meanwhile
        self.hit_streak = 0          # hits close together; at HITS_TO_BREAK the car breaks
        self.time_since_hit = 999.0  # seconds since the last weapon hit
        self.broken = False          # broken = half top speed until repaired

        # --- The weapon it carries (Step 12): None, "gun" or "mine".
        # One at a time; a new crate replaces it.
        self.weapon = None
        self.ammo = 0
        self.cooldown = 0.0          # seconds until the weapon can be used again

        # Every car has the same handling (settings.CAR_...); only the
        # colour differs. Later, car models will have their own settings.
        self.image = car_picture(body_colour or settings.CAR_BODY,
                                 front_colour or settings.CAR_FRONT)

    # ---------------- damage ----------------

    def slow_down(self, factor, seconds):
        """Slow the car: top speed times 'factor' for 'seconds'.

        If it's already slowed, keep whichever slow-down is stronger and
        whichever lasts longer, so a small hit can't cancel a big one.
        """
        if self.slow_left > 0:
            self.slow_factor = min(self.slow_factor, factor)
        else:
            self.slow_factor = factor
        self.slow_left = max(self.slow_left, seconds)

    def bump(self, impact):
        """A barrier or another car, at 'impact' speed. Hard bumps slow the
        car for a moment; light ones do nothing. Bumps never break a car."""
        if impact >= settings.BUMP_SLOW_MIN_IMPACT:
            self.slow_down(settings.BUMP_SLOW_FACTOR, settings.BUMP_SLOW_TIME)

    def take_hit(self, points, slow_factor, slow_time, spin_time=0.0):
        """A weapon hit. 'points' count towards breaking the car (gun 1, mine 2).

        Hits only add up while they come close together: if the last hit
        was more than HIT_STREAK_GAP seconds ago, the count starts again.
        Returns True if this hit broke the car.
        """
        if self.time_since_hit > settings.HIT_STREAK_GAP:
            self.hit_streak = 0
        self.hit_streak += points
        self.time_since_hit = 0.0
        self.slow_down(slow_factor, slow_time)
        self.spin_left = max(self.spin_left, spin_time)
        if self.hit_streak >= settings.HITS_TO_BREAK and not self.broken:
            self.broken = True
            self.hit_streak = 0
            return True
        return False

    def repair(self):
        self.broken = False

    def update_timers(self, dt):
        """Count down the slow-down, spin and weapon cooldown."""
        self.slow_left = max(0.0, self.slow_left - dt)
        if self.slow_left == 0:
            self.slow_factor = 1.0
        self.spin_left = max(0.0, self.spin_left - dt)
        self.cooldown = max(0.0, self.cooldown - dt)
        self.time_since_hit += dt

    def top_speed(self, terrain):
        """The fastest the car may go right now: road or grass, rubber band,
        slow-downs, and half speed when broken all multiply together."""
        top = settings.CAR_MAX_SPEED * terrain * self.speed_factor * self.slow_factor
        if self.broken:
            top *= settings.BROKEN_SPEED_FACTOR
        return top

    # ---------------- directions ----------------

    def forward(self):
        """A length-1 vector pointing where the car faces.

        Vector2(1, 0) points right; rotate() turns it by the car's angle.
        (This is the same as (cos(angle), sin(angle)).)
        """
        return pygame.Vector2(1, 0).rotate(self.angle)

    def right(self):
        """A length-1 vector pointing out of the car's right side."""
        return pygame.Vector2(1, 0).rotate(self.angle + 90)

    def forward_speed(self):
        """How fast the car moves the way it faces (negative = reversing).

        The DOT PRODUCT of the velocity with a length-1 direction gives how
        much of the velocity goes in that direction.
        """
        return self.velocity.dot(self.forward())

    def sideways_speed(self):
        """How fast the car slides sideways. Big = drifting."""
        return self.velocity.dot(self.right())

    # ---------------- driving ----------------

    def update(self, dt, throttle, brake, steer, handbrake, area):
        """Drive for dt seconds.

        throttle, brake, handbrake: True/False.  steer: the keys, -1 (left), 0, or 1 (right).
        area: the track, for barriers and tile speeds.
        Returns how hard the car hit a barrier this frame (0 = no hit).
        """
        self.update_timers(dt)
        if self.spin_left > 0:
            # Spinning out (hit by a mine): the driver has no control, and
            # the car whirls round. Grip then fights the sideways slide,
            # which scrubs off speed.
            throttle = brake = handbrake = False
            steer = 0
            self.angle = (self.angle + settings.SPIN_RATE * dt) % 360

        speed = self.forward_speed()

        # --- 1. Steering.
        # (a) Ease the steering wheel towards the key's value (-1, 0 or 1),
        # by at most CAR_STEER_RESPONSE per second. A quick tap then only
        # turns the wheel a little, which makes small corrections possible.
        step = settings.CAR_STEER_RESPONSE * dt
        if self.steering < steer:
            self.steering = min(steer, self.steering + step)
        elif self.steering > steer:
            self.steering = max(steer, self.steering - step)
        # (b) Weaker at low speed (a parked car can't spin)...
        steer_strength = min(1, abs(speed) / settings.CAR_FULL_STEER_SPEED)
        # (c) ...and calmer at high speed: full turn rate when slow, down to
        # CAR_HIGH_SPEED_STEER of it at top speed.
        speed_share = min(1, abs(speed) / settings.CAR_MAX_SPEED)
        steer_strength *= 1 - (1 - settings.CAR_HIGH_SPEED_STEER) * speed_share
        # (d) Reversed when going backwards, like a real car.
        direction = 1 if speed >= 0 else -1
        turn = settings.CAR_TURN_RATE * self.steering * steer_strength * direction * dt
        if handbrake:
            turn *= settings.CAR_HANDBRAKE_STEER
        self.angle = (self.angle + turn) % 360

        # --- 2. Split the velocity into forward and sideways parts, using
        # the NEW facing direction. Turning doesn't change the velocity, so
        # after a turn some of it is now "sideways": the car starts to slide.
        forward, right = self.forward(), self.right()
        forward_part = self.velocity.dot(forward)
        sideways_part = self.velocity.dot(right)

        # The speed limit right now (lower on grass, when slowed or broken).
        terrain = area.speed_at(self.pos)          # 1 on road, 0.25 on grass
        top = self.top_speed(terrain)

        # --- 3. Throttle, brake and reverse act along the forward direction.
        # The throttle can't push past the limit; extra speed bleeds off in step 6.
        if throttle and forward_part < top:
            forward_part = min(top, forward_part + settings.CAR_ACCELERATION * dt)
        if brake:
            if forward_part > 5:
                # Moving forwards: brake, but never past a standstill.
                forward_part = max(0, forward_part - settings.CAR_BRAKE * dt)
            else:
                forward_part -= settings.CAR_REVERSE_ACCELERATION * dt

        # --- 4. Friction. Rolling resistance always; more on grass; more
        # with the handbrake on.
        drag = settings.CAR_DRAG
        if terrain < 1:
            drag += settings.OFFROAD_DRAG
        if handbrake:
            drag += settings.CAR_HANDBRAKE_DRAG
        forward_part = fade(forward_part, drag, dt)

        # --- 5. GRIP: tyres fight sideways sliding. Normally they cancel it
        # quickly; with the handbrake they barely do, so the car DRIFTS.
        grip = settings.CAR_HANDBRAKE_GRIP if handbrake else settings.CAR_GRIP
        sideways_part = fade(sideways_part, grip, dt)

        # --- 6. Speed limit. Above it (driving onto grass, just hit, just
        # broken), bleed off the extra speed over a moment instead of
        # cutting it instantly, which would feel like hitting a wall.
        if forward_part > top:
            forward_part = top + fade(forward_part - top, settings.OFFROAD_SLOWDOWN, dt)
        forward_part = max(-settings.CAR_REVERSE_MAX_SPEED, forward_part)

        # Put the two parts back together.
        self.velocity = forward * forward_part + right * sideways_part

        # --- 7. Move, bouncing off barriers.
        return self.move(dt, area.walls)

    def move(self, dt, walls):
        """Move by velocity * dt, one axis at a time (like the player), but
        BOUNCE off barriers instead of just stopping. Returns the impact speed."""
        impact = 0

        self.pos.x += self.velocity.x * dt
        self.rect.centerx = round(self.pos.x)
        for wall in walls:
            if self.rect.colliderect(wall):
                if self.velocity.x > 0:
                    self.rect.right = wall.left
                else:
                    self.rect.left = wall.right
                self.pos.x = self.rect.centerx
                impact = max(impact, abs(self.velocity.x))
                self.velocity.x = -self.velocity.x * settings.CAR_BOUNCE

        self.pos.y += self.velocity.y * dt
        self.rect.centery = round(self.pos.y)
        for wall in walls:
            if self.rect.colliderect(wall):
                if self.velocity.y > 0:
                    self.rect.bottom = wall.top
                else:
                    self.rect.top = wall.bottom
                self.pos.y = self.rect.centery
                impact = max(impact, abs(self.velocity.y))
                self.velocity.y = -self.velocity.y * settings.CAR_BOUNCE

        return impact

    def sync_rect(self):
        """Put the collision box back on the car after pos changed."""
        self.rect.center = (round(self.pos.x), round(self.pos.y))

    def rear_wheels(self):
        """World positions of the two rear wheels (where skid marks appear)."""
        back = self.pos - self.forward() * (settings.CAR_LENGTH / 2 - 4)
        side = self.right() * (settings.CAR_WIDTH / 2 - 3)
        return back + side, back - side

    # ---------------- drawing ----------------

    def draw(self, screen, camera):
        # pygame.transform.rotate turns ANTI-clockwise for positive angles,
        # but our angles turn clockwise on screen (y grows downward), so we
        # rotate by -angle. A rotated image is bigger than the original, so we
        # re-centre it on the car's position.
        rotated = pygame.transform.rotate(self.image, -self.angle)
        centre = camera.to_screen(pygame.Rect(round(self.pos.x), round(self.pos.y), 0, 0)).topleft
        screen.blit(rotated, rotated.get_rect(center=centre))


# ---------------- car-to-car crashes ----------------

def bump_cars(a, b):
    """If cars a and b overlap, push them apart and bounce them off each other.

    For this test each car counts as a CIRCLE: two circles touch when the
    distance between their centres is less than the two radii added up.
    That is much simpler than testing two rotated rectangles.
    Returns the crash speed (how fast they were closing in), 0 for no crash.
    """
    offset = b.pos - a.pos
    distance = offset.length()
    touching = 2 * settings.CAR_CRASH_RADIUS
    if distance >= touching or distance == 0:
        return 0

    # 'normal' is the length-1 direction from a to b: the line of the crash.
    normal = offset / distance

    # 1. Push them apart so they no longer overlap, half each.
    overlap = touching - distance
    a.pos -= normal * overlap / 2
    b.pos += normal * overlap / 2
    a.sync_rect()
    b.sync_rect()

    # 2. Closing speed: how fast they move towards each other along the
    # crash line. If it's 0 or less they're already moving apart: no bounce.
    closing = (a.velocity - b.velocity).dot(normal)
    if closing <= 0:
        return 0

    # 3. Bounce: take that closing speed away and send some of it back the
    # other way (CAR_BOUNCE, the same as for barriers), half to each car.
    change = closing * (1 + settings.CAR_BOUNCE)
    a.velocity -= normal * change / 2
    b.velocity += normal * change / 2
    return closing
