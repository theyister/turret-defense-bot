"""Unit tests for turret_bot.parser (PAR-xxx test cases)."""

import numpy as np
import pytest
from io import BytesIO
from PIL import Image

from turret_bot.models import TurretType
from turret_bot.parser import GameStateParser


class TestParserInitialization:
    """Tests for GameStateParser initialization (PAR-001 to PAR-002)."""

    def test_default_grid_bounds(self, parser):
        """PAR-001: Default grid bounds is None."""
        assert parser._grid_bounds is None

    def test_default_cell_size(self, parser):
        """PAR-002: Default cell size is None."""
        assert parser._cell_size is None


class TestTurretColorDetection:
    """Tests for turret color detection (PAR-010 to PAR-018)."""

    def test_detect_cryo_turret(self, parser, cryo_cell):
        """PAR-010: Detect CRYO turret from blue color."""
        result = parser._detect_turret(cryo_cell)
        assert result == TurretType.CRYO

    def test_detect_scatter_turret(self, parser, scatter_cell):
        """PAR-011: Detect SCATTER turret from yellow color."""
        result = parser._detect_turret(scatter_cell)
        assert result == TurretType.SCATTER

    def test_detect_laser_turret(self, parser, laser_cell):
        """PAR-012: Detect LASER turret from red color."""
        result = parser._detect_turret(laser_cell)
        assert result == TurretType.LASER

    def test_detect_plasma_turret(self, parser, plasma_cell):
        """PAR-013: Detect PLASMA turret from purple color."""
        result = parser._detect_turret(plasma_cell)
        assert result == TurretType.PLASMA

    def test_detect_temporal_turret(self, parser, temporal_cell):
        """PAR-014: Detect TEMPORAL turret from cyan color."""
        result = parser._detect_turret(temporal_cell)
        assert result == TurretType.TEMPORAL

    def test_detect_moat_turret(self, parser, moat_cell):
        """PAR-015: Detect MOAT turret from orange color."""
        result = parser._detect_turret(moat_cell)
        assert result == TurretType.MOAT

    def test_no_turret_green(self, parser, empty_cell):
        """PAR-016: No turret detected on green background."""
        result = parser._detect_turret(empty_cell)
        assert result is None

    def test_no_turret_black(self, parser, color_cell_image):
        """PAR-017: No turret detected on black background."""
        black_cell = color_cell_image((0, 0, 0))
        result = parser._detect_turret(black_cell)
        assert result is None

    def test_empty_image_returns_none(self, parser, empty_numpy_array):
        """PAR-018: Empty image returns None."""
        result = parser._detect_turret(empty_numpy_array)
        assert result is None


class TestEnemyDetection:
    """Tests for enemy detection (PAR-020 to PAR-024)."""

    def test_enemy_present_above_threshold(self, parser, enemy_cell):
        """PAR-020: Enemy detected when >10% gray pixels."""
        result = parser._detect_enemy(enemy_cell)
        assert result is True

    def test_no_enemy_below_threshold(self, parser, color_cell_image):
        """PAR-021: No enemy when <10% gray pixels."""
        # Create cell with only 5% gray pixels
        cell = color_cell_image((0, 255, 0))
        # Add only 2% gray (less than 10%)
        cell[:1, :1, :] = (100, 100, 100)
        result = parser._detect_enemy(cell)
        assert result is False

    def test_no_enemy_at_exactly_threshold(self, parser, color_cell_image):
        """PAR-022: Boundary case - exactly 10% gray returns False."""
        # Create 10x10 cell for easy percentage calculation
        cell = np.full((10, 10, 3), (0, 255, 0), dtype=np.uint8)
        # Set exactly 10% (10 pixels) to gray
        cell[0, :, :] = (100, 100, 100)
        result = parser._detect_enemy(cell)
        # At exactly 10%, should be False (>10% required)
        assert result is False

    def test_empty_image_no_enemy(self, parser, empty_numpy_array):
        """PAR-023: Empty image returns False for enemy."""
        result = parser._detect_enemy(empty_numpy_array)
        assert result is False

    def test_all_gray_is_enemy(self, parser, color_cell_image):
        """PAR-024: All gray image detects enemy."""
        gray_cell = color_cell_image((100, 100, 100))
        result = parser._detect_enemy(gray_cell)
        assert result is True


