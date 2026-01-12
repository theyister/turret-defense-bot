"""Serpentine maze template - manually mapped from user screenshot.

Grid: 28 columns x 20 rows (playable area)
Battlefield: 30 x 22 (full area including borders)
Core: (14, 10)
Pattern: Horizontal walls with alternating gaps creating serpentine path

Legend for visual grid:
    . = empty (path)
    T = turret (generic)
    C = core position
    S = scatter (orange/red)
    P = plasma (purple/magenta)
    R = cryo (blue)
    L = laser (red beam)
    M = moat (orange fire)
    E = temporal (cyan)

Coordinate system: (0,0) is top-left, x increases right, y increases down.
"""

from ..constants import GRID_WIDTH, GRID_HEIGHT, CORE_X, CORE_Y
from ..maze import TowerPlacement
from ..models import TurretType

# Visual grid representation for verification (28 cols x 20 rows)
# Each character represents one cell
# Mapped from screenshot IMG_6032.png
# Pattern: Serpentine maze with horizontal walls, alternating gaps
#
# Legend: T=turret, .=empty path, C=core
# Gap width: ~3 cells on alternating sides
# Wall thickness: 2 rows per wall section
#
VISUAL_GRID = """
TTTTTTTTTTTTTTTTTTTTTTTTT...
TTTTTTTTTTTTTTTTTTTTTTTTT...
.T.T.T.T.T.T.T.T.T.T.T.T.T.T
...TTTTTTTTTTTTTTTTTTTTTTTTT
...TTTTTTTTTTTTTTTTTTTTTTTTT
T.T.T.T.T.T.T.T.T.T.T.T.T.T.
TTTTTTTTTTTTTTTTTTTTTTTTT...
TTTTTTTTTTTTTTTTTTTTTTTTT...
.T.T.T.T.T.T.T.T.T.T.T.T.T.T
...TTTTTTTTTTT.TTTTTTTTTTTTT
...TTTTTTTTTT.C.TTTTTTTTTTTT
.T.T.T.T.T.T.T.T.T.T.T.T.T.T
TTTTTTTTTTTTTTTTTTTTTTTTT...
TTTTTTTTTTTTTTTTTTTTTTTTT...
T.T.T.T.T.T.T.T.T.T.T.T.T.T.
...TTTTTTTTTTTTTTTTTTTTTTTTT
...TTTTTTTTTTTTTTTTTTTTTTTTT
.T.T.T.T.T.T.T.T.T.T.T.T.T.T
TTTTTTTTTTTTTTTTTTTTTTTTT...
TTTTTTTTTTTTTTTTTTTTTTTTT...
""".strip()


def parse_visual_grid(grid_str: str) -> list[tuple[int, int]]:
    """Parse visual grid string into tower coordinates.

    Args:
        grid_str: Multi-line string representing the grid.

    Returns:
        List of (x, y) coordinates where turrets should be placed.
    """
    positions = []
    lines = grid_str.strip().split('\n')

    for y, line in enumerate(lines):
        for x, char in enumerate(line):
            if char not in '.C':  # Anything except empty or core is a turret
                positions.append((x, y))

    return positions


def get_serpentine_placements(
    grid_width: int = GRID_WIDTH,
    grid_height: int = GRID_HEIGHT,
    core_x: int = CORE_X,
    core_y: int = CORE_Y,
) -> list[TowerPlacement]:
    """Get tower placements for the serpentine maze template.

    This template creates a serpentine/zigzag path that forces enemies
    to traverse the full grid width multiple times.

    Args:
        grid_width: Width of the game grid (default 28).
        grid_height: Height of the game grid (default 20).
        core_x: X coordinate of core (default 14).
        core_y: Y coordinate of core (default 10).

    Returns:
        Ordered list of TowerPlacement objects.
    """
    positions = parse_visual_grid(VISUAL_GRID)

    # Filter out any positions that would be on the core
    core_pos = (core_x, core_y)
    positions = [p for p in positions if p != core_pos]

    # Assign tower types based on position
    placements = []

    for priority, (x, y) in enumerate(positions):
        # Determine tower type based on position
        distance_to_core = ((x - core_x) ** 2 + (y - core_y) ** 2) ** 0.5

        if distance_to_core <= 4:
            # Near core: use slow towers
            tower_type = TurretType.TEMPORAL if priority % 2 == 0 else TurretType.CRYO
        elif y in (0, 1, 2, 17, 18, 19):
            # Edge walls: use damage towers
            tower_type = TurretType.SCATTER if priority % 2 == 0 else TurretType.PLASMA
        elif y in (4, 5, 7, 8, 9, 10, 11, 12, 14, 15):
            # Main walls: mix of types
            if priority % 4 == 0:
                tower_type = TurretType.PLASMA
            elif priority % 4 == 1:
                tower_type = TurretType.SCATTER
            elif priority % 4 == 2:
                tower_type = TurretType.CRYO
            else:
                tower_type = TurretType.LASER
        else:
            # Corridor turrets: slow and damage
            tower_type = TurretType.MOAT if priority % 3 == 0 else TurretType.SCATTER

        placements.append(TowerPlacement(
            x=x,
            y=y,
            tower_type=tower_type,
            priority=priority,
        ))

    return placements


# Pre-computed placement count for verification
EXPECTED_TURRET_COUNT = len(parse_visual_grid(VISUAL_GRID))
