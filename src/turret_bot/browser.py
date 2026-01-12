"""Browser controller using Playwright."""

import asyncio
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from loguru import logger
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Error as PlaywrightError

from .constants import GRID_WIDTH, GRID_HEIGHT
from .models import BotAction, Action, TurretType, PrestigeUpgrade

load_dotenv()


class BrowserClosedError(Exception):
    """Raised when browser/page is closed unexpectedly."""
    pass


class BrowserController:
    """Controls browser for interacting with the game."""

    GAME_URL = "https://www.reddit.com/r/TurretDefense/comments/1pqlju7/turret_defense_reddit_game/"
    USER_DATA_DIR = Path.home() / ".turret_bot" / "browser_data"

    # Iframe bounding box (approximate, may need calibration)
    IFRAME_X = 560
    IFRAME_Y = 192
    IFRAME_WIDTH = 732
    IFRAME_HEIGHT = 512

    # Grid dimensions (from constants - 28x20 playable grid)
    # These are used for pixel coordinate calculations

    # Grid area within the iframe (as fraction of iframe dimensions)
    # The game grid typically has some padding/UI around it
    GRID_PADDING_LEFT = 0.05
    GRID_PADDING_TOP = 0.08
    GRID_PADDING_RIGHT = 0.05
    GRID_PADDING_BOTTOM = 0.12

    # Main menu button positions (as fraction of iframe dimensions)
    # Buttons are centered horizontally, stacked vertically
    # Calibrated from visual inspection of tick_000000.png
    MENU_BUTTONS = {
        "start_game": (0.50, 0.41),      # START GAME (large blue button)
        "how_to_play": (0.50, 0.50),     # HOW TO PLAY (text link)
        "research_lab": (0.50, 0.57),    # RESEARCH LAB
        "achievements": (0.50, 0.64),    # ACHIEVEMENTS
        "leaderboard": (0.50, 0.71),     # LEADERBOARD
    }

    # Game over screen button positions
    GAME_OVER_BUTTONS = {
        "continue": (0.50, 0.70),        # Continue/Collect button
        "retry": (0.50, 0.80),           # Retry button (if exists)
    }

    # Research lab UI positions
    RESEARCH_LAB = {
        "back": (0.10, 0.08),            # Back button (top left)
        "prestige_balance": (0.75, 0.08), # Prestige balance display
    }

    # Research lab upgrade grid positions (approximate)
    # These will need calibration from actual screenshots
    UPGRADE_GRID = {
        PrestigeUpgrade.PLASMA_MORTAR: (0.25, 0.30),
        PrestigeUpgrade.DAMAGE_1: (0.50, 0.30),
        PrestigeUpgrade.DAMAGE_2: (0.75, 0.30),
        PrestigeUpgrade.SLOW_1: (0.25, 0.50),
        PrestigeUpgrade.SLOW_2: (0.50, 0.50),
        PrestigeUpgrade.RANGE_1: (0.75, 0.50),
        PrestigeUpgrade.INCOME_1: (0.25, 0.70),
        PrestigeUpgrade.HEALTH_1: (0.50, 0.70),
    }

    def __init__(self):
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._headless: bool = False

    def is_alive(self) -> bool:
        """Check if the browser and page are still alive and usable.

        Returns:
            True if browser is ready to use, False otherwise.
        """
        if self._context is None or self._page is None:
            return False
        try:
            # Check if page is still connected
            return not self._page.is_closed()
        except Exception:
            return False

    def _ensure_alive(self) -> None:
        """Raise BrowserClosedError if browser is not alive."""
        if not self.is_alive():
            raise BrowserClosedError("Browser or page has been closed")

    async def start(self, headless: bool = False) -> None:
        """Start the browser and navigate to the game."""
        logger.info("Starting browser...")

        self._headless = headless
        self.USER_DATA_DIR.mkdir(parents=True, exist_ok=True)

        self._playwright = await async_playwright().start()

        # Launch browser (non-persistent for better stability)
        self._browser = await self._playwright.firefox.launch(
            headless=headless,
        )
        self._context = await self._browser.new_context(
            viewport={"width": 1920, "height": 1080},
        )
        self._page = await self._context.new_page()

        # Load Reddit cookies from environment
        await self._load_reddit_cookies()
        logger.info("Browser started")

    async def _load_reddit_cookies(self) -> None:
        """Load Reddit authentication cookies from environment variables."""
        cookies = []

        if session := os.getenv("REDDIT_SESSION"):
            cookies.append({
                "name": "reddit_session",
                "value": session,
                "domain": ".reddit.com",
                "path": "/",
            })

        if token := os.getenv("REDDIT_TOKEN_V2"):
            cookies.append({
                "name": "token_v2",
                "value": token,
                "domain": ".reddit.com",
                "path": "/",
            })

        if loid := os.getenv("REDDIT_LOID"):
            cookies.append({
                "name": "loid",
                "value": loid,
                "domain": ".reddit.com",
                "path": "/",
            })

        if cookies:
            await self._context.add_cookies(cookies)
            logger.info(f"Loaded {len(cookies)} Reddit cookies")
        else:
            logger.warning("No Reddit cookies found in environment")

    async def navigate_to_game(self) -> None:
        """Navigate to the game post."""
        self._ensure_alive()
        logger.info(f"Navigating to {self.GAME_URL}")
        await self._page.goto(self.GAME_URL, wait_until="domcontentloaded", timeout=60000)

        # Wait for the game iframe/webview to load
        await asyncio.sleep(3)
        logger.info("Navigation complete")

    async def screenshot(self, path: Optional[str] = None) -> bytes:
        """Take a screenshot of the game area.

        Raises:
            BrowserClosedError: If the browser/page has been closed.
        """
        self._ensure_alive()
        return await self._page.screenshot(path=path, full_page=False)

    async def restart(self) -> None:
        """Restart the browser after a crash. Closes existing resources and starts fresh."""
        logger.warning("Restarting browser...")

        # Clean up existing resources
        try:
            if self._context:
                await self._context.close()
        except Exception as e:
            logger.debug(f"Error closing context during restart: {e}")

        try:
            if self._playwright:
                await self._playwright.stop()
        except Exception as e:
            logger.debug(f"Error stopping playwright during restart: {e}")

        self._context = None
        self._page = None
        self._playwright = None

        # Wait a moment for cleanup
        await asyncio.sleep(1)

        # Start fresh
        await self.start(headless=self._headless)

    async def click(self, x: int, y: int) -> None:
        """Click at specific coordinates."""
        await self._page.mouse.click(x, y)

    async def click_element(self, selector: str) -> None:
        """Click an element by selector."""
        await self._page.click(selector)

    async def get_game_frame(self) -> Optional[Page]:
        """Get the game's iframe/webview if it exists."""
        # Devvit games typically run in an iframe
        frames = self._page.frames
        for frame in frames:
            if "devvit" in frame.url.lower() or "webview" in frame.url.lower():
                return frame
        return self._page

    async def execute_action(self, action: BotAction) -> None:
        """Execute a bot action in the game."""
        logger.debug(f"Executing action: {action}")

        game = await self.get_game_frame()

        if action.action == Action.PLACE_TURRET:
            # Click on grid cell, then select turret type
            await self._click_grid_cell(game, action.x, action.y)
            await self._select_turret(game, action.turret_type)

        elif action.action == Action.UPGRADE_TURRET:
            await self._click_grid_cell(game, action.x, action.y)
            await self._click_upgrade(game)

        elif action.action == Action.SELL_TURRET:
            await self._click_grid_cell(game, action.x, action.y)
            await self._click_sell(game)

        elif action.action == Action.SET_SPEED:
            await self._set_game_speed(game, action.speed)

        elif action.action in (Action.PAUSE, Action.RESUME):
            await self._toggle_pause(game)

        elif action.action == Action.START_GAME:
            await self.click_start_game()

        elif action.action == Action.COLLECT_PRESTIGE:
            await self.click_continue()

        elif action.action == Action.OPEN_RESEARCH_LAB:
            await self.click_research_lab()

        elif action.action == Action.BUY_UPGRADE:
            if action.upgrade:
                await self.click_upgrade(action.upgrade)

        elif action.action == Action.GO_BACK:
            await self.click_back()

        elif action.action == Action.RESTART_GAME:
            await self.click_start_game()

    async def _click_grid_cell(self, game: Page, x: int, y: int) -> None:
        """Click a specific grid cell. Maps grid coordinates to pixel coordinates."""
        if not (0 <= x < GRID_WIDTH and 0 <= y < GRID_HEIGHT):
            logger.warning(f"Grid coordinates out of bounds: ({x}, {y})")
            return

        # Calculate the usable grid area within the iframe
        grid_left = self.IFRAME_X + int(self.IFRAME_WIDTH * self.GRID_PADDING_LEFT)
        grid_top = self.IFRAME_Y + int(self.IFRAME_HEIGHT * self.GRID_PADDING_TOP)
        grid_pixel_width = int(self.IFRAME_WIDTH * (1 - self.GRID_PADDING_LEFT - self.GRID_PADDING_RIGHT))
        grid_pixel_height = int(self.IFRAME_HEIGHT * (1 - self.GRID_PADDING_TOP - self.GRID_PADDING_BOTTOM))

        # Calculate cell dimensions
        cell_width = grid_pixel_width / GRID_WIDTH
        cell_height = grid_pixel_height / GRID_HEIGHT

        # Calculate pixel position (center of cell)
        pixel_x = int(grid_left + (x + 0.5) * cell_width)
        pixel_y = int(grid_top + (y + 0.5) * cell_height)

        logger.debug(f"Clicking grid cell ({x}, {y}) at pixel ({pixel_x}, {pixel_y})")
        await self._page.mouse.click(pixel_x, pixel_y)

    def grid_to_pixel(self, x: int, y: int) -> tuple[int, int]:
        """Convert grid coordinates to pixel coordinates. Useful for calibration."""
        grid_left = self.IFRAME_X + int(self.IFRAME_WIDTH * self.GRID_PADDING_LEFT)
        grid_top = self.IFRAME_Y + int(self.IFRAME_HEIGHT * self.GRID_PADDING_TOP)
        grid_pixel_width = int(self.IFRAME_WIDTH * (1 - self.GRID_PADDING_LEFT - self.GRID_PADDING_RIGHT))
        grid_pixel_height = int(self.IFRAME_HEIGHT * (1 - self.GRID_PADDING_TOP - self.GRID_PADDING_BOTTOM))

        cell_width = grid_pixel_width / GRID_WIDTH
        cell_height = grid_pixel_height / GRID_HEIGHT

        pixel_x = int(grid_left + (x + 0.5) * cell_width)
        pixel_y = int(grid_top + (y + 0.5) * cell_height)
        return pixel_x, pixel_y

    async def _select_turret(self, game: Page, turret_type: TurretType) -> None:
        """Select a turret type from the popup menu after clicking a grid cell.

        The game shows a turret selection popup with turrets arranged horizontally.
        Turret order (left to right): CRYO, SCATTER, LASER, PLASMA, TEMPORAL, MOAT
        """
        await asyncio.sleep(0.3)  # Wait for popup to appear

        # Turret button positions in the popup (as offset from clicked cell)
        # The popup appears centered on the clicked cell with turrets in a row
        TURRET_POSITIONS = {
            TurretType.CRYO: -100,      # Leftmost
            TurretType.SCATTER: -60,
            TurretType.LASER: -20,
            TurretType.PLASMA: 20,
            TurretType.TEMPORAL: 60,
            TurretType.MOAT: 100,       # Rightmost
        }

        # Use text locator for more reliable selection
        turret_names = {
            TurretType.CRYO: "Cryo",
            TurretType.SCATTER: "Scatter",
            TurretType.LASER: "Laser",
            TurretType.PLASMA: "Plasma",
            TurretType.TEMPORAL: "Temporal",
            TurretType.MOAT: "Moat",
        }

        try:
            for frame in self._page.frames:
                if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                    try:
                        name = turret_names.get(turret_type, "Cryo")
                        await frame.locator(f"text={name}").first.click(force=True, timeout=3000)
                        logger.debug(f"Selected {turret_type.value} turret via locator")
                        return
                    except Exception as e:
                        logger.debug(f"Turret locator failed: {e}")

            # Fallback: click relative to last click position (popup should be there)
            logger.debug(f"Turret selection fallback for {turret_type.value}")
        except Exception as e:
            logger.warning(f"Failed to select turret {turret_type}: {e}")

    async def _click_upgrade(self, game: Page) -> None:
        """Click the upgrade button."""
        # TODO: Implement based on game UI analysis
        pass

    async def _click_sell(self, game: Page) -> None:
        """Click the sell button."""
        # TODO: Implement based on game UI analysis
        pass

    async def _set_game_speed(self, game: Page, speed: int) -> None:
        """Set game speed (0, 1, or 2)."""
        # TODO: Implement based on game UI analysis
        pass

    async def _toggle_pause(self, game: Page) -> None:
        """Toggle pause state."""
        # TODO: Implement based on game UI analysis
        pass

    # ==========================================================================
    # Menu Navigation Methods
    # ==========================================================================

    def _iframe_to_page_coords(self, iframe_x_frac: float, iframe_y_frac: float) -> tuple[int, int]:
        """Convert iframe-relative fractional coordinates to page pixel coordinates.

        Args:
            iframe_x_frac: X position as fraction of iframe width (0.0 to 1.0)
            iframe_y_frac: Y position as fraction of iframe height (0.0 to 1.0)

        Returns:
            Tuple of (page_x, page_y) in pixels
        """
        page_x = int(self.IFRAME_X + iframe_x_frac * self.IFRAME_WIDTH)
        page_y = int(self.IFRAME_Y + iframe_y_frac * self.IFRAME_HEIGHT)
        return page_x, page_y

    async def click_start_game(self) -> None:
        """Click START GAME / NEW GAME button from main menu using text locator."""
        try:
            # Find game iframe and click game start button
            # Handle different menu states: START GAME, NEW GAME, CONTINUE SAVED GAME
            button_texts = ["NEW GAME", "START GAME", "CONTINUE SAVED GAME"]

            for frame in self._page.frames:
                if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                    for text in button_texts:
                        try:
                            await frame.locator(f"text={text}").click(force=True, timeout=3000)
                            logger.info(f"Clicked '{text}' via locator")
                            await asyncio.sleep(0.5)
                            return
                        except Exception:
                            continue

            # Fallback to coordinate click
            x_frac, y_frac = self.MENU_BUTTONS["start_game"]
            x, y = self._iframe_to_page_coords(x_frac, y_frac)
            logger.info(f"Clicking START GAME at ({x}, {y}) (fallback)")
            await self._page.mouse.click(x, y)
            await asyncio.sleep(0.5)
        except Exception as e:
            logger.warning(f"Failed to click START GAME: {e}")

    async def click_research_lab(self) -> None:
        """Click RESEARCH LAB button from main menu using text locator."""
        try:
            for frame in self._page.frames:
                if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                    try:
                        await frame.locator("text=RESEARCH LAB").click(force=True, timeout=5000)
                        logger.info("Clicked RESEARCH LAB via locator")
                        await asyncio.sleep(0.5)
                        return
                    except Exception as e:
                        logger.debug(f"Locator click failed: {e}")

            # Fallback to coordinate click
            x_frac, y_frac = self.MENU_BUTTONS["research_lab"]
            x, y = self._iframe_to_page_coords(x_frac, y_frac)
            logger.info(f"Clicking RESEARCH LAB at ({x}, {y}) (fallback)")
            await self._page.mouse.click(x, y)
            await asyncio.sleep(0.5)
        except Exception as e:
            logger.warning(f"Failed to click RESEARCH LAB: {e}")

    async def click_continue(self) -> None:
        """Click continue/collect prestige button on game over screen."""
        # Try JavaScript click first - most reliable
        try:
            frame = await self.get_game_frame()
            if frame:
                # Try to find and click button with Play Again text using JS
                clicked = await frame.evaluate("""
                    () => {
                        const buttons = document.querySelectorAll('button, div[role="button"], [onclick]');
                        for (const btn of buttons) {
                            const text = btn.textContent || btn.innerText || '';
                            if (text.includes('Play Again') || text.includes('Continue')) {
                                btn.click();
                                return true;
                            }
                        }
                        // Also try any clickable elements
                        const clickables = document.querySelectorAll('[class*="button"], [class*="btn"]');
                        for (const el of clickables) {
                            const text = el.textContent || el.innerText || '';
                            if (text.includes('Play Again') || text.includes('Continue')) {
                                el.click();
                                return true;
                            }
                        }
                        return false;
                    }
                """)
                if clicked:
                    logger.info("Clicked Play Again button via JavaScript")
                    await asyncio.sleep(1.0)
                    return
        except Exception as e:
            logger.debug(f"JavaScript click failed: {e}")

        # Try locator-based click
        try:
            frame = await self.get_game_frame()
            if frame:
                for text in ["Play Again", "Continue"]:
                    try:
                        await frame.locator(f"text={text}").first.click(timeout=2000)
                        logger.info(f"Clicked '{text}' button via locator")
                        await asyncio.sleep(1.0)
                        return
                    except Exception:
                        continue
        except Exception as e:
            logger.debug(f"Locator click failed: {e}")

        # Fall back to coordinate-based click with multiple positions
        # Try different y positions to find the button
        for y_frac in [0.78, 0.80, 0.82, 0.75]:
            x_frac = 0.50
            x, y = self._iframe_to_page_coords(x_frac, y_frac)
            logger.info(f"Clicking CONTINUE at ({x}, {y}) [y_frac={y_frac}]")
            await self._page.mouse.click(x, y)
            await asyncio.sleep(0.3)

    async def click_back(self) -> None:
        """Click back/close button (e.g., in research lab)."""
        x_frac, y_frac = self.RESEARCH_LAB["back"]
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.info(f"Clicking BACK at ({x}, {y})")
        await self._page.mouse.click(x, y)
        await asyncio.sleep(0.5)

    async def click_upgrade(self, upgrade: PrestigeUpgrade) -> None:
        """Click a specific upgrade in research lab.

        Args:
            upgrade: The prestige upgrade to purchase
        """
        if upgrade not in self.UPGRADE_GRID:
            logger.warning(f"Unknown upgrade position for {upgrade}")
            return

        x_frac, y_frac = self.UPGRADE_GRID[upgrade]
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.info(f"Clicking upgrade {upgrade.value} at ({x}, {y})")
        await self._page.mouse.click(x, y)
        await asyncio.sleep(0.3)

        # Some upgrades may require a confirmation click
        # Click again slightly lower to hit a "Buy" button if present
        await asyncio.sleep(0.2)
        await self._page.mouse.click(x, y + 30)
        await asyncio.sleep(0.3)

    async def click_how_to_play(self) -> None:
        """Click HOW TO PLAY button from main menu."""
        x_frac, y_frac = self.MENU_BUTTONS["how_to_play"]
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.info(f"Clicking HOW TO PLAY at ({x}, {y})")
        await self._page.mouse.click(x, y)
        await asyncio.sleep(0.5)

    async def click_achievements(self) -> None:
        """Click ACHIEVEMENTS button from main menu."""
        x_frac, y_frac = self.MENU_BUTTONS["achievements"]
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.info(f"Clicking ACHIEVEMENTS at ({x}, {y})")
        await self._page.mouse.click(x, y)
        await asyncio.sleep(0.5)

    async def click_leaderboard(self) -> None:
        """Click LEADERBOARD button from main menu."""
        x_frac, y_frac = self.MENU_BUTTONS["leaderboard"]
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.info(f"Clicking LEADERBOARD at ({x}, {y})")
        await self._page.mouse.click(x, y)
        await asyncio.sleep(0.5)

    async def click_at_iframe_position(self, x_frac: float, y_frac: float) -> None:
        """Click at a specific position within the iframe.

        Useful for calibration and debugging.

        Args:
            x_frac: X position as fraction of iframe width (0.0 to 1.0)
            y_frac: Y position as fraction of iframe height (0.0 to 1.0)
        """
        x, y = self._iframe_to_page_coords(x_frac, y_frac)
        logger.debug(f"Clicking at iframe position ({x_frac:.2f}, {y_frac:.2f}) = page ({x}, {y})")
        await self._page.mouse.click(x, y)

    async def is_logged_in(self) -> bool:
        """Check if user is logged into Reddit."""
        # Look for login button or user menu
        try:
            await self._page.wait_for_selector('[data-testid="user-drawer-button"]', timeout=5000)
            return True
        except:
            return False

    async def wait_for_login(self) -> None:
        """Wait for user to manually log in."""
        logger.info("Please log in to Reddit in the browser window...")
        while not await self.is_logged_in():
            await asyncio.sleep(2)
        logger.info("Login detected!")

    async def close(self) -> None:
        """Close browser and cleanup safely."""
        try:
            if self._context:
                await self._context.close()
        except Exception as e:
            logger.debug(f"Error closing context: {e}")

        try:
            if self._browser:
                await self._browser.close()
        except Exception as e:
            logger.debug(f"Error closing browser: {e}")

        try:
            if self._playwright:
                await self._playwright.stop()
        except Exception as e:
            logger.debug(f"Error stopping playwright: {e}")

        self._browser = None
        self._context = None
        self._page = None
        self._playwright = None
        logger.info("Browser closed")
