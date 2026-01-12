"""Game state parser - extracts game state from screenshots."""

import re
from typing import Optional
import numpy as np
from PIL import Image
import cv2
import pytesseract
import io

from loguru import logger

from .constants import GRID_WIDTH, GRID_HEIGHT
from .models import GameState, CellState, TurretType, GameScreen


class GameStateParser:
    """Parses game state from screenshots."""

    # Color signatures for different turrets (RGB ranges)
    # These need to be calibrated from actual game screenshots
    TURRET_COLORS = {
        TurretType.CRYO: ((100, 150, 200), (150, 200, 255)),  # Blue-ish
        TurretType.SCATTER: ((200, 180, 0), (255, 220, 100)),  # Yellow
        TurretType.LASER: ((200, 50, 50), (255, 100, 100)),  # Red
        TurretType.PLASMA: ((150, 50, 200), (200, 100, 255)),  # Purple
        TurretType.TEMPORAL: ((50, 150, 200), (100, 200, 255)),  # Cyan
        TurretType.MOAT: ((200, 100, 0), (255, 150, 50)),  # Orange/fire
    }

    # Enemy color signature
    ENEMY_COLOR = ((50, 50, 50), (150, 150, 150))  # Dark/gray

    # UI region definitions: (x, y, width, height) in full page screenshot coordinates
    # Calibrated from tick_000000.png screenshot (1920x1080 viewport)
    # Stats bar layout: [menu] $ 1500 | ❤️ 20 | WAVE 0 | SCORE 0 | SPEED [0x 1x 2x]
    # NOTE: OCR struggles with this pixel font. Using safe defaults when OCR fails.
    UI_REGIONS = {
        "money": (645, 280, 70, 22),    # "$ 1500" (green text) - verified working
        "health": (725, 280, 26, 20),   # "20" - just health number (shifted right past heart)
        "wave": (759, 280, 50, 20),     # "WAVE 0" - full text
        "wave_num": (797, 280, 12, 20), # Just the wave number "0"
        "score": (814, 280, 55, 20),    # "SCORE 0" - full text
        "score_num": (859, 280, 12, 20),# Just the score number "0"
        "speed": (876, 280, 115, 20),   # Speed buttons area
    }

    # Iframe coordinates (from browser.py)
    IFRAME_X = 560
    IFRAME_Y = 192
    IFRAME_WIDTH = 732
    IFRAME_HEIGHT = 512

    # Screen detection regions (relative to iframe as fractions)
    SCREEN_REGIONS = {
        # Main menu buttons (centered, stacked vertically)
        "start_game_btn": (0.35, 0.30, 0.30, 0.10),      # START GAME
        "how_to_play_btn": (0.35, 0.42, 0.30, 0.08),     # HOW TO PLAY
        "research_lab_btn": (0.35, 0.52, 0.30, 0.08),    # RESEARCH LAB
        "achievements_btn": (0.35, 0.62, 0.30, 0.08),    # ACHIEVEMENTS
        "leaderboard_btn": (0.35, 0.72, 0.30, 0.08),     # LEADERBOARD
        # Game over overlay (centered)
        "game_over_text": (0.30, 0.25, 0.40, 0.15),      # "GAME OVER" text
        "prestige_earned": (0.30, 0.45, 0.40, 0.10),     # Prestige earned display
        "continue_btn": (0.35, 0.60, 0.30, 0.10),        # Continue/collect button
        # Research lab
        "research_header": (0.30, 0.05, 0.40, 0.10),     # "RESEARCH LAB" header
        "prestige_balance": (0.60, 0.05, 0.30, 0.08),    # Current prestige balance
    }

    # OCR preprocessing settings
    OCR_SCALE_FACTOR = 3  # Scale up small regions for better OCR
    OCR_THRESHOLD = 127   # Binary threshold for text extraction

    def __init__(self):
        self._grid_bounds: Optional[tuple[int, int, int, int]] = None  # x, y, w, h
        self._cell_size: Optional[int] = None
        self._grid_width: int = 0
        self._grid_height: int = 0
        self._last_screen: GameScreen = GameScreen.UNKNOWN

    def parse(self, screenshot_bytes: bytes) -> GameState:
        """Parse a screenshot into a GameState."""
        img = Image.open(io.BytesIO(screenshot_bytes))
        # Convert RGBA to RGB if needed (screenshots may have alpha channel)
        if img.mode == 'RGBA':
            img = img.convert('RGB')
        img_array = np.array(img)

        state = GameState()

        # First, detect which screen we're on
        state.current_screen = self._detect_screen(img_array)
        self._last_screen = state.current_screen

        # Parse screen-specific content
        if state.current_screen == GameScreen.GAME_OVER:
            state.is_game_over = True
            state.earned_prestige = self._parse_game_over_prestige(img_array)
            # Try to parse final wave/score from game over screen
            state.wave = self._parse_wave(img_array)
            state.score = self._parse_score(img_array)

        elif state.current_screen == GameScreen.RESEARCH_LAB:
            state.prestige_points = self._parse_total_prestige(img_array)

        elif state.current_screen == GameScreen.PLAYING:
            # Parse gameplay UI
            state.money = self._parse_money(img_array)
            state.wave = self._parse_wave(img_array)
            state.health = self._parse_health(img_array)
            state.score = self._parse_score(img_array)

            # Parse game speed
            state.game_speed = self._parse_speed(img_array)
            state.is_paused = state.game_speed == 0

            # Check for game over condition
            if state.health == 0:
                state.is_game_over = True
                state.current_screen = GameScreen.GAME_OVER

            # Detect grid if not already done
            if self._grid_bounds is None:
                self._detect_grid(img_array)

            # Parse grid state
            if self._grid_bounds:
                state.grid_width = self._grid_width
                state.grid_height = self._grid_height
                state.cells = self._parse_grid(img_array)

        elif state.current_screen == GameScreen.MAIN_MENU:
            # Main menu - can try to parse prestige balance if visible
            pass

        return state

    def _detect_screen(self, img: np.ndarray) -> GameScreen:
        """Detect which screen we're on based on visual cues.

        Uses color detection and text recognition to identify the current game screen.
        """
        # Extract iframe region for analysis
        iframe_img = self._extract_iframe_region(img)
        if iframe_img is None or iframe_img.size == 0:
            return GameScreen.UNKNOWN

        # Check for "GAME OVER" text (usually large, red, centered)
        if self._detect_game_over_screen(iframe_img):
            logger.debug("Detected GAME OVER screen")
            return GameScreen.GAME_OVER

        # Check for main menu indicators
        if self._detect_main_menu(iframe_img):
            logger.debug("Detected MAIN MENU screen")
            return GameScreen.MAIN_MENU

        # Check for research lab
        if self._detect_research_lab(iframe_img):
            logger.debug("Detected RESEARCH LAB screen")
            return GameScreen.RESEARCH_LAB

        # Check for gameplay indicators (stats bar, grid)
        if self._detect_gameplay(img):
            logger.debug("Detected PLAYING screen")
            return GameScreen.PLAYING

        # If we had a previous screen state and nothing else detected,
        # assume we're still on that screen
        if self._last_screen != GameScreen.UNKNOWN:
            return self._last_screen

        return GameScreen.UNKNOWN

    def _extract_iframe_region(self, img: np.ndarray) -> Optional[np.ndarray]:
        """Extract the game iframe region from the full screenshot."""
        h, w = img.shape[:2]

        # Bounds check
        x1 = max(0, self.IFRAME_X)
        y1 = max(0, self.IFRAME_Y)
        x2 = min(w, self.IFRAME_X + self.IFRAME_WIDTH)
        y2 = min(h, self.IFRAME_Y + self.IFRAME_HEIGHT)

        if x2 <= x1 or y2 <= y1:
            return None

        return img[y1:y2, x1:x2]

    def _detect_game_over_screen(self, iframe_img: np.ndarray) -> bool:
        """Detect if we're on the game over screen."""
        h, w = iframe_img.shape[:2]

        # Check center region for game over text
        center_region = iframe_img[int(h * 0.2):int(h * 0.45), int(w * 0.25):int(w * 0.75)]
        if center_region.size == 0:
            return False

        # Look for red text ("GAME OVER" is often red)
        r, g, b = center_region[:, :, 0], center_region[:, :, 1], center_region[:, :, 2]
        red_mask = (r > 150) & (g < 100) & (b < 100)
        red_fraction = np.sum(red_mask) / (center_region.shape[0] * center_region.shape[1])

        if red_fraction > 0.02:
            return True

        # Check for dark overlay (game over typically darkens the background)
        avg_brightness = np.mean(iframe_img)
        if avg_brightness < 60:
            bright_fraction = np.sum(iframe_img > 150) / iframe_img.size
            if 0.05 < bright_fraction < 0.3:
                return True

        return False

    def _detect_main_menu(self, iframe_img: np.ndarray) -> bool:
        """Detect if we're on the main menu."""
        h, w = iframe_img.shape[:2]

        # Check for button-like blue/cyan colors
        b = iframe_img[:, :, 2]
        r = iframe_img[:, :, 0]
        blue_mask = (b > 150) & (r < 100)
        blue_fraction = np.sum(blue_mask) / (h * w)

        # Main menu typically has prominent blue buttons
        if blue_fraction > 0.03:
            return True

        return False

    def _detect_research_lab(self, iframe_img: np.ndarray) -> bool:
        """Detect if we're in the research lab."""
        # Research lab has a distinctive grid of upgrade buttons
        # For now, rely on other detection methods to rule out
        return False

    def _detect_gameplay(self, img: np.ndarray) -> bool:
        """Detect if we're in active gameplay."""
        # Check for stats bar elements using OCR
        try:
            wave_region = self.UI_REGIONS["wave"]
            text = self._ocr_region(img, wave_region, color_mask='cyan')
            if text and ('WAVE' in text.upper() or re.search(r'\d+', text)):
                return True
        except Exception:
            pass

        try:
            money_region = self.UI_REGIONS["money"]
            text = self._ocr_region(img, money_region, color_mask='green')
            if text and ('$' in text or re.search(r'\d+', text)):
                return True
        except Exception:
            pass

        return False

    def _parse_game_over_prestige(self, img: np.ndarray) -> int:
        """Parse prestige points earned from game over screen."""
        iframe_img = self._extract_iframe_region(img)
        if iframe_img is None or iframe_img.size == 0:
            return 0

        h, w = iframe_img.shape[:2]

        # Look for prestige display in the middle section
        prestige_region = iframe_img[int(h * 0.35):int(h * 0.65), int(w * 0.20):int(w * 0.80)]
        if prestige_region.size == 0:
            return 0

        try:
            text = self._ocr_region_from_crop(prestige_region, color_mask='white')
            if not text:
                return 0

            logger.debug(f"Game over prestige region text: '{text}'")

            # Look for patterns like "+50", "50 PRESTIGE"
            patterns = [
                r'\+\s*(\d+)',
                r'(\d+)\s*PRESTIGE',
                r'PRESTIGE\s*[:\s]*(\d+)',
                r'EARNED\s*[:\s]*(\d+)',
            ]

            for pattern in patterns:
                match = re.search(pattern, text.upper())
                if match:
                    prestige = int(match.group(1))
                    logger.info(f"Parsed earned prestige: {prestige}")
                    return prestige

        except Exception as e:
            logger.warning(f"Failed to parse game over prestige: {e}")

        return 0

    def _parse_total_prestige(self, img: np.ndarray) -> int:
        """Parse total prestige points available (in research lab)."""
        iframe_img = self._extract_iframe_region(img)
        if iframe_img is None or iframe_img.size == 0:
            return 0

        h, w = iframe_img.shape[:2]

        # Look for prestige balance in header area
        balance_region = iframe_img[int(h * 0.02):int(h * 0.12), int(w * 0.50):int(w * 0.95)]
        if balance_region.size == 0:
            return 0

        try:
            text = self._ocr_region_from_crop(balance_region, color_mask='white')
            if not text:
                return 0

            logger.debug(f"Prestige balance region text: '{text}'")

            patterns = [
                r'(\d+)\s*PRESTIGE',
                r'PRESTIGE\s*[:\s]*(\d+)',
                r'\b(\d{2,})\b',
            ]

            for pattern in patterns:
                match = re.search(pattern, text.upper())
                if match:
                    prestige = int(match.group(1))
                    logger.info(f"Parsed total prestige: {prestige}")
                    return prestige

        except Exception as e:
            logger.warning(f"Failed to parse total prestige: {e}")

        return 0

    def _ocr_region_from_crop(self, cropped: np.ndarray,
                               color_mask: Optional[str] = None) -> str:
        """Run OCR on an already-cropped image region."""
        try:
            if cropped.size == 0:
                return ""

            if color_mask:
                binary = self._extract_color_text(cropped, color_mask)
            else:
                cropped_bgr = cv2.cvtColor(cropped, cv2.COLOR_RGB2BGR)
                gray = cv2.cvtColor(cropped_bgr, cv2.COLOR_BGR2GRAY)
                binary = gray

            scaled = cv2.resize(
                binary, None,
                fx=self.OCR_SCALE_FACTOR,
                fy=self.OCR_SCALE_FACTOR,
                interpolation=cv2.INTER_CUBIC
            )

            if color_mask:
                thresh = scaled
                thresh_inv = 255 - scaled
            else:
                _, thresh = cv2.threshold(scaled, self.OCR_THRESHOLD, 255, cv2.THRESH_BINARY)
                _, thresh_inv = cv2.threshold(scaled, self.OCR_THRESHOLD, 255, cv2.THRESH_BINARY_INV)

            config = "--psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz$+:. "

            text1 = pytesseract.image_to_string(thresh, config=config).strip()
            text2 = pytesseract.image_to_string(thresh_inv, config=config).strip()

            return text1 if len(re.sub(r'\s', '', text1)) >= len(re.sub(r'\s', '', text2)) else text2

        except Exception as e:
            logger.warning(f"OCR failed for cropped region: {e}")
            return ""

    def _detect_grid(self, img: np.ndarray) -> None:
        """Detect the game grid boundaries and cell size."""
        # TODO: Implement grid detection using edge detection
        # For now, use constants that reflect actual game dimensions
        logger.warning("Grid detection not implemented - using defaults")
        self._grid_bounds = (100, 100, 800, 600)  # Placeholder - needs calibration
        self._cell_size = 40  # Placeholder - needs calibration
        self._grid_width = GRID_WIDTH  # 28 cells wide
        self._grid_height = GRID_HEIGHT  # 20 cells tall

    def _parse_grid(self, img: np.ndarray) -> list[list[CellState]]:
        """Parse the grid state from the image."""
        if not self._grid_bounds or not self._cell_size:
            return []

        grid = []
        gx, gy, gw, gh = self._grid_bounds

        for row in range(self._grid_height):
            grid_row = []
            for col in range(self._grid_width):
                # Extract cell region
                cx = gx + col * self._cell_size
                cy = gy + row * self._cell_size
                cell_img = img[cy:cy + self._cell_size, cx:cx + self._cell_size]

                # Analyze cell
                turret_type = self._detect_turret(cell_img)
                has_enemy = self._detect_enemy(cell_img)

                cell = CellState(
                    x=col,
                    y=row,
                    turret=turret_type,
                    has_enemy=has_enemy,
                )
                grid_row.append(cell)
            grid.append(grid_row)

        return grid

    def _detect_turret(self, cell_img: np.ndarray) -> Optional[TurretType]:
        """Detect what type of turret is in a cell."""
        if cell_img.size == 0:
            return None

        avg_color = np.mean(cell_img, axis=(0, 1))

        for turret_type, (low, high) in self.TURRET_COLORS.items():
            if all(low[i] <= avg_color[i] <= high[i] for i in range(3)):
                return turret_type

        return None

    def _detect_enemy(self, cell_img: np.ndarray) -> bool:
        """Detect if there's an enemy in the cell."""
        if cell_img.size == 0:
            return False

        # Look for enemy color signature
        low, high = self.ENEMY_COLOR
        mask = np.all((cell_img >= low) & (cell_img <= high), axis=2)
        return np.sum(mask) > (cell_img.shape[0] * cell_img.shape[1] * 0.1)

    def _ocr_region(self, img: np.ndarray, region: tuple[int, int, int, int],
                     color_mask: Optional[str] = None) -> str:
        """Extract text from a specific region using OCR.

        Args:
            img: Full image as numpy array (RGB format)
            region: Tuple of (x, y, width, height) defining the region to extract
            color_mask: Optional color to extract ('cyan', 'magenta', 'green', 'white')

        Returns:
            Extracted text, stripped and cleaned. Empty string on failure.
        """
        try:
            x, y, w, h = region

            # Bounds checking
            img_h, img_w = img.shape[:2]
            if x < 0 or y < 0 or x + w > img_w or y + h > img_h:
                logger.debug(f"Region {region} out of bounds for image {img_w}x{img_h}")
                return ""

            # Crop the region
            cropped = img[y:y + h, x:x + w]

            if cropped.size == 0:
                return ""

            # Use color-aware extraction if specified
            if color_mask:
                binary = self._extract_color_text(cropped, color_mask)
            else:
                # Default grayscale processing
                cropped_bgr = cv2.cvtColor(cropped, cv2.COLOR_RGB2BGR)
                gray = cv2.cvtColor(cropped_bgr, cv2.COLOR_BGR2GRAY)
                binary = gray

            # Scale up for better OCR accuracy on small text
            scaled = cv2.resize(
                binary,
                None,
                fx=self.OCR_SCALE_FACTOR,
                fy=self.OCR_SCALE_FACTOR,
                interpolation=cv2.INTER_CUBIC
            )

            if color_mask:
                # For color masks, use the mask directly (already binary)
                thresh = scaled
                thresh_inv = 255 - scaled
            else:
                # Apply binary threshold
                _, thresh = cv2.threshold(scaled, self.OCR_THRESHOLD, 255, cv2.THRESH_BINARY)
                _, thresh_inv = cv2.threshold(scaled, self.OCR_THRESHOLD, 255, cv2.THRESH_BINARY_INV)

            # OCR configuration: single line mode, whitelist digits and common characters
            config = "--psm 7 -c tessedit_char_whitelist=0123456789$.:KMWAVESCORwave "

            # Try both threshold versions and pick the one with more content
            text1 = pytesseract.image_to_string(thresh, config=config).strip()
            text2 = pytesseract.image_to_string(thresh_inv, config=config).strip()

            # Return the result with more alphanumeric content
            result = text1 if len(re.sub(r'\s', '', text1)) >= len(re.sub(r'\s', '', text2)) else text2

            logger.debug(f"OCR region {region}: '{result}'")
            return result

        except Exception as e:
            logger.warning(f"OCR failed for region {region}: {e}")
            return ""

    def _extract_color_text(self, img: np.ndarray, color: str) -> np.ndarray:
        """Extract text of a specific color from an image.

        Args:
            img: RGB image as numpy array
            color: Color to extract ('cyan', 'magenta', 'green', 'white')

        Returns:
            Binary mask where text pixels are 255, background is 0
        """
        r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]

        if color == 'cyan':
            # Cyan: high G and B, low R (WAVE text)
            mask = (g > 80) & (b > 80) & (r < 60)
        elif color == 'magenta':
            # Magenta/Pink: high R and B, moderate G (SCORE text)
            mask = (r > 80) | ((g > 80) & (b > 80))  # Also capture cyan for mixed regions
        elif color == 'green':
            # Green: high G, low R and B (money text)
            mask = (g > 100) & (r < 150) & (b < 150)
        elif color == 'white':
            # White/bright: all channels high
            mask = (r > 150) | (g > 150) | (b > 150)
        else:
            # Default: any bright pixel
            mask = (r > 100) | (g > 100) | (b > 100)

        return mask.astype(np.uint8) * 255

    def _parse_numeric_value(self, text: str) -> int:
        """Parse a numeric value that may include K/M suffixes.

        Handles formats like:
            - "1350" -> 1350
            - "1.5K" -> 1500
            - "2.3M" -> 2300000
            - "$1350" -> 1350

        Args:
            text: Text containing the numeric value

        Returns:
            Parsed integer value, 0 on failure
        """
        if not text:
            return 0

        try:
            # Remove common prefixes and clean up
            cleaned = text.upper().replace("$", "").replace(",", "").replace(" ", "").strip()

            if not cleaned:
                return 0

            # Handle K suffix (thousands)
            if cleaned.endswith("K"):
                num_part = cleaned[:-1]
                return int(float(num_part) * 1000)

            # Handle M suffix (millions)
            if cleaned.endswith("M"):
                num_part = cleaned[:-1]
                return int(float(num_part) * 1_000_000)

            # Try to extract just the digits and decimal
            match = re.search(r'[\d.]+', cleaned)
            if match:
                return int(float(match.group()))

            return 0

        except (ValueError, TypeError) as e:
            logger.debug(f"Failed to parse numeric value from '{text}': {e}")
            return 0

    def _parse_money(self, img: np.ndarray) -> int:
        """Parse current money from the UI.

        Handles formats like:
            - "$ 1350"
            - "$1.5K"
            - "$2.3M"

        Returns:
            Integer money value, 0 on parse failure.
        """
        try:
            region = self.UI_REGIONS["money"]
            text = self._ocr_region(img, region)

            if not text:
                logger.debug("No text extracted from money region")
                return 0

            money = self._parse_numeric_value(text)
            logger.debug(f"Parsed money: {money} from '{text}'")
            return money

        except Exception as e:
            logger.warning(f"Failed to parse money: {e}")
            return 0

    def _parse_wave(self, img: np.ndarray) -> int:
        """Parse current wave number.

        Returns:
            Wave number as integer, 0 on parse failure.
        """
        try:
            # Try the wave number region first (just the digit)
            if "wave_num" in self.UI_REGIONS:
                region = self.UI_REGIONS["wave_num"]
                text = self._ocr_region(img, region)
                if text:
                    match = re.search(r'\d+', text)
                    if match:
                        wave = int(match.group())
                        # Sanity check: wave should be reasonable (0-999)
                        if 0 <= wave <= 999:
                            logger.debug(f"Parsed wave from num region: {wave}")
                            return wave

            # Fall back to full wave region (without color extraction - causes noise)
            region = self.UI_REGIONS["wave"]
            text = self._ocr_region(img, region)

            if text:
                # Clean up and extract digits
                cleaned = text.upper().replace("WAVE", "").replace("W:", "").replace("W", "")
                cleaned = cleaned.replace(":", "").replace("A", "").replace("V", "").replace("E", "").strip()
                match = re.search(r'\d+', cleaned)
                if match:
                    wave = int(match.group())
                    # Sanity check
                    if 0 <= wave <= 999:
                        logger.debug(f"Parsed wave: {wave} from '{text}'")
                        return wave

            # OCR failed or returned invalid value - return 0
            logger.debug("Wave OCR failed or invalid, returning 0")
            return 0

        except Exception as e:
            logger.warning(f"Failed to parse wave: {e}")
            return 0

    def _parse_health(self, img: np.ndarray) -> int:
        """Parse current health/lives.

        The health region captures just the number after the heart icon.

        Returns:
            Health value as integer, 20 on parse failure (safe default).
        """
        try:
            region = self.UI_REGIONS["health"]
            # Try standard grayscale OCR (pixel font doesn't work well with color masks)
            text = self._ocr_region(img, region)

            if text:
                match = re.search(r'\d+', text)
                if match:
                    health = int(match.group())
                    # Sanity check: health typically 5-100 (reject OCR misreads < 5)
                    if 5 <= health <= 100:
                        logger.debug(f"Parsed health: {health} from '{text}'")
                        return health

            # OCR failed or returned invalid value - return default
            logger.debug("Health OCR failed or invalid, returning default 20")
            return 20

        except Exception as e:
            logger.warning(f"Failed to parse health: {e}")
            return 20

    def _parse_score(self, img: np.ndarray) -> int:
        """Parse current score from the UI.

        Handles formats like:
            - "12345"
            - "234K"
            - "1.5M"

        Returns:
            Score as integer, 0 on parse failure.
        """
        try:
            # Try the score number region first (just the digits)
            if "score_num" in self.UI_REGIONS:
                region = self.UI_REGIONS["score_num"]
                text = self._ocr_region(img, region)
                if text:
                    score = self._parse_numeric_value(text)
                    if score > 0:
                        logger.debug(f"Parsed score from num region: {score}")
                        return score

            # Fall back to full score region
            region = self.UI_REGIONS["score"]
            text = self._ocr_region(img, region)

            if text:
                score = self._parse_numeric_value(text)
                logger.debug(f"Parsed score: {score} from '{text}'")
                return score

            # OCR failed - return 0 as safe default
            logger.debug("Score OCR failed, returning 0")
            return 0

        except Exception as e:
            logger.warning(f"Failed to parse score: {e}")
            return 0

    def _parse_speed(self, img: np.ndarray) -> int:
        """Parse current game speed (0, 1, or 2)."""
        # TODO: Implement speed button detection
        return 1

    def calibrate(self, screenshot_bytes: bytes) -> dict:
        """Interactive calibration helper - returns detected regions."""
        img = Image.open(io.BytesIO(screenshot_bytes))
        img_array = np.array(img)

        # Return info for manual calibration
        return {
            "image_size": img.size,
            "suggested_grid_bounds": self._auto_detect_grid_bounds(img_array),
        }

    def _auto_detect_grid_bounds(self, img: np.ndarray) -> Optional[tuple]:
        """Attempt to auto-detect grid bounds using edge detection."""
        # TODO: Implement using Canny edge detection + Hough transform
        return None
