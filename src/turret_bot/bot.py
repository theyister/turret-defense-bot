"""Main bot runner with full game lifecycle and prestige system."""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from .browser import BrowserController, BrowserClosedError
from .models import GameState, GameScreen, PrestigeUpgrade
from .parser import GameStateParser
from .stats import (
    RunStats,
    SessionStats,
    UPGRADE_COSTS,
    get_next_affordable_upgrade,
)
from .strategy import StrategyEngine


class TurretBot:
    """Main bot class that coordinates all components with full game lifecycle.

    Handles:
    - Game state detection across different screens
    - Prestige collection and spending
    - Multi-run session management
    - Statistics tracking
    """

    # Configuration
    STATS_FILE = Path.home() / ".turret_bot" / "session_stats.json"
    SCREENSHOT_DIR = Path.home() / ".turret_bot" / "screenshots"

    # Timing constants
    SCREEN_TRANSITION_DELAY = 2.0  # Seconds to wait after screen transitions
    MENU_CLICK_DELAY = 1.0        # Seconds between menu clicks

    def __init__(
        self,
        tick_rate: float = 1.0,
        headless: bool = False,
        auto_prestige: bool = True,
        max_runs: Optional[int] = None,
    ):
        """Initialize the bot.

        Args:
            tick_rate: Seconds between game state checks during gameplay
            headless: Run browser in headless mode
            auto_prestige: Automatically spend prestige on upgrades
            max_runs: Maximum number of runs before stopping (None = unlimited)
        """
        self.tick_rate = tick_rate
        self.headless = headless
        self.auto_prestige = auto_prestige
        self.max_runs = max_runs

        # Components
        self.browser = BrowserController()
        self.parser = GameStateParser()
        self.strategy = StrategyEngine()

        # State
        self._running = False
        self._current_run: Optional[RunStats] = None
        self.stats = SessionStats()

        # Ensure directories exist
        self.SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    async def start(self) -> None:
        """Start the bot and navigate to game."""
        logger.info("Starting TurretBot...")

        # Load existing stats
        self.stats = SessionStats.load(self.STATS_FILE)
        logger.info(f"Loaded stats: {self.stats.get_run_count()} previous runs")

        # Start browser
        await self.browser.start(headless=self.headless)

        # Navigate to game
        await self.browser.navigate_to_game()

        # Wait for page to load
        logger.info("Waiting for page to load...")
        await asyncio.sleep(5)

        # Click through initial loading screen
        await self._click_play_now()

        logger.info("Bot ready!")

    async def _click_play_now(self) -> None:
        """Click the initial 'Play Now' button to enter the game."""
        page = self.browser._page

        try:
            frames = page.frames
            game_frame = None
            for frame in frames:
                if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                    game_frame = frame
                    logger.info(f"Found game frame: {frame.url[:100]}")
                    break

            if game_frame:
                await game_frame.locator("text=Play Now").click(force=True, timeout=15000)
                logger.info("Clicked PLAY NOW")
                await asyncio.sleep(self.SCREEN_TRANSITION_DELAY)
            else:
                logger.warning("No game iframe found - may already be in game")

        except Exception as e:
            logger.warning(f"Could not click Play Now: {e}")

    async def run(self) -> None:
        """Main bot loop with full game lifecycle and automatic browser recovery."""
        self._running = True
        tick = 0
        consecutive_errors = 0
        max_consecutive_errors = 5

        logger.info("Starting main loop with prestige system...")

        while self._running:
            try:
                # Take screenshot
                screenshot = await self.browser.screenshot()

                # Reset error counter on success
                consecutive_errors = 0

                # Save periodic screenshots for debugging
                if tick % 30 == 0:
                    path = self.SCREENSHOT_DIR / f"tick_{tick:06d}.png"
                    with open(path, "wb") as f:
                        f.write(screenshot)

                # Parse game state
                state = self.parser.parse(screenshot)

                # Handle different screens
                if state.current_screen == GameScreen.GAME_OVER:
                    await self._handle_game_over(state)

                elif state.current_screen == GameScreen.MAIN_MENU:
                    await self._handle_main_menu(state)

                elif state.current_screen == GameScreen.RESEARCH_LAB:
                    await self._handle_research_lab(state)

                elif state.current_screen == GameScreen.PLAYING:
                    await self._handle_playing(state)

                else:
                    # Unknown screen - try to detect and recover
                    logger.debug(f"Unknown screen state, attempting recovery...")
                    await self._attempt_recovery()

                tick += 1
                await asyncio.sleep(self.tick_rate)

                # Check if we've hit max runs
                if self.max_runs and self.stats.get_run_count() >= self.max_runs:
                    logger.info(f"Reached max runs ({self.max_runs}), stopping")
                    break

            except KeyboardInterrupt:
                logger.info("Interrupted by user")
                break

            except BrowserClosedError as e:
                logger.error(f"Browser closed unexpectedly: {e}")
                await self._recover_browser()
                # Reset tick to re-initialize game state
                tick = 0

            except Exception as e:
                error_msg = str(e).lower()
                # Check if this is a browser/page closed error from playwright
                if "closed" in error_msg or "target" in error_msg or "context" in error_msg:
                    logger.error(f"Browser appears to have crashed: {e}")
                    await self._recover_browser()
                    tick = 0
                else:
                    consecutive_errors += 1
                    logger.error(f"Error in main loop ({consecutive_errors}/{max_consecutive_errors}): {e}")

                    if consecutive_errors >= max_consecutive_errors:
                        logger.warning(f"Too many consecutive errors, attempting browser restart...")
                        await self._recover_browser()
                        consecutive_errors = 0
                        tick = 0
                    else:
                        await asyncio.sleep(self.tick_rate)

        # Save stats on exit
        self.stats.save(self.STATS_FILE)
        logger.info(self.stats.get_summary())

    async def _recover_browser(self) -> None:
        """Recover from a browser crash by restarting and navigating back to game."""
        logger.info("Attempting to recover browser...")

        # Save current run state if in progress
        if self._current_run:
            self._current_run.end_time = datetime.now()
            self.stats.add_run(self._current_run)
            self.stats.save(self.STATS_FILE)
            self._current_run = None
            logger.info("Saved interrupted run stats")

        try:
            # Restart browser
            await self.browser.restart()

            # Navigate back to game
            await self.browser.navigate_to_game()

            # Wait for page to load
            logger.info("Waiting for page to reload...")
            await asyncio.sleep(5)

            # Click through initial loading screen
            await self._click_play_now()

            logger.info("Browser recovered successfully!")

        except Exception as e:
            logger.error(f"Failed to recover browser: {e}")
            # Wait longer before retry
            await asyncio.sleep(10)

    async def _handle_game_over(self, state: GameState) -> None:
        """Handle game over - collect prestige and prepare for next run.

        Args:
            state: Current game state with game over info
        """
        # Complete the current run if we have one
        if self._current_run:
            self._current_run.complete(
                waves=state.wave,
                score=state.score,
                prestige=state.earned_prestige,
            )
            self.stats.add_run(self._current_run)
            self.stats.save(self.STATS_FILE)

            logger.info(
                f"Run {self._current_run.run_number} complete: "
                f"Wave {state.wave}, Score {state.score:,}, "
                f"Prestige earned: {state.earned_prestige}"
            )
            self._current_run = None

        # Click to collect prestige / continue
        logger.info("Clicking CONTINUE to collect prestige...")
        await self.browser.click_continue()
        await asyncio.sleep(self.SCREEN_TRANSITION_DELAY)

    async def _handle_main_menu(self, state: GameState) -> None:
        """Handle main menu - check prestige and start new game.

        Args:
            state: Current game state (on main menu)
        """
        # Check if we should visit research lab to spend prestige
        if self.auto_prestige and self._should_buy_upgrades():
            logger.info("Have prestige to spend, opening Research Lab...")
            await self.browser.click_research_lab()
            await asyncio.sleep(self.SCREEN_TRANSITION_DELAY)
            return

        # Start a new game
        await self._start_new_run()

    async def _handle_research_lab(self, state: GameState) -> None:
        """Handle research lab - buy upgrades with priorities.

        Args:
            state: Current game state (in research lab)
        """
        # Update our prestige balance from parsed state
        if state.prestige_points > 0:
            self.stats.current_prestige = state.prestige_points

        # Get next upgrade to buy
        upgrade = get_next_affordable_upgrade(
            self.stats.current_prestige,
            self.stats.purchased_upgrades,
        )

        if upgrade:
            cost = UPGRADE_COSTS.get(upgrade, 0)
            logger.info(f"Buying upgrade: {upgrade.value} for {cost} prestige")
            await self.browser.click_upgrade(upgrade)
            self.stats.record_upgrade_purchase(upgrade, cost)
            self.stats.save(self.STATS_FILE)
            await asyncio.sleep(self.MENU_CLICK_DELAY)
        else:
            # No more affordable upgrades, exit lab
            logger.info("No affordable upgrades, exiting Research Lab...")
            await self.browser.click_back()
            await asyncio.sleep(self.SCREEN_TRANSITION_DELAY)

    async def _handle_playing(self, state: GameState) -> None:
        """Handle active gameplay - execute strategy.

        Args:
            state: Current game state during gameplay
        """
        # Update run stats
        if self._current_run:
            if state.money > self._current_run.max_money:
                self._current_run.max_money = state.money

        # Log current state periodically
        logger.debug(
            f"Wave: {state.wave}, Money: {state.money}, "
            f"Health: {state.health}, Score: {state.score}"
        )

        # Get action from strategy
        action = self.strategy.decide(state)

        # Execute action
        if action:
            logger.info(f"Executing: {action.action.value}")
            await self.browser.execute_action(action)

            # Track turret placements/upgrades
            if self._current_run:
                if action.action.value == "place_turret":
                    self._current_run.turrets_placed += 1
                elif action.action.value == "upgrade_turret":
                    self._current_run.turrets_upgraded += 1

    async def _start_new_run(self) -> None:
        """Start a new game run."""
        run_number = self.stats.get_run_count() + 1
        self._current_run = RunStats(
            run_number=run_number,
            start_time=datetime.now(),
        )

        logger.info(f"Starting run #{run_number}")
        await self.browser.click_start_game()
        await asyncio.sleep(self.SCREEN_TRANSITION_DELAY)

    def _should_buy_upgrades(self) -> bool:
        """Check if we should visit the research lab.

        Returns:
            True if we have prestige and upgrades available to buy
        """
        if not self.auto_prestige:
            return False

        if self.stats.current_prestige <= 0:
            return False

        # Check if there's an affordable upgrade
        upgrade = get_next_affordable_upgrade(
            self.stats.current_prestige,
            self.stats.purchased_upgrades,
        )

        return upgrade is not None

    async def _attempt_recovery(self) -> None:
        """Attempt to recover from unknown screen state."""
        # Try clicking at common button locations
        # This is a fallback when screen detection fails

        # Try clicking center of screen (dismiss popups)
        await self.browser.click_at_iframe_position(0.5, 0.5)
        await asyncio.sleep(1.0)

    async def stop(self) -> None:
        """Stop the bot and save stats."""
        self._running = False

        # Complete current run if in progress
        if self._current_run:
            self._current_run.end_time = datetime.now()
            self.stats.add_run(self._current_run)

        # Save final stats
        self.stats.save(self.STATS_FILE)
        logger.info(self.stats.get_summary())

        await self.browser.close()
        logger.info("Bot stopped")

    async def calibrate(self) -> None:
        """Run calibration mode to set up parser."""
        logger.info("Starting calibration mode...")

        await self.browser.start(headless=self.headless)
        await self.browser.navigate_to_game()

        logger.info("Waiting for page to load...")
        await asyncio.sleep(5)

        page = self.browser._page
        await page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(2)

        # Save pre-click screenshot
        pre_click_path = self.SCREENSHOT_DIR / "pre_click.png"
        await page.screenshot(path=str(pre_click_path))
        logger.info(f"Pre-click screenshot saved to {pre_click_path}")

        # Click through to game
        await self._click_play_now()
        await asyncio.sleep(3)

        # Take menu screenshot
        menu_path = self.SCREENSHOT_DIR / "menu.png"
        await page.screenshot(path=str(menu_path))
        logger.info(f"Menu screenshot saved to {menu_path}")

        # Click start game
        await self.browser.click_start_game()
        await asyncio.sleep(5)

        # Take gameplay screenshot
        screenshot_path = self.SCREENSHOT_DIR / "calibration.png"
        screenshot = await self.browser.screenshot(str(screenshot_path))

        # Run calibration
        info = self.parser.calibrate(screenshot)
        logger.info(f"Calibration info: {info}")

        logger.info(f"Screenshots saved to {self.SCREENSHOT_DIR}")
        await self.browser.close()


async def main():
    """Entry point."""
    import sys

    # Parse command line arguments
    if len(sys.argv) > 1:
        if sys.argv[1] == "calibrate":
            bot = TurretBot(tick_rate=0.5, headless=False)
            await bot.calibrate()
            return

        if sys.argv[1] == "--help":
            print("Usage: python -m turret_bot.bot [calibrate]")
            print("")
            print("Options:")
            print("  calibrate    Run calibration mode to set up UI regions")
            print("")
            print("Environment variables:")
            print("  REDDIT_SESSION    Reddit session cookie")
            print("  REDDIT_TOKEN_V2   Reddit token cookie")
            print("  REDDIT_LOID       Reddit LOID cookie")
            return

    # Default: run the bot
    bot = TurretBot(
        tick_rate=0.5,
        headless=False,
        auto_prestige=True,
        max_runs=None,  # Run indefinitely
    )

    try:
        await bot.start()
        await bot.run()
    finally:
        await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
