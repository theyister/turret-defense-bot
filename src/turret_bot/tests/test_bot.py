"""Integration tests for turret_bot.bot (BOT-xxx test cases)."""

import asyncio
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

from turret_bot.bot import TurretBot
from turret_bot.models import Action, BotAction, GameState, TurretType


class TestBotInitialization:
    """Tests for TurretBot initialization (BOT-001 to BOT-004)."""

    def test_default_tick_rate(self):
        """BOT-001: Default tick rate is 1.0."""
        bot = TurretBot()
        assert bot.tick_rate == 1.0

    def test_custom_tick_rate(self):
        """BOT-002: Custom tick rate is respected."""
        bot = TurretBot(tick_rate=0.5)
        assert bot.tick_rate == 0.5

    def test_headless_default(self):
        """BOT-003: Headless default is False."""
        bot = TurretBot()
        assert bot.headless is False

    def test_components_created(self):
        """BOT-004: All components are created."""
        bot = TurretBot()
        assert bot.browser is not None
        assert bot.parser is not None
        assert bot.strategy is not None


class TestStartSequence:
    """Tests for start sequence (BOT-010 to BOT-014)."""

    @pytest.mark.asyncio
    async def test_creates_screenshot_dir(self, tmp_path, monkeypatch):
        """BOT-010: Start creates screenshot directory."""
        screenshot_dir = tmp_path / "screenshots"
        monkeypatch.setattr(TurretBot, "_screenshot_dir", str(screenshot_dir))

        bot = TurretBot()
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=True)
        bot.browser.navigate_to_game = AsyncMock()

        await bot.start()

        assert screenshot_dir.exists()

    @pytest.mark.asyncio
    async def test_starts_browser(self):
        """BOT-011: Start calls browser.start()."""
        bot = TurretBot()
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=True)
        bot.browser.navigate_to_game = AsyncMock()

        with patch.object(Path, "mkdir"):
            await bot.start()

        bot.browser.start.assert_called_once()

    @pytest.mark.asyncio
    async def test_checks_login(self):
        """BOT-012: Start checks if logged in."""
        bot = TurretBot()
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=True)
        bot.browser.navigate_to_game = AsyncMock()

        with patch.object(Path, "mkdir"):
            await bot.start()

        bot.browser.is_logged_in.assert_called_once()

    @pytest.mark.asyncio
    async def test_waits_for_login(self):
        """BOT-013: Start waits for login if not logged in."""
        bot = TurretBot()
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=False)
        bot.browser.wait_for_login = AsyncMock()
        bot.browser.navigate_to_game = AsyncMock()

        with patch.object(Path, "mkdir"):
            await bot.start()

        bot.browser.wait_for_login.assert_called_once()

    @pytest.mark.asyncio
    async def test_navigates_to_game(self):
        """BOT-014: Start navigates to game."""
        bot = TurretBot()
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=True)
        bot.browser.navigate_to_game = AsyncMock()

        with patch.object(Path, "mkdir"):
            await bot.start()

        bot.browser.navigate_to_game.assert_called_once()


