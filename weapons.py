# weapons.py
# Weapons for the race (Step 12): mystery crates, the front gun and mines.
#
# Every bullet and mine is a small OBJECT kept in a list in the RaceScene.
# Each frame the scene moves them, checks what they touch, and removes the
# ones that are used up. Almost every moving thing in games works this way.
#
# A car carries ONE weapon at a time (car.weapon, car.ammo). Driving over
# a crate gives a random weapon and REPLACES the one you had. Shift uses it.

import random

import pygame

import settings


class Crate:
    """A mystery box on the track. Nobody knows if it holds a gun or mines."""

    def __init__(self, centre):
        size = settings.CRATE_SIZE
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = centre
        self.taken = False

    def touches(self, car):
        return not self.taken and car.rect.colliderect(self.rect)

    def open_for(self, car):
        """Give the car a random weapon, replacing whatever it had."""
        self.taken = True
        # random.choice picks one item from the list, each equally likely.
        car.weapon = random.choice(["gun", "mine"])
        car.ammo = settings.GUN_AMMO if car.weapon == "gun" else settings.MINE_AMMO
        car.cooldown = 0.0

    def draw(self, screen, camera):
        if self.taken:
            return
        box = camera.to_screen(self.rect)
        pygame.draw.rect(screen, settings.CRATE, box)
        pygame.draw.rect(screen, settings.BACKGROUND, box, width=2)
        pygame.draw.line(screen, settings.BACKGROUND, box.topleft, box.bottomright, 2)
        pygame.draw.line(screen, settings.BACKGROUND, box.topright, box.bottomleft, 2)


class Bullet:
    def __init__(self, car):
        # Leave from the car's nose, flying the way the car points. Adding
        # the car's own velocity means a fast car can't outrun its bullets.
        self.owner = car
        self.pos = car.pos + car.forward() * (settings.CAR_LENGTH / 2 + 4)
        self.previous = pygame.Vector2(self.pos)  # where it was last frame
        self.velocity = car.forward() * settings.BULLET_SPEED + car.velocity
        self.life = settings.BULLET_LIFE

    def update(self, dt):
        self.previous = pygame.Vector2(self.pos)
        self.pos += self.velocity * dt
        self.life -= dt

    def closest_point_to(self, point):
        """The point on this frame's flight path (previous -> pos) nearest to 'point'.

        A bullet moves 15-65 pixels per frame, so it could jump right over a
        car between two frames ("tunnelling"). Checking the whole path it
        travelled this frame, not just where it landed, means it can't.
        """
        path = self.pos - self.previous
        length_squared = path.length_squared()
        if length_squared == 0:
            return pygame.Vector2(self.pos)
        # How far along the path (0 = start, 1 = end) the nearest point is.
        share = (point - self.previous).dot(path) / length_squared
        share = max(0.0, min(1.0, share))
        return self.previous + path * share

    def hit_wall(self, walls):
        # A 1-pixel rect at the bullet: does it touch any barrier?
        # collidelist() returns the index of the first hit, or -1.
        spot = pygame.Rect(round(self.pos.x), round(self.pos.y), 1, 1)
        return spot.collidelist(walls) != -1

    def hits(self, car):
        """Bullets never hit the car that fired them."""
        if car is self.owner:
            return False
        return self.closest_point_to(car.pos).distance_to(car.pos) < settings.CAR_CRASH_RADIUS

    def draw(self, screen, camera):
        spot = camera.to_screen(pygame.Rect(round(self.pos.x), round(self.pos.y), 0, 0)).topleft
        pygame.draw.circle(screen, settings.BULLET, spot, 3)


class Mine:
    def __init__(self, car):
        # Dropped just behind the car's tail, and it stays there all race.
        self.owner = car
        self.pos = car.pos - car.forward() * (settings.CAR_LENGTH / 2 + settings.MINE_RADIUS + 4)
        self.age = 0.0

    def update(self, dt):
        self.age += dt

    def hits(self, car):
        """Your own mine can't hit you until it's MINE_SAFE_TIME old, so
        you're clear of it; after that it hits anyone, you included."""
        if car is self.owner and self.age < settings.MINE_SAFE_TIME:
            return False
        reach = settings.CAR_CRASH_RADIUS + settings.MINE_RADIUS
        return self.pos.distance_to(car.pos) < reach

    def draw(self, screen, camera):
        spot = camera.to_screen(pygame.Rect(round(self.pos.x), round(self.pos.y), 0, 0)).topleft
        pygame.draw.circle(screen, settings.MINE, spot, settings.MINE_RADIUS)
        if int(self.age * 3) % 2 == 0:  # the light blinks 3 times a second
            pygame.draw.circle(screen, settings.MINE_LIGHT, spot, 3)


def use_weapon(car, bullets, mines):
    """Fire the car's weapon if it has one and it's ready. Returns True if fired.

    A gun adds a Bullet, mines add a Mine. When the ammo runs out, the car
    has no weapon until it finds another crate.
    """
    if car.weapon is None or car.cooldown > 0:
        return False
    if car.weapon == "gun":
        bullets.append(Bullet(car))
        car.cooldown = settings.GUN_COOLDOWN
    else:
        mines.append(Mine(car))
        car.cooldown = settings.MINE_COOLDOWN
    car.ammo -= 1
    if car.ammo == 0:
        car.weapon = None
    return True


def gun_hit(car):
    """What a bullet does to a car. Returns True if it broke the car."""
    return car.take_hit(settings.GUN_HIT_POINTS, settings.GUN_SLOW_FACTOR, settings.GUN_SLOW_TIME)


def mine_hit(car):
    """What a mine does to a car: a spin-out and a big slow-down."""
    return car.take_hit(settings.MINE_HIT_POINTS, settings.MINE_SLOW_FACTOR,
                        settings.MINE_SLOW_TIME, settings.MINE_SPIN_TIME)
