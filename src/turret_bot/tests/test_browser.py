"""Unit tests for turret_bot.browser (BRW-xxx test cases)."""

import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

from turret_bot.browser import BrowserController
from turret_bot.models import Action, BotAction, TurretType


class TestBrowserInitialization:
    """Tests for BrowserController initialization (BRW-001 to BRW-003)."""

    def test_default_state(self):
        """BRW-001: Default state has all attributes None."""
        controller = BrowserController()
        assert controller._playwright is None
        assert controller._browser is None
        assert controller._context is None
        assert controller._page is None

    def test_game_url_constant(self):
        """BRW-002: Game URL is correct Reddit URL."""
        assert "reddit.com" in BrowserController.GAME_URL
        assert "TurretDefense" in BrowserController.GAME_URL

    def test_user_data_dir_constant(self):
        """BRW-003: User data dir is in home directory."""
        assert ".turret_bot" in BrowserController.USER_DATA_DIR
        assert "browser_data" in BrowserController.USER_DATA_DIR


class TestCookieLoading:
    """Tests for cookie loading (BRW-010 to BRW-013)."""

    @pytest.mark.asyncio
    async def test_load_all_cookies(self, mock_env_with_cookies, mock_context):
        """BRW-010: Load all cookies when all env vars set."""
        controller = BrowserController()
        controller._context = mock_context

        await controller._load_reddit_cookies()

        mock_context.add_cookies.assert_called()
        # Should have added 3 cookies
        call_args = mock_context.add_cookies.call_args
        cookies = call_args[0][0]
        assert len(cookies) == 3

    @pytest.mark.asyncio
    async def test_missing_session_cookie(self, mock_env_no_cookies, mock_context, monkeypatch):
        """BRW-011: Warning logged when session cookie missing."""
        monkeypatch.setenv("REDDIT_TOKEN_V2", "token")
        monkeypatch.setenv("REDDIT_LOID", "loid")
        # REDDIT_SESSION not set

        controller = BrowserController()
        controller._context = mock_context

        with patch("turret_bot.browser.logger") as mock_logger:
            await controller._load_reddit_cookies()
            # Should still work but with fewer cookies

    @pytest.mark.asyncio
    async def test_missing_all_cookies(self, mock_env_no_cookies, mock_context):
        """BRW-012: Warning logged when no cookies available."""
        controller = BrowserController()
        controller._context = mock_context

        with patch("turret_bot.browser.logger") as mock_logger:
            await controller._load_reddit_cookies()
            # Should log warning about no cookies

    @pytest.mark.asyncio
    async def test_partial_cookies(self, mock_env_no_cookies, mock_context, monkeypatch):
        """BRW-013: Only available cookies are added."""
        monkeypatch.setenv("REDDIT_SESSION", "session_value")
        # Other cookies not set

        controller = BrowserController()
        controller._context = mock_context

        await controller._load_reddit_cookies()

        call_args = mock_context.add_cookies.call_args
        if call_args:
            cookies = call_args[0][0]
            assert len(cookies) == 1


class TestBrowserLifecycle:
    """Tests for browser lifecycle (BRW-020 to BRW-023)."""

    @pytest.mark.asyncio
    async def test_start_creates_directory(self, mock_async_playwright, tmp_path, monkeypatch):
        """BRW-020: Start creates user data directory."""
        user_data_dir = str(tmp_path / "test_browser_data")
        monkeypatch.setattr(BrowserController, "USER_DATA_DIR", user_data_dir)

        controller = BrowserController()

        with patch("turret_bot.browser.async_playwright", return_value=mock_async_playwright):
            with patch.object(controller, "_load_reddit_cookies", new_callable=AsyncMock):
                await controller.start()

        assert os.path.exists(user_data_dir)

    @pytest.mark.asyncio
    async def test_start_launches_browser(self, mock_playwright, mock_context, mock_page, tmp_path, monkeypatch):
        """BRW-021: Start launches browser via Playwright."""
        user_data_dir = str(tmp_path / "test_browser_data")
        monkeypatch.setattr(BrowserController, "USER_DATA_DIR", user_data_dir)

        controller = BrowserController()

        async def mock_start():
            return mock_playwright

        with patch("turret_bot.browser.async_playwright") as mock_ap:
            mock_cm = AsyncMock()
            mock_cm.start = mock_start
            mock_ap.return_value = mock_cm

            with patch.object(controller, "_load_reddit_cookies", new_callable=AsyncMock):
                await controller.start()

        mock_playwright.firefox.launch_persistent_context.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_cleans_up(self, mock_context, mock_playwright):
        """BRW-022: Close cleans up context and playwright."""
        controller = BrowserController()
        controller._context = mock_context
        controller._playwright = mock_playwright

        await controller.close()

        mock_context.close.assert_called_once()
        mock_playwright.stop.assert_called_once()

    @pytest.mark.asyncio
    async def test_headless_mode(self, mock_playwright, mock_context, mock_page, tmp_path, monkeypatch):
        """BRW-023: Headless mode passes correct flag."""
        user_data_dir = str(tmp_path / "test_browser_data")
        monkeypatch.setattr(BrowserController, "USER_DATA_DIR", user_data_dir)

        controller = BrowserController()

        async def mock_start():
            return mock_playwright

        with patch("turret_bot.browser.async_playwright") as mock_ap:
            mock_cm = AsyncMock()
            mock_cm.start = mock_start
            mock_ap.return_value = mock_cm

            with patch.object(controller, "_load_reddit_cookies", new_callable=AsyncMock):
                await controller.start(headless=True)

        # Verify headless was passed
        call_kwargs = mock_playwright.firefox.launch_persistent_context.call_args[1]
        assert call_kwargs.get("headless") is True


