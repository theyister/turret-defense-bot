"""Shared pytest fixtures for TurretBot tests."""

import numpy as np
import pytest
from io import BytesIO
from PIL import Image
from unittest.mock import AsyncMock, MagicMock, patch

from turret_bot.models import (
    Action,
    BotAction,
    CellState,
    GameState,
    TurretType,
)


# =============================================================================
# Image/Screenshot Fixtures
# =============================================================================


@pytest.fixture
def empty_image_bytes() -> bytes:
    """Create a minimal valid PNG image (1x1 black pixel)."""
    img = Image.new("RGB", (1, 1), color=(0, 0, 0))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def game_screenshot_bytes() -> bytes:
    """Create a fake 1920x1080 game screenshot."""
    img = Image.new("RGB", (1920, 1080), color=(50, 50, 50))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def color_cell_image():
    """Factory fixture to create cell images with specific colors."""
    def _create(color: tuple[int, int, int], size: tuple[int, int] = (40, 40)) -> np.ndarray:
        return np.full((*size, 3), color, dtype=np.uint8)
    return _create


@pytest.fixture
def cryo_cell(color_cell_image) -> np.ndarray:
    """Blue cell for CRYO turret detection."""
    return color_cell_image((120, 175, 225))


@pytest.fixture
def scatter_cell(color_cell_image) -> np.ndarray:
    """Yellow cell for SCATTER turret detection."""
    return color_cell_image((225, 200, 50))


@pytest.fixture
def laser_cell(color_cell_image) -> np.ndarray:
    """Red cell for LASER turret detection."""
    return color_cell_image((225, 75, 75))


@pytest.fixture
def plasma_cell(color_cell_image) -> np.ndarray:
    """Purple cell for PLASMA turret detection."""
    return color_cell_image((175, 75, 225))


@pytest.fixture
def temporal_cell(color_cell_image) -> np.ndarray:
    """Cyan cell for TEMPORAL turret detection."""
    return color_cell_image((75, 175, 225))


@pytest.fixture
def moat_cell(color_cell_image) -> np.ndarray:
    """Orange cell for MOAT turret detection."""
    return color_cell_image((225, 125, 25))


@pytest.fixture
def empty_cell(color_cell_image) -> np.ndarray:
    """Green cell (no turret)."""
    return color_cell_image((0, 255, 0))


@pytest.fixture
def enemy_cell() -> np.ndarray:
    """Cell with enemy (gray pixels)."""
    cell = np.full((40, 40, 3), (0, 255, 0), dtype=np.uint8)
    # Add 20% gray pixels for enemy
    cell[:8, :, :] = (100, 100, 100)
    return cell


@pytest.fixture
def empty_numpy_array() -> np.ndarray:
    """Empty numpy array for edge case testing."""
    return np.array([])


# =============================================================================
# GameState Fixtures
# =============================================================================


@pytest.fixture
def empty_game_state() -> GameState:
    """Default GameState with all defaults."""
    return GameState()


@pytest.fixture
def game_state_factory():
    """Factory to create GameState with custom values."""
    def _create(
        money: int = 100,
        wave: int = 1,
        health: int = 100,
        score: int = 0,
        prestige_points: int = 0,
        grid_width: int = 20,
        grid_height: int = 15,
        cells: list[list[CellState]] | None = None,
        is_paused: bool = False,
        is_game_over: bool = False,
        game_speed: int = 1,
        core_x: int = 10,
        core_y: int = 7,
    ) -> GameState:
        if cells is None:
            cells = [
                [CellState(x=x, y=y) for x in range(grid_width)]
                for y in range(grid_height)
            ]
        return GameState(
            money=money,
            wave=wave,
            health=health,
            score=score,
            prestige_points=prestige_points,
            grid_width=grid_width,
            grid_height=grid_height,
            cells=cells,
            is_paused=is_paused,
            is_game_over=is_game_over,
            game_speed=game_speed,
            core_x=core_x,
            core_y=core_y,
        )
    return _create