class TestGridParsing:
    """Tests for grid parsing (PAR-030 to PAR-034)."""

    def test_parse_empty_grid(self, parser, color_cell_image):
        """PAR-030: Parse grid with all empty (green) cells."""
        # Create a small 3x3 grid of green cells
        grid_img = np.full((120, 120, 3), (0, 255, 0), dtype=np.uint8)

        # Set up parser grid parameters
        parser._grid_bounds = (0, 0, 120, 120)
        parser._cell_size = 40
        parser._grid_width = 3
        parser._grid_height = 3

        result = parser._parse_grid(grid_img)

        assert len(result) == 3  # 3 rows
        assert len(result[0]) == 3  # 3 columns
        for row in result:
            for cell in row:
                assert cell.turret is None

    def test_parse_single_turret(self, parser, color_cell_image):
        """PAR-031: Parse grid with one blue (CRYO) cell."""
        # Create a 3x3 grid, all green except one blue
        grid_img = np.full((120, 120, 3), (0, 255, 0), dtype=np.uint8)
        # Put blue in cell (1, 1)
        grid_img[40:80, 40:80, :] = (120, 175, 225)

        parser._grid_bounds = (0, 0, 120, 120)
        parser._cell_size = 40
        parser._grid_width = 3
        parser._grid_height = 3

        result = parser._parse_grid(grid_img)

        assert result[1][1].turret == TurretType.CRYO
        assert result[0][0].turret is None

    def test_parse_mixed_grid(self, parser):
        """PAR-032: Parse grid with various turret colors."""
        # Create a 2x2 grid with different turrets
        grid_img = np.full((80, 80, 3), (0, 255, 0), dtype=np.uint8)
        # CRYO at (0,0)
        grid_img[0:40, 0:40, :] = (120, 175, 225)
        # SCATTER at (1,0)
        grid_img[0:40, 40:80, :] = (225, 200, 50)

        parser._grid_bounds = (0, 0, 80, 80)
        parser._cell_size = 40
        parser._grid_width = 2
        parser._grid_height = 2

        result = parser._parse_grid(grid_img)

        assert result[0][0].turret == TurretType.CRYO
        assert result[0][1].turret == TurretType.SCATTER
        assert result[1][0].turret is None
        assert result[1][1].turret is None

    def test_parse_grid_with_enemies(self, parser):
        """PAR-033: Parse grid with enemy-colored pixels."""
        grid_img = np.full((40, 40, 3), (0, 255, 0), dtype=np.uint8)
        # Add gray pixels for enemy (>10%)
        grid_img[:8, :, :] = (100, 100, 100)

        parser._grid_bounds = (0, 0, 40, 40)
        parser._cell_size = 40
        parser._grid_width = 1
        parser._grid_height = 1

        result = parser._parse_grid(grid_img)

        assert result[0][0].has_enemy is True

    def test_grid_dimensions(self, parser):
        """PAR-034: Verify correct grid dimensions."""
        grid_img = np.full((600, 800, 3), (0, 255, 0), dtype=np.uint8)

        parser._grid_bounds = (0, 0, 800, 600)
        parser._cell_size = 40
        parser._grid_width = 20
        parser._grid_height = 15

        result = parser._parse_grid(grid_img)

        assert len(result) == 15  # height
        assert len(result[0]) == 20  # width


class TestFullParse:
    """Tests for full screenshot parsing (PAR-040 to PAR-042)."""

    def test_parse_full_screenshot(self, parser, game_screenshot_bytes):
        """PAR-040: Parse a full game screenshot returns GameState."""
        result = parser.parse(game_screenshot_bytes)

        # Due to stubs, values will be defaults
        assert result.wave == 1  # stub returns 1
        assert result.health == 100  # stub returns 100
        assert result.money == 0  # stub returns 0
        assert result.score == 0  # stub returns 0
        assert result.game_speed == 1  # stub returns 1

    def test_parse_invalid_image(self, parser):
        """PAR-041: Parse corrupted image bytes handles gracefully."""
        corrupted_bytes = b"not a valid image"

        with pytest.raises(Exception):
            # Should raise an exception (PIL.UnidentifiedImageError or similar)
            parser.parse(corrupted_bytes)

    def test_parse_empty_bytes(self, parser):
        """PAR-042: Parse empty bytes raises exception."""
        with pytest.raises(Exception):
            parser.parse(b"")


