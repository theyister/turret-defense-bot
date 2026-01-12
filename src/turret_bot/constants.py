"""Game constants for TurretDefense bot.

This module is the single source of truth for game dimensions and other
fixed values. All other modules should import from here rather than
hardcoding these values.
"""

# =============================================================================
# Grid Dimensions
# =============================================================================

# Playable grid dimensions (where turrets can be placed)
GRID_WIDTH = 28
GRID_HEIGHT = 20

# Full battlefield dimensions (including border/UI elements)
BATTLEFIELD_WIDTH = 30
BATTLEFIELD_HEIGHT = 22

# Core position (center of playable grid)
CORE_X = GRID_WIDTH // 2  # 14
CORE_Y = GRID_HEIGHT // 2  # 10

# =============================================================================
# Game Phases (wave numbers)
# =============================================================================

EARLY_GAME_END = 30
MID_GAME_END = 100

# =============================================================================
# Tower Constants
# =============================================================================

TOWER_RANGE = 2  # Range for path exposure calculation
CHOKEPOINT_THRESHOLD = 4  # Minimum exposure for chokepoint classification
NEAR_CORE_DISTANCE = 5  # Distance threshold for "near core"