@pytest.fixture
def early_game_state(game_state_factory) -> GameState:
    """Wave 5 with some money, full health."""
    return game_state_factory(wave=5, money=200, health=100)


@pytest.fixture
def mid_game_state(game_state_factory) -> GameState:
    """Wave 50 with more resources."""
    return game_state_factory(wave=50, money=500, health=80)


@pytest.fixture
def late_game_state(game_state_factory) -> GameState:
    """Wave 150 with lots of resources."""
    return game_state_factory(wave=150, money=1000, health=60)


@pytest.fixture
def paused_game_state(game_state_factory) -> GameState:
    """Paused game."""
    return game_state_factory(is_paused=True)


@pytest.fixture
def game_over_state(game_state_factory) -> GameState:
    """Game over state."""
    return game_state_factory(health=0, is_game_over=True)


@pytest.fixture
def game_with_turrets(game_state_factory) -> GameState:
    """Game state with some turrets placed."""
    state = game_state_factory(wave=10, money=300)
    # Place some turrets
    state.cells[5][5].turret = TurretType.CRYO
    state.cells[5][5].turret_level = 1
    state.cells[5][6].turret = TurretType.SCATTER
    state.cells[5][6].turret_level = 1
    state.cells[6][5].turret = TurretType.LASER
    state.cells[6][5].turret_level = 2
    return state


@pytest.fixture
def game_with_maze(game_state_factory) -> GameState:
    """Game state with >10 turrets (maze built)."""
    state = game_state_factory(wave=10, money=500)
    # Place 12 turrets in a pattern
    turret_positions = [
        (4, 4), (4, 5), (4, 6), (4, 7),
        (5, 4), (5, 7),
        (6, 4), (6, 7),
        (7, 4), (7, 5), (7, 6), (7, 7),
    ]
    for x, y in turret_positions:
        state.cells[y][x].turret = TurretType.SCATTER
        state.cells[y][x].turret_level = 1
    return state


# =============================================================================
# CellState Fixtures
# =============================================================================


@pytest.fixture
def cell_factory():
    """Factory to create CellState objects."""
    def _create(
        x: int = 0,
        y: int = 0,
        turret: TurretType | None = None,
        turret_level: int = 0,
        has_enemy: bool = False,
        is_core: bool = False,
        is_path: bool = True,
    ) -> CellState:
        return CellState(
            x=x,
            y=y,
            turret=turret,
            turret_level=turret_level,
            has_enemy=has_enemy,
            is_core=is_core,
            is_path=is_path,
        )
    return _create


@pytest.fixture
def empty_cell_state(cell_factory) -> CellState:
    """Empty path cell."""
    return cell_factory()


@pytest.fixture
def turret_cell_state(cell_factory) -> CellState:
    """Cell with a turret."""
    return cell_factory(turret=TurretType.CRYO, turret_level=1)


@pytest.fixture
def core_cell_state(cell_factory) -> CellState:
    """Core cell."""
    return cell_factory(x=10, y=7, is_core=True, is_path=False)


@pytest.fixture
def enemy_cell_state(cell_factory) -> CellState:
    """Cell with enemy present."""
    return cell_factory(has_enemy=True)


# =============================================================================
# BotAction Fixtures
# =============================================================================


@pytest.fixture
def action_factory():
    """Factory to create BotAction objects."""
    def _create(
        action: Action,
        x: int | None = None,
        y: int | None = None,
        turret_type: TurretType | None = None,
        speed: int | None = None,
    ) -> BotAction:
        return BotAction(
            action=action,
            x=x,
            y=y,
            turret_type=turret_type,
            speed=speed,
        )
    return _create


@pytest.fixture
def place_turret_action(action_factory) -> BotAction:
    """Action to place a CRYO turret at (5, 5)."""
    return action_factory(
        action=Action.PLACE_TURRET,
        x=5,
        y=5,
        turret_type=TurretType.CRYO,
    )


