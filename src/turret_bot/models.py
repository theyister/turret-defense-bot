"""Data models for game state representation."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel


class TurretType(str, Enum):
    """Types of turrets available in the game."""
    EMPTY = "empty"
    CRYO = "cryo"
    SCATTER = "scatter"
    LASER = "laser"
    PLASMA = "plasma"
    TEMPORAL = "temporal"
    MOAT = "moat"
    UNKNOWN = "unknown"


class GameScreen(str, Enum):
    """Current screen/state of the game."""
    MAIN_MENU = "main_menu"
    PLAYING = "playing"
    GAME_OVER = "game_over"
    RESEARCH_LAB = "research_lab"
    HOW_TO_PLAY = "how_to_play"
    ACHIEVEMENTS = "achievements"
    LEADERBOARD = "leaderboard"
    UNKNOWN = "unknown"


class PrestigeUpgrade(str, Enum):
    """Prestige upgrades available in the Research Lab."""
    # Unlocks
    PLASMA_MORTAR = "plasma_mortar"  # Unlocks plasma turret

    # Damage upgrades
    DAMAGE_1 = "damage_1"
    DAMAGE_2 = "damage_2"
    DAMAGE_3 = "damage_3"

    # Slow/utility upgrades
    SLOW_1 = "slow_1"
    SLOW_2 = "slow_2"
    SLOW_3 = "slow_3"

    # Range upgrades
    RANGE_1 = "range_1"
    RANGE_2 = "range_2"

    # Economy upgrades
    INCOME_1 = "income_1"
    INCOME_2 = "income_2"

    # Health upgrades
    HEALTH_1 = "health_1"
    HEALTH_2 = "health_2"


class CellState(BaseModel):
    """State of a single grid cell."""
    x: int
    y: int
    turret: Optional[TurretType] = None
    turret_level: int = 0
    has_enemy: bool = False
    is_core: bool = False
    is_path: bool = True  # Can enemies walk here?


class GameState(BaseModel):
    """Complete game state at a point in time."""
    # Screen state
    current_screen: GameScreen = GameScreen.UNKNOWN

    # Resources
    money: int = 0
    prestige_points: int = 0

    # Progress
    wave: int = 1
    health: int = 100
    score: int = 0

    # Prestige earned this run (shown on game over screen)
    earned_prestige: int = 0

    # Grid state (2D array of cells)
    grid_width: int = 0
    grid_height: int = 0
    cells: list[list[CellState]] = []

    # Game status
    is_paused: bool = False
    game_speed: int = 1  # 0x, 1x, 2x
    is_game_over: bool = False

    # Core position
    core_x: int = 0
    core_y: int = 0


class Action(str, Enum):
    """Actions the bot can take."""
    # Gameplay actions
    PLACE_TURRET = "place_turret"
    UPGRADE_TURRET = "upgrade_turret"
    SELL_TURRET = "sell_turret"
    SET_SPEED = "set_speed"
    PAUSE = "pause"
    RESUME = "resume"
    START_WAVE = "start_wave"

    # Menu navigation actions
    START_GAME = "start_game"
    COLLECT_PRESTIGE = "collect_prestige"
    OPEN_RESEARCH_LAB = "open_research_lab"
    BUY_UPGRADE = "buy_upgrade"
    CLOSE_MENU = "close_menu"
    RESTART_GAME = "restart_game"
    GO_BACK = "go_back"


class BotAction(BaseModel):
    """A single action for the bot to execute."""
    action: Action
    x: Optional[int] = None
    y: Optional[int] = None
    turret_type: Optional[TurretType] = None
    speed: Optional[int] = None
    upgrade: Optional[PrestigeUpgrade] = None
