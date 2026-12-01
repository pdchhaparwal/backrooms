"""Level 0 layouts, generated on the server from a seed.

`generate(seed)` always returns the same layout for the same seed, so a run can be
replayed (`/play/?seed=N`) and a saved run says which layout it was played on.

The layout is a grid of tiles: '#' wall, '.' open, 'E' the exit door (a wall tile
with a door on it). Every open tile is reachable from the start: partitions get
doorways punched through until the flood fill from the start reaches every room.
The exit is set in a wall next to one of the tiles furthest from the start.
"""

import random
from collections import deque
from dataclasses import dataclass

WIDTH = HEIGHT = 32
MAX_SEED = 2**31 - 1

WALL, OPEN, EXIT = "#", ".", "E"
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))
ANGLES = {(1, 0): 0.0, (0, 1): 1.5708, (-1, 0): 3.1416, (0, -1): -1.5708}


@dataclass
class Level:
    seed: int
    rows: list  # list[str], HEIGHT strings of WIDTH characters
    start: tuple  # (x, y) tile
    start_angle: float  # radians, 0 = facing +x
    entity: tuple  # (x, y) tile where the entity starts
    exit: tuple  # (x, y) of the exit door: a wall tile next to an open tile

    @property
    def width(self):
        return len(self.rows[0])

    @property
    def height(self):
        return len(self.rows)

    def is_open(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height and self.rows[y][x] == OPEN

    def as_dict(self):
        """What the game page receives (rendered with json_script)."""
        return {
            "seed": self.seed,
            "rows": self.rows,
            "start": {"x": self.start[0] + 0.5, "y": self.start[1] + 0.5, "a": self.start_angle},
            "entity": {"x": self.entity[0] + 0.5, "y": self.entity[1] + 0.5},
            "exit": {"x": self.exit[0] + 0.5, "y": self.exit[1] + 0.5},
        }


def new_seed():
    return random.SystemRandom().randint(1, MAX_SEED)


def generate(seed, width=WIDTH, height=HEIGHT):
    rng = random.Random(seed)
    wall = [[x in (0, width - 1) or y in (0, height - 1) for x in range(width)] for y in range(height)]

    # Long partition walls broken by doorways, like the office partitions of Level 0.
    for x in _lines(rng, width):
        for y in _runs(rng, height):
            wall[y][x] = True
    for y in _lines(rng, height):
        for x in _runs(rng, width):
            wall[y][x] = True

    # Pillars and stubs scattered through the rooms.
    for _ in range(rng.randint(8, 16)):
        px, py = rng.randint(2, width - 4), rng.randint(2, height - 4)
        size = rng.choice((1, 1, 2))
        for dy in range(size):
            for dx in range(size):
                wall[py + dy][px + dx] = True

    # Start somewhere away from the outer wall, with a little room to look around.
    sx, sy = rng.randint(3, width - 4), rng.randint(3, height - 4)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            wall[sy + dy][sx + dx] = False

    # Partitions can seal rooms off. Punch doorways until the start reaches every room,
    # then wall off whatever is still unreachable (in practice nothing).
    dist = distances(wall, (sx, sy))
    for _ in range(width * height):
        doors = _doorway_candidates(wall, dist)
        if not doors:
            break
        dx, dy = rng.choice(doors)
        wall[dy][dx] = False
        dist = distances(wall, (sx, sy))
    for y in range(height):
        for x in range(width):
            if (x, y) not in dist:
                wall[y][x] = True

    angle = _open_direction(wall, sx, sy)
    entity = _entity_start(rng, dist)
    ex, ey = _exit_door(rng, wall, dist)
    rows = ["".join(WALL if wall[y][x] else OPEN for x in range(width)) for y in range(height)]
    rows[ey] = rows[ey][:ex] + EXIT + rows[ey][ex + 1 :]
    return Level(seed=seed, rows=rows, start=(sx, sy), start_angle=angle, entity=entity, exit=(ex, ey))


def distances(wall, origin):
    """Steps from `origin` to every open tile it can reach (4-way moves). `wall[y][x]` is truthy for walls."""
    dist = {origin: 0}
    queue = deque([origin])
    while queue:
        x, y = queue.popleft()
        for dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if (nx, ny) not in dist and 0 <= ny < len(wall) and 0 <= nx < len(wall[0]) and not wall[ny][nx]:
                dist[(nx, ny)] = dist[(x, y)] + 1
                queue.append((nx, ny))
    return dist


def _doorway_candidates(wall, reached):
    """Inner wall tiles with a reached tile on one side and an unreached open tile opposite."""
    h, w = len(wall), len(wall[0])
    found = []
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if not wall[y][x]:
                continue
            for (ax, ay), (bx, by) in (((x - 1, y), (x + 1, y)), ((x, y - 1), (x, y + 1))):
                a, b = (ax, ay) in reached, (bx, by) in reached
                if a != b and not wall[ay][ax] and not wall[by][bx]:
                    found.append((x, y))
                    break
    return found


def _lines(rng, size):
    """Positions of the partition lines along one axis, 4-8 tiles apart."""
    pos = rng.randint(3, 6)
    while pos < size - 3:
        yield pos
        pos += rng.randint(4, 8)


def _runs(rng, size):
    """Tiles along a partition line that get a wall: runs of wall with doorways between."""
    pos = 1 + rng.randint(0, 3)
    while pos < size - 1:
        for p in range(pos, min(size - 1, pos + rng.randint(2, 7))):
            yield p
            pos = p + 1
        pos += rng.randint(1, 3)  # doorway


def _open_direction(wall, x, y):
    """Face down the longest open corridor from the start."""

    def reach(d):
        n, cx, cy = 0, x + d[0], y + d[1]
        while not wall[cy][cx]:
            n, cx, cy = n + 1, cx + d[0], cy + d[1]
        return n

    return ANGLES[max(DIRS, key=reach)]


def _exit_door(rng, wall, dist):
    """A wall tile beside one of the open tiles furthest (in steps) from the start."""
    far = max(dist.values())
    doors = sorted(
        (x + dx, y + dy)
        for (x, y), d in dist.items()
        if d >= far * 0.8
        for dx, dy in DIRS
        if wall[y + dy][x + dx]
    )
    return rng.choice(doors)


def _entity_start(rng, dist):
    """A tile a fair walk from the start: not on top of the player, not lost at the far end."""
    near = sorted(t for t, d in dist.items() if 7 <= d <= 12)
    if near:
        return rng.choice(near)
    return max(sorted(dist), key=dist.get)  # tiny map: as far away as possible