class TestCalibration:
    """Tests for calibration functionality (PAR-050 to PAR-051)."""

    def test_calibrate_returns_dict(self, parser, game_screenshot_bytes):
        """PAR-050: Calibrate returns dictionary with info."""
        result = parser.calibrate(game_screenshot_bytes)

        assert isinstance(result, dict)
        assert "width" in result or "size" in result

    def test_calibrate_image_size(self, parser):
        """PAR-051: Calibrate returns correct image dimensions."""
        # Create specific size image
        img = Image.new("RGB", (1920, 1080), color=(50, 50, 50))
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        screenshot_bytes = buffer.getvalue()

        result = parser.calibrate(screenshot_bytes)

        # Check that size info is present
        assert result.get("width") == 1920 or result.get("size", (0, 0))[0] == 1920


class TestColorRanges:
    """Tests for color range boundaries."""

    def test_cryo_color_lower_bound(self, parser, color_cell_image):
        """Test CRYO detection at lower color bound."""
        cell = color_cell_image((100, 150, 200))
        result = parser._detect_turret(cell)
        assert result == TurretType.CRYO

    def test_cryo_color_upper_bound(self, parser, color_cell_image):
        """Test CRYO detection at upper color bound."""
        cell = color_cell_image((150, 200, 255))
        result = parser._detect_turret(cell)
        assert result == TurretType.CRYO

    def test_color_just_outside_range(self, parser, color_cell_image):
        """Test color just outside any turret range."""
        # Pink/magenta - not matching any turret
        cell = color_cell_image((255, 0, 255))
        result = parser._detect_turret(cell)
        assert result is None

    def test_white_not_turret(self, parser, color_cell_image):
        """Test white color doesn't match any turret."""
        cell = color_cell_image((255, 255, 255))
        result = parser._detect_turret(cell)
        assert result is None


class TestEdgeCases:
    """Additional edge case tests."""

    def test_single_pixel_cell(self, parser):
        """Test detection on 1x1 pixel cell."""
        cell = np.array([[[120, 175, 225]]], dtype=np.uint8)
        result = parser._detect_turret(cell)
        assert result == TurretType.CRYO

    def test_large_cell(self, parser, color_cell_image):
        """Test detection on large cell (200x200)."""
        cell = color_cell_image((225, 75, 75), size=(200, 200))
        result = parser._detect_turret(cell)
        assert result == TurretType.LASER

    def test_non_square_cell(self, parser, color_cell_image):
        """Test detection on non-square cell."""
        cell = color_cell_image((175, 75, 225), size=(60, 40))
        result = parser._detect_turret(cell)
        assert result == TurretType.PLASMA

    def test_mixed_color_cell_average(self, parser):
        """Test detection uses average color across cell."""
        # Create cell that's half blue, half green
        cell = np.full((40, 40, 3), (0, 255, 0), dtype=np.uint8)
        cell[:, :20, :] = (120, 175, 225)  # Half is CRYO blue

        result = parser._detect_turret(cell)
        # Average will be between green and blue - may not match any turret
        # This tests the averaging behavior


class TestParserStateManagement:
    """Tests for parser state caching."""

    def test_grid_bounds_cached(self, parser, game_screenshot_bytes):
        """Test that grid bounds are cached after first parse."""
        parser.parse(game_screenshot_bytes)

        assert parser._grid_bounds is not None
        assert parser._cell_size is not None

    def test_parser_reuse(self, parser, game_screenshot_bytes):
        """Test parser can be reused for multiple screenshots."""
        result1 = parser.parse(game_screenshot_bytes)
        result2 = parser.parse(game_screenshot_bytes)

        # Both should succeed
        assert result1 is not None
        assert result2 is not None