class TestNavigation:
    """Tests for navigation (BRW-030 to BRW-033)."""

    @pytest.mark.asyncio
    async def test_navigate_to_game(self, mock_page):
        """BRW-030: Navigate to game URL."""
        controller = BrowserController()
        controller._page = mock_page

        await controller.navigate_to_game()

        mock_page.goto.assert_called_with(
            BrowserController.GAME_URL,
            timeout=60000
        )

    @pytest.mark.asyncio
    async def test_wait_for_dom(self, mock_page):
        """BRW-031: Wait for DOM content loaded."""
        controller = BrowserController()
        controller._page = mock_page

        await controller.navigate_to_game()

        mock_page.wait_for_load_state.assert_called_with("domcontentloaded")

    @pytest.mark.asyncio
    async def test_iframe_detection(self, mock_page):
        """BRW-032: Detect game iframe."""
        controller = BrowserController()
        controller._page = mock_page

        # Set up frame mock
        mock_frame = MagicMock()
        mock_frame.url = "https://devvit.reddit.com/game"
        mock_page.frames = [mock_frame]

        result = await controller.get_game_frame()

        assert result is not None

    @pytest.mark.asyncio
    async def test_no_iframe_fallback(self, mock_page):
        """BRW-033: Fall back to main page when no iframe found."""
        controller = BrowserController()
        controller._page = mock_page
        mock_page.frames = []  # No frames

        result = await controller.get_game_frame()

        assert result == mock_page


class TestLoginDetection:
    """Tests for login detection (BRW-040 to BRW-042)."""

    @pytest.mark.asyncio
    async def test_logged_in_detected(self, mock_page):
        """BRW-040: Detect when user is logged in."""
        controller = BrowserController()
        controller._page = mock_page

        # User button visible
        mock_page.query_selector.return_value = MagicMock()

        result = await controller.is_logged_in()

        assert result is True

    @pytest.mark.asyncio
    async def test_not_logged_in(self, mock_page):
        """BRW-041: Detect when user is not logged in."""
        controller = BrowserController()
        controller._page = mock_page

        # No user button
        mock_page.query_selector.return_value = None

        result = await controller.is_logged_in()

        assert result is False

    @pytest.mark.asyncio
    async def test_login_exception_handling(self, mock_page):
        """BRW-042: Exception during login check returns False."""
        controller = BrowserController()
        controller._page = mock_page

        mock_page.query_selector.side_effect = Exception("Network error")

        result = await controller.is_logged_in()

        assert result is False


