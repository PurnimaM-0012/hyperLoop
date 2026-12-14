# utilities.py
# Utilities (Step 13): single-use tools found in the town, such as the
# Prison's mirror shard, bedsheet rope and EMP.
#
# The rules (design doc):
#   - Picking one up makes it YOURS for good (it's saved in Progress), and
#     every new loop starts with it in your bag, if there's room.
#   - Using it (C) spends it, but only for THIS loop: when the loop resets
#     it comes back, because time rewinds.
#   - If you use it in the loop where you clear the level, it's gone for good.
#
# A Utility goes in the same bag as machine parts, so it has the same
# bag-item details: kind, persistent, colour, name, draw_at().

import pygame

import settings


class Utility:
    ON_GROUND = "on_ground"
    CARRIED = "carried"
    USED = "used"

    kind = "utility"
    persistent = True  # survives a loop reset in the bag

    def __init__(self, utility_id, utility_type, name, colour, position, area):
        self.id = utility_id      # unique, e.g. "prison:mirror"; what Progress remembers
        self.type = utility_type  # "mirror", "rope" or "emp": what it does
        self.name = name
        self.colour = colour
        self.home = position      # top-left of where it lies (world coordinates)
        self.home_area = area
        self.rect = pygame.Rect(0, 0, settings.UTILITY_SIZE, settings.UTILITY_SIZE)
        self.reset()

    def reset(self):
        """Back on the ground where it was found."""
        self.state = Utility.ON_GROUND
        self.area = self.home_area
        self.rect.topleft = self.home
        self.just_dropped = False

    def drop_at(self, centre, area):
        self.state = Utility.ON_GROUND
        self.area = area
        self.rect.center = centre
        self.just_dropped = True

    def draw(self, screen, camera):
        if self.state == Utility.ON_GROUND:
            self.draw_at(screen, camera.to_screen(self.rect).center)

    def draw_at(self, screen, centre):
        # A diamond, so utilities never look like parts (which are squares).
        x, y = centre
        r = settings.UTILITY_SIZE // 2 + 1
        points = [(x, y - r), (x + r, y), (x, y + r), (x - r, y)]
        pygame.draw.polygon(screen, self.colour, points)
        pygame.draw.polygon(screen, settings.TEXT, points, width=1)