@pytest.fixture
def upgrade_action(action_factory) -> BotAction:
    """Action to upgrade turret at (5, 5)."""
    return action_factory(action=Action.UPGRADE_TURRET, x=5, y=5)


@pytest.fixture
def sell_action(action_factory) -> BotAction:
    """Action to sell turret at (5, 5)."""
    return action_factory(action=Action.SELL_TURRET, x=5, y=5)


@pytest.fixture
def speed_action(action_factory) -> BotAction:
    """Action to set game speed to 2."""
    return action_factory(action=Action.SET_SPEED, speed=2)


@pytest.fixture
def pause_action(action_factory) -> BotAction:
    """Action to pause the game."""
    return action_factory(action=Action.PAUSE)


@pytest.fixture
def resume_action(action_factory) -> BotAction:
    """Action to resume the game."""
    return action_factory(action=Action.RESUME)


# =============================================================================
# Mock Fixtures for Browser/Playwright
# =============================================================================


@pytest.fixture
def mock_page():
    """Mock Playwright page object."""
    page = AsyncMock()
    page.screenshot = AsyncMock(return_value=b"fake_screenshot_bytes")
    page.click = AsyncMock()
    page.goto = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    page.query_selector = AsyncMock(return_value=MagicMock())
    page.frames = []
    return page


@pytest.fixture
def mock_context():
    """Mock Playwright browser context."""
    context = AsyncMock()
    context.add_cookies = AsyncMock()
    context.pages = []
    context.new_page = AsyncMock()
    context.close = AsyncMock()
    return context


@pytest.fixture
def mock_browser():
    """Mock Playwright browser."""
    browser = AsyncMock()
    browser.close = AsyncMock()
    return browser


@pytest.fixture
def mock_playwright(mock_browser, mock_context, mock_page):
    """Mock Playwright instance with full chain."""
    mock_context.pages = [mock_page]
    mock_context.new_page = AsyncMock(return_value=mock_page)

    playwright = MagicMock()
    playwright.firefox = MagicMock()
    playwright.firefox.launch_persistent_context = AsyncMock(return_value=mock_context)
    playwright.stop = AsyncMock()

    return playwright


@pytest.fixture
def mock_async_playwright(mock_playwright):
    """Mock async_playwright context manager."""
    async def _start():
        return mock_playwright

    cm = AsyncMock()
    cm.start = _start
    cm.__aenter__ = AsyncMock(return_value=mock_playwright)
    cm.__aexit__ = AsyncMock()

    return cm


# =============================================================================
# Environment Variable Fixtures
# =============================================================================


@pytest.fixture
def mock_env_with_cookies(monkeypatch):
    """Set up environment with Reddit cookies."""
    monkeypatch.setenv("REDDIT_SESSION", "fake_session_value")
    monkeypatch.setenv("REDDIT_TOKEN_V2", "fake_token_value")
    monkeypatch.setenv("REDDIT_LOID", "fake_loid_value")


@pytest.fixture
def mock_env_no_cookies(monkeypatch):
    """Ensure no Reddit cookies in environment."""
    monkeypatch.delenv("REDDIT_SESSION", raising=False)
    monkeypatch.delenv("REDDIT_TOKEN_V2", raising=False)
    monkeypatch.delenv("REDDIT_LOID", raising=False)


# =============================================================================
# Parser Fixtures
# =============================================================================


@pytest.fixture
def parser():
    """Fresh GameStateParser instance."""
    from turret_bot.parser import GameStateParser
    return GameStateParser()


# =============================================================================
# Strategy Fixtures
# =============================================================================


@pytest.fixture
def strategy():
    """Fresh StrategyEngine instance."""
    from turret_bot.strategy import StrategyEngine
    return StrategyEngine()


# =============================================================================
# Pytest Configuration
# =============================================================================


def pytest_configure(config):
    """Configure custom markers."""
    config.addinivalue_line("markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')")
    config.addinivalue_line("markers", "e2e: marks tests as end-to-end (require browser)")
    config.addinivalue_line("markers", "integration: marks tests as integration tests")