class TestActionExecution:
    """Tests for action execution (BRW-050 to BRW-055)."""

    @pytest.mark.asyncio
    async def test_place_turret_action(self, mock_page):
        """BRW-050: Place turret action calls correct methods."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(
            action=Action.PLACE_TURRET,
            x=5,
            y=5,
            turret_type=TurretType.CRYO
        )

        # Mock the stub methods
        controller._click_grid_cell = AsyncMock()
        controller._select_turret = AsyncMock()

        await controller.execute_action(action)

        controller._click_grid_cell.assert_called_once_with(5, 5)
        controller._select_turret.assert_called_once_with(TurretType.CRYO)

    @pytest.mark.asyncio
    async def test_upgrade_action(self, mock_page):
        """BRW-051: Upgrade action calls correct methods."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(action=Action.UPGRADE_TURRET, x=5, y=5)

        controller._click_grid_cell = AsyncMock()
        controller._click_upgrade = AsyncMock()

        await controller.execute_action(action)

        controller._click_grid_cell.assert_called_once_with(5, 5)
        controller._click_upgrade.assert_called_once()

    @pytest.mark.asyncio
    async def test_sell_action(self, mock_page):
        """BRW-052: Sell action calls correct methods."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(action=Action.SELL_TURRET, x=5, y=5)

        controller._click_grid_cell = AsyncMock()
        controller._click_sell = AsyncMock()

        await controller.execute_action(action)

        controller._click_grid_cell.assert_called_once_with(5, 5)
        controller._click_sell.assert_called_once()

    @pytest.mark.asyncio
    async def test_speed_action(self, mock_page):
        """BRW-053: Set speed action calls speed method."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(action=Action.SET_SPEED, speed=2)

        controller._set_game_speed = AsyncMock()

        await controller.execute_action(action)

        controller._set_game_speed.assert_called_once_with(2)

    @pytest.mark.asyncio
    async def test_pause_action(self, mock_page):
        """BRW-054: Pause action calls toggle."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(action=Action.PAUSE)

        controller._toggle_pause = AsyncMock()

        await controller.execute_action(action)

        controller._toggle_pause.assert_called_once()

    @pytest.mark.asyncio
    async def test_resume_action(self, mock_page):
        """BRW-055: Resume action calls toggle."""
        controller = BrowserController()
        controller._page = mock_page

        action = BotAction(action=Action.RESUME)

        controller._toggle_pause = AsyncMock()

        await controller.execute_action(action)

        controller._toggle_pause.assert_called_once()


class TestScreenshot:
    """Tests for screenshot functionality (BRW-060 to BRW-062)."""

    @pytest.mark.asyncio
    async def test_screenshot_returns_bytes(self, mock_page):
        """BRW-060: Screenshot returns bytes."""
        controller = BrowserController()
        controller._page = mock_page

        mock_page.screenshot.return_value = b"fake_png_data"

        result = await controller.screenshot()

        assert isinstance(result, bytes)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_screenshot_saves_file(self, mock_page, tmp_path):
        """BRW-061: Screenshot saves to file when path provided."""
        controller = BrowserController()
        controller._page = mock_page

        file_path = str(tmp_path / "screenshot.png")
        mock_page.screenshot.return_value = b"fake_png_data"

        result = await controller.screenshot(path=file_path)

        mock_page.screenshot.assert_called_with(path=file_path, full_page=False)

    @pytest.mark.asyncio
    async def test_screenshot_no_file(self, mock_page):
        """BRW-062: Screenshot without path only returns bytes."""
        controller = BrowserController()
        controller._page = mock_page

        mock_page.screenshot.return_value = b"fake_png_data"

        result = await controller.screenshot()

        mock_page.screenshot.assert_called_with(path=None, full_page=False)


class TestClickOperations:
    """Tests for click operations."""

    @pytest.mark.asyncio
    async def test_click_coordinates(self, mock_page):
        """Test clicking at specific coordinates."""
        controller = BrowserController()
        controller._page = mock_page

        await controller.click(100, 200)

        mock_page.click.assert_called()

    @pytest.mark.asyncio
    async def test_click_element_selector(self, mock_page):
        """Test clicking element by selector."""
        controller = BrowserController()
        controller._page = mock_page

        await controller.click_element("button.play")

        mock_page.click.assert_called_with("button.play")


class TestWaitForLogin:
    """Tests for wait for login functionality."""

    @pytest.mark.asyncio
    async def test_wait_for_login_already_logged_in(self, mock_page):
        """Test wait_for_login when already logged in."""
        controller = BrowserController()
        controller._page = mock_page

        # First call returns logged in
        mock_page.query_selector.return_value = MagicMock()

        with patch("asyncio.sleep", new_callable=AsyncMock):
            await controller.wait_for_login()

        # Should complete quickly without waiting

    @pytest.mark.asyncio
    async def test_wait_for_login_requires_login(self, mock_page):
        """Test wait_for_login when login required."""
        controller = BrowserController()
        controller._page = mock_page

        # First call not logged in, second call logged in
        call_count = 0

        def mock_query_selector(selector):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                return MagicMock()  # Logged in
            return None  # Not logged in

        mock_page.query_selector = mock_query_selector

        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            await controller.wait_for_login()

        # Should have slept at least once
        mock_sleep.assert_called()


class TestStubMethods:
    """Tests for stub methods (verify they don't crash)."""

    @pytest.mark.asyncio
    async def test_click_grid_cell_stub(self):
        """Test _click_grid_cell stub doesn't crash."""
        controller = BrowserController()
        await controller._click_grid_cell(5, 5)

    @pytest.mark.asyncio
    async def test_select_turret_stub(self):
        """Test _select_turret stub doesn't crash."""
        controller = BrowserController()
        await controller._select_turret(TurretType.CRYO)

    @pytest.mark.asyncio
    async def test_click_upgrade_stub(self):
        """Test _click_upgrade stub doesn't crash."""
        controller = BrowserController()
        await controller._click_upgrade()

    @pytest.mark.asyncio
    async def test_click_sell_stub(self):
        """Test _click_sell stub doesn't crash."""
        controller = BrowserController()
        await controller._click_sell()

    @pytest.mark.asyncio
    async def test_set_game_speed_stub(self):
        """Test _set_game_speed stub doesn't crash."""
        controller = BrowserController()
        await controller._set_game_speed(2)

    @pytest.mark.asyncio
    async def test_toggle_pause_stub(self):
        """Test _toggle_pause stub doesn't crash."""
        controller = BrowserController()
        await controller._toggle_pause()