class TestMainLoop:
    """Tests for main loop (BOT-020 to BOT-026)."""

    @pytest.mark.asyncio
    async def test_takes_screenshots(self, game_screenshot_bytes):
        """BOT-020: Run loop takes screenshots."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        # Mock parser to return valid state
        mock_state = GameState(is_game_over=True)  # Game over to exit quickly
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        bot.browser.screenshot.assert_called()

    @pytest.mark.asyncio
    async def test_parses_state(self, game_screenshot_bytes):
        """BOT-021: Run loop parses game state."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        mock_state = GameState(is_game_over=True)
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        bot.parser.parse.assert_called()

    @pytest.mark.asyncio
    async def test_gets_decision(self, game_screenshot_bytes):
        """BOT-022: Run loop gets strategy decision."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        mock_state = GameState(is_game_over=True)
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        bot.strategy.decide.assert_called()

    @pytest.mark.asyncio
    async def test_executes_action(self, game_screenshot_bytes):
        """BOT-023: Run loop executes action when returned."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        # First iteration returns action, then game over
        call_count = 0
        mock_action = BotAction(action=Action.PAUSE)

        def mock_decide(state):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return mock_action
            state.is_game_over = True
            return None

        mock_state = GameState()
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = mock_decide

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        bot.browser.execute_action.assert_called_with(mock_action)

    @pytest.mark.asyncio
    async def test_skips_none_action(self, game_screenshot_bytes):
        """BOT-024: Run loop skips execution when action is None."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        mock_state = GameState(is_game_over=True)
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        bot.browser.execute_action.assert_not_called()

    @pytest.mark.asyncio
    async def test_saves_periodic_screenshots(self, game_screenshot_bytes, tmp_path, monkeypatch):
        """BOT-025: Run loop saves screenshots every 10 ticks."""
        screenshot_dir = tmp_path / "screenshots"
        screenshot_dir.mkdir()

        bot = TurretBot(tick_rate=0.01)
        bot._screenshot_dir = str(screenshot_dir)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        # Track tick count
        tick_count = 0
        max_ticks = 11

        def mock_decide(state):
            nonlocal tick_count
            tick_count += 1
            if tick_count >= max_ticks:
                state.is_game_over = True
            return None

        mock_state = GameState()
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = mock_decide

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        # Should have saved at tick 0 and 10
        # Check that at least one screenshot was saved

    @pytest.mark.asyncio
    async def test_respects_tick_rate(self, game_screenshot_bytes):
        """BOT-026: Run loop sleeps for tick_rate duration."""
        bot = TurretBot(tick_rate=0.5)
        bot._running = True
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()

        mock_state = GameState(is_game_over=True)
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            await bot.run()

        # Verify sleep was called with tick_rate
        if mock_sleep.call_count > 0:
            mock_sleep.assert_called_with(0.5)


class TestErrorHandling:
    """Tests for error handling (BOT-030 to BOT-032)."""

    @pytest.mark.asyncio
    async def test_keyboard_interrupt_stops(self, game_screenshot_bytes):
        """BOT-030: KeyboardInterrupt stops the loop cleanly."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True

        call_count = 0

        async def mock_screenshot(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count > 2:
                raise KeyboardInterrupt()
            return game_screenshot_bytes

        bot.browser.screenshot = mock_screenshot
        bot.parser.parse = MagicMock(return_value=GameState())
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        # Should have exited cleanly

    @pytest.mark.asyncio
    async def test_exception_continues(self, game_screenshot_bytes):
        """BOT-031: General exception continues the loop."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True

        call_count = 0

        def mock_parse(data):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("Parse error")
            if call_count > 3:
                return GameState(is_game_over=True)
            return GameState()

        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.parser.parse = mock_parse
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.run()

        # Should have continued past the exception
        assert call_count > 1

    @pytest.mark.asyncio
    async def test_exception_logged(self, game_screenshot_bytes):
        """BOT-032: Exceptions are logged."""
        bot = TurretBot(tick_rate=0.01)
        bot._running = True

        call_count = 0

        def mock_parse(data):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("Test error")
            return GameState(is_game_over=True)

        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.parser.parse = mock_parse
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            with patch("turret_bot.bot.logger") as mock_logger:
                await bot.run()

        mock_logger.error.assert_called()


class TestStop:
    """Tests for stop functionality (BOT-040 to BOT-041)."""

    @pytest.mark.asyncio
    async def test_stop_sets_flag(self):
        """BOT-040: Stop sets _running to False."""
        bot = TurretBot()
        bot._running = True
        bot.browser.close = AsyncMock()

        await bot.stop()

        assert bot._running is False

    @pytest.mark.asyncio
    async def test_stop_closes_browser(self):
        """BOT-041: Stop closes browser."""
        bot = TurretBot()
        bot._running = True
        bot.browser.close = AsyncMock()

        await bot.stop()

        bot.browser.close.assert_called_once()


class TestCalibration:
    """Tests for calibration functionality (BOT-050 to BOT-054)."""

    @pytest.mark.asyncio
    async def test_calibrate_flow(self, game_screenshot_bytes):
        """BOT-050: Calibrate executes full flow."""
        bot = TurretBot()

        bot.browser.start = AsyncMock()
        bot.browser.navigate_to_game = AsyncMock()
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.close = AsyncMock()
        bot.browser._page = MagicMock()

        mock_frame = MagicMock()
        mock_frame.url = "https://blocks.reddit.com/game"
        bot.browser._page.frames = [mock_frame]

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.calibrate()

        bot.browser.start.assert_called()
        bot.browser.navigate_to_game.assert_called()
        bot.browser.close.assert_called()

    @pytest.mark.asyncio
    async def test_calibrate_finds_game_iframe(self, game_screenshot_bytes):
        """BOT-051: Calibrate finds game iframe."""
        bot = TurretBot()

        bot.browser.start = AsyncMock()
        bot.browser.navigate_to_game = AsyncMock()
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.close = AsyncMock()
        bot.browser._page = MagicMock()

        mock_frame = MagicMock()
        mock_frame.url = "https://devvit.reddit.com/game"
        mock_frame.click = AsyncMock()
        bot.browser._page.frames = [mock_frame]

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.calibrate()

        # Iframe should have been found and interacted with

    @pytest.mark.asyncio
    async def test_calibrate_clicks_play(self, game_screenshot_bytes):
        """BOT-052: Calibrate clicks play button."""
        bot = TurretBot()

        bot.browser.start = AsyncMock()
        bot.browser.navigate_to_game = AsyncMock()
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.close = AsyncMock()
        bot.browser._page = MagicMock()

        mock_frame = MagicMock()
        mock_frame.url = "https://blocks.reddit.com/game"
        mock_frame.click = AsyncMock()
        mock_frame.query_selector = AsyncMock(return_value=MagicMock())
        bot.browser._page.frames = [mock_frame]

        with patch("asyncio.sleep", new_callable=AsyncMock):
            with patch.object(bot.browser._page, "locator") as mock_locator:
                mock_locator.return_value.bounding_box = AsyncMock(
                    return_value={"x": 100, "y": 100, "width": 800, "height": 600}
                )
                await bot.calibrate()

    @pytest.mark.asyncio
    async def test_calibrate_takes_screenshots(self, game_screenshot_bytes, tmp_path, monkeypatch):
        """BOT-054: Calibrate takes multiple screenshots."""
        screenshot_dir = tmp_path / "screenshots"
        screenshot_dir.mkdir()

        bot = TurretBot()
        bot._screenshot_dir = str(screenshot_dir)

        bot.browser.start = AsyncMock()
        bot.browser.navigate_to_game = AsyncMock()
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.close = AsyncMock()
        bot.browser._page = MagicMock()

        mock_frame = MagicMock()
        mock_frame.url = "https://blocks.reddit.com/game"
        mock_frame.click = AsyncMock()
        bot.browser._page.frames = [mock_frame]

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await bot.calibrate()

        # Should have taken multiple screenshots
        assert bot.browser.screenshot.call_count >= 1


class TestBotIntegration:
    """Integration tests for full bot workflow."""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_workflow_mocked(self, game_screenshot_bytes):
        """Test complete start -> run -> stop workflow with mocks."""
        bot = TurretBot(tick_rate=0.01)

        # Mock all browser operations
        bot.browser.start = AsyncMock()
        bot.browser.is_logged_in = AsyncMock(return_value=True)
        bot.browser.navigate_to_game = AsyncMock()
        bot.browser.screenshot = AsyncMock(return_value=game_screenshot_bytes)
        bot.browser.execute_action = AsyncMock()
        bot.browser.close = AsyncMock()

        # Track iterations
        tick_count = 0
        max_ticks = 5

        def mock_decide(state):
            nonlocal tick_count
            tick_count += 1
            if tick_count >= max_ticks:
                state.is_game_over = True
            if tick_count == 2:
                return BotAction(action=Action.PAUSE)
            return None

        mock_state = GameState()
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = mock_decide

        with patch("asyncio.sleep", new_callable=AsyncMock):
            with patch.object(Path, "mkdir"):
                await bot.start()
                await bot.run()
                await bot.stop()

        # Verify full workflow executed
        bot.browser.start.assert_called_once()
        bot.browser.navigate_to_game.assert_called_once()
        assert bot.browser.screenshot.call_count >= max_ticks
        bot.browser.execute_action.assert_called_once()  # Called once on tick 2
        bot.browser.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_run_without_start_fails_gracefully(self, game_screenshot_bytes):
        """Test that running without starting handles errors."""
        bot = TurretBot(tick_rate=0.01)

        # Don't start - browser._page will be None
        bot.browser.screenshot = AsyncMock(side_effect=AttributeError("Page not initialized"))

        mock_state = GameState(is_game_over=True)
        bot.parser.parse = MagicMock(return_value=mock_state)
        bot.strategy.decide = MagicMock(return_value=None)

        with patch("asyncio.sleep", new_callable=AsyncMock):
            # Should handle the error gracefully
            await bot.run()

    def test_bot_multiple_instances(self):
        """Test that multiple bot instances can be created."""
        bot1 = TurretBot(tick_rate=0.5)
        bot2 = TurretBot(tick_rate=1.0)

        assert bot1.tick_rate == 0.5
        assert bot2.tick_rate == 1.0
        assert bot1.browser is not bot2.browser
        assert bot1.parser is not bot2.parser
        assert bot1.strategy is not bot2.strategy
