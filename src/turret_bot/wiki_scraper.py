"""Wiki scraper - OCRs game documentation from HOW TO PLAY menu."""

import asyncio
import io
import re
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import pytesseract
from PIL import Image
from loguru import logger

from .browser import BrowserController


class WikiScraper:
    """Scrapes game documentation from the in-game wiki via OCR."""

    SCREENSHOTS_DIR = Path.home() / ".turret_bot" / "wiki_screenshots"

    # Menu button vertical positions (relative to iframe height)
    # Based on game layout from screenshot analysis:
    # START GAME is a large button, HOW TO PLAY is small text below it
    MENU_BUTTON_Y = {
        "start_game": 0.40,       # Blue START GAME button center
        "how_to_play": 0.53,      # HOW TO PLAY text link (must be below START GAME)
        "research_lab": 0.60,     # RESEARCH LAB with icon
        "achievements": 0.67,     # ACHIEVEMENTS with icon
        "leaderboard": 0.75,      # LEADERBOARD with icon
    }

    # Navigation buttons within wiki (left/right arrows for pagination)
    NAV_BUTTON_RELATIVE = {
        "next": (0.85, 0.5),      # Right arrow
        "prev": (0.15, 0.5),      # Left arrow
        "close": (0.92, 0.08),    # X button top-right
        "back": (0.08, 0.08),     # Back arrow top-left
    }

    def __init__(self):
        self.browser = BrowserController()
        self.pages: list[dict] = []  # Collected wiki pages
        self._iframe_box: Optional[dict] = None  # Cached iframe bounding box

    async def start(self, headless: bool = False) -> None:
        """Start browser and navigate to game."""
        logger.info("Starting wiki scraper...")
        self.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

        await self.browser.start(headless=headless)
        await self.browser.navigate_to_game()

        # Wait for page to load
        await asyncio.sleep(5)

        # Click "Play Now" to launch the game
        await self._click_play_now()

        logger.info("Game loaded, ready to scrape wiki")

    async def _click_play_now(self) -> None:
        """Find and click the 'Play Now' button to launch the game."""
        page = self.browser._page

        logger.info("Looking for game iframe...")
        frames = page.frames
        for i, frame in enumerate(frames):
            logger.debug(f"Frame {i}: {frame.url[:100] if frame.url else 'no url'}")

        # Look for the devvit game iframe
        game_frame = None
        for frame in frames:
            if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                game_frame = frame
                logger.info(f"Found game frame: {frame.url[:100]}")
                break

        if game_frame:
            try:
                await game_frame.locator("text=Play Now").click(force=True, timeout=15000)
                logger.info("Clicked PLAY NOW in game frame")
                await asyncio.sleep(8)  # Wait for menu to load
            except Exception as e:
                logger.warning(f"Could not click Play Now: {e}")
        else:
            logger.warning("No game iframe found - game may already be loaded")

    async def _get_iframe_box(self) -> Optional[dict]:
        """Get the game iframe's bounding box."""
        if self._iframe_box:
            return self._iframe_box

        page = self.browser._page
        iframe_elem = await page.query_selector('iframe[src*="devvit.net"]')

        if iframe_elem:
            box = await iframe_elem.bounding_box()
            if box:
                self._iframe_box = box
                logger.info(f"Iframe bounding box: {box}")
                return box

        logger.warning("Could not find game iframe element")
        return None

    async def click_menu_button(self, button_name: str) -> bool:
        """Click a menu button by name. Returns True if clicked successfully."""
        page = self.browser._page

        # Try to find the game frame and click by text first
        frames = page.frames
        game_frame = None
        for frame in frames:
            if frame.url and ('blocks' in frame.url or 'devvit' in frame.url):
                game_frame = frame
                break

        # Map button names to text labels
        button_text = {
            "start_game": "Start Game",
            "how_to_play": "How to Play",
            "research_lab": "Research Lab",
            "achievements": "Achievements",
            "leaderboard": "Leaderboard",
        }

        text = button_text.get(button_name)
        if not text:
            logger.error(f"Unknown button: {button_name}")
            return False

        # Try clicking by text in game frame
        if game_frame:
            try:
                locator = game_frame.locator(f"text={text}")
                if await locator.count() > 0:
                    await locator.first.click(force=True, timeout=5000)
                    logger.info(f"Clicked '{text}' via text locator in game frame")
                    await asyncio.sleep(1.5)
                    return True
            except Exception as e:
                logger.debug(f"Text locator failed: {e}")

        # Fallback to coordinate-based clicking
        if button_name not in self.MENU_BUTTON_Y:
            return False

        box = await self._get_iframe_box()
        if not box:
            logger.error("Cannot click menu button - iframe not found")
            return False

        rel_y = self.MENU_BUTTON_Y[button_name]

        # Menu buttons are centered horizontally
        x = int(box['x'] + box['width'] / 2)
        y = int(box['y'] + box['height'] * rel_y)

        logger.info(f"Clicking {button_name} at ({x}, {y}) via coordinates")
        await page.mouse.click(x, y)
        await asyncio.sleep(1.5)
        return True

    async def click_nav_button(self, button_name: str) -> bool:
        """Click a navigation button. Returns True if clicked successfully."""
        if button_name not in self.NAV_BUTTON_RELATIVE:
            return False

        box = await self._get_iframe_box()
        if not box:
            return False

        rel_x, rel_y = self.NAV_BUTTON_RELATIVE[button_name]

        x = int(box['x'] + box['width'] * rel_x)
        y = int(box['y'] + box['height'] * rel_y)

        logger.debug(f"Clicking nav {button_name} at ({x}, {y})")
        await self.browser._page.mouse.click(x, y)
        await asyncio.sleep(0.8)
        return True

    async def capture_screenshot(self, name: str) -> bytes:
        """Capture and save a screenshot."""
        path = self.SCREENSHOTS_DIR / f"{name}.png"
        screenshot = await self.browser.screenshot(str(path))
        logger.info(f"Saved screenshot: {path}")
        return screenshot

    def ocr_screenshot(self, screenshot_bytes: bytes, region: Optional[tuple] = None) -> str:
        """OCR a screenshot or region of it.

        Args:
            screenshot_bytes: PNG image bytes
            region: Optional (x, y, w, h) to crop before OCR

        Returns:
            Extracted text
        """
        img = Image.open(io.BytesIO(screenshot_bytes))
        if img.mode == 'RGBA':
            img = img.convert('RGB')

        if region:
            x, y, w, h = region
            img = img.crop((x, y, x + w, y + h))

        img_array = np.array(img)

        # Convert to grayscale
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)

        # Enhance contrast
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)

        # Apply adaptive thresholding
        thresh = cv2.adaptiveThreshold(
            enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 11, 2
        )

        # Also try inverted
        thresh_inv = cv2.bitwise_not(thresh)

        # OCR with block mode for multi-line text
        config = "--psm 6"  # Assume uniform block of text

        text1 = pytesseract.image_to_string(thresh, config=config).strip()
        text2 = pytesseract.image_to_string(thresh_inv, config=config).strip()

        # Return the one with more content
        result = text1 if len(text1) >= len(text2) else text2
        return result

    def ocr_wiki_content(self, screenshot_bytes: bytes, box: Optional[dict] = None) -> str:
        """OCR the wiki content area (center portion of iframe).

        Args:
            screenshot_bytes: PNG image data
            box: Optional iframe bounding box. If None, uses cached or full image.
        """
        if box:
            # Wiki content is typically in the center 80% of the iframe
            # Exclude top bar and bottom navigation
            x = int(box['x'] + box['width'] * 0.05)
            y = int(box['y'] + box['height'] * 0.12)
            w = int(box['width'] * 0.9)
            h = int(box['height'] * 0.76)
            return self.ocr_screenshot(screenshot_bytes, region=(x, y, w, h))
        else:
            # Fallback to full image OCR
            return self.ocr_screenshot(screenshot_bytes)

    async def scrape_wiki_page(self, page_num: int) -> dict:
        """Capture and OCR a single wiki page."""
        screenshot = await self.capture_screenshot(f"wiki_page_{page_num:02d}")

        # Get iframe box for targeted OCR
        box = await self._get_iframe_box()

        # OCR the content area within the iframe
        content = self.ocr_wiki_content(screenshot, box)

        # Also get full iframe OCR for comparison
        full_text = ""
        if box:
            full_text = self.ocr_screenshot(
                screenshot,
                region=(int(box['x']), int(box['y']), int(box['width']), int(box['height']))
            )

        return {
            "page_num": page_num,
            "content": content,
            "full_text": full_text,
            "screenshot_path": str(self.SCREENSHOTS_DIR / f"wiki_page_{page_num:02d}.png"),
        }

    def _compute_image_hash(self, screenshot_bytes: bytes, box: Optional[dict] = None) -> str:
        """Compute a simple hash of the image content for duplicate detection."""
        img = Image.open(io.BytesIO(screenshot_bytes))
        if img.mode == 'RGBA':
            img = img.convert('RGB')

        if box:
            # Crop to iframe region
            img = img.crop((
                int(box['x']), int(box['y']),
                int(box['x'] + box['width']), int(box['y'] + box['height'])
            ))

        # Resize to small fixed size and convert to grayscale for comparison
        img = img.resize((32, 32)).convert('L')
        pixels = list(img.getdata())
        avg = sum(pixels) / len(pixels)

        # Create binary hash
        hash_bits = ''.join('1' if p > avg else '0' for p in pixels)
        return hash_bits

    async def scrape_all_pages(self, max_pages: int = 20) -> list[dict]:
        """Scrape all wiki pages by clicking through navigation."""
        logger.info("Opening HOW TO PLAY menu...")

        # First take a screenshot of the main menu
        await self.capture_screenshot("main_menu")

        # Click HOW TO PLAY
        success = await self.click_menu_button("how_to_play")
        if not success:
            logger.error("Failed to click HOW TO PLAY button")
            return []

        await asyncio.sleep(2)  # Wait for menu to open

        pages = []
        page_num = 1
        seen_hashes = set()
        consecutive_duplicates = 0

        while page_num <= max_pages:
            logger.info(f"Scraping wiki page {page_num}...")

            # Capture screenshot
            screenshot = await self.capture_screenshot(f"wiki_page_{page_num:02d}")

            # Get iframe box and compute hash
            box = await self._get_iframe_box()
            img_hash = self._compute_image_hash(screenshot, box)

            # Check for duplicate page (same image)
            if img_hash in seen_hashes:
                consecutive_duplicates += 1
                if consecutive_duplicates >= 2:
                    logger.info("Reached end of wiki (duplicate pages detected)")
                    break
            else:
                consecutive_duplicates = 0
                seen_hashes.add(img_hash)

            # OCR the content
            content = self.ocr_wiki_content(screenshot, box)
            full_text = ""
            if box:
                full_text = self.ocr_screenshot(
                    screenshot,
                    region=(int(box['x']), int(box['y']), int(box['width']), int(box['height']))
                )

            page_data = {
                "page_num": page_num,
                "content": content,
                "full_text": full_text,
                "screenshot_path": str(self.SCREENSHOTS_DIR / f"wiki_page_{page_num:02d}.png"),
            }

            # Only add if we got meaningful content
            if content.strip() or page_num == 1:
                pages.append(page_data)

            # Try to go to next page
            await self.click_nav_button("next")
            await asyncio.sleep(1.2)

            page_num += 1

        self.pages = pages
        logger.info(f"Scraped {len(pages)} wiki pages")
        return pages

    def clean_ocr_text(self, text: str) -> str:
        """Clean up OCR artifacts from text."""
        if not text:
            return ""

        # Fix common OCR errors
        replacements = [
            (r'\|', 'I'),           # Pipe to I
            (r'0(?=[A-Z])', 'O'),   # 0 before caps -> O
            (r'(?<=[a-z])1', 'l'),  # 1 after lowercase -> l
            (r'\s+', ' '),          # Multiple spaces -> single
            (r'[-—]{2,}', '—'),     # Multiple dashes -> em-dash
        ]

        for pattern, repl in replacements:
            text = re.sub(pattern, repl, text)

        # Remove non-printable characters
        text = ''.join(c for c in text if c.isprintable() or c in '\n\t')

        return text.strip()

    def extract_sections(self, pages: list[dict]) -> dict[str, str]:
        """Extract and organize content by section."""
        sections = {}
        current_section = "Overview"
        current_content = []

        # Keywords that indicate section headers
        section_keywords = [
            "TOWERS", "TURRETS", "ENEMIES", "WAVES", "PRESTIGE",
            "UPGRADES", "ABILITIES", "CONTROLS", "TIPS", "RESEARCH",
            "PULSE", "PLASMA", "CRYO", "TEMPORAL", "SINGULARITY",
            "SCATTER", "LASER", "MOAT"
        ]

        for page in pages:
            text = self.clean_ocr_text(page.get("content", ""))
            lines = text.split('\n')

            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # Check if this is a section header
                upper_line = line.upper()
                is_header = any(kw in upper_line for kw in section_keywords) and len(line) < 50

                if is_header:
                    # Save current section
                    if current_content:
                        sections[current_section] = '\n'.join(current_content)
                    current_section = line
                    current_content = []
                else:
                    current_content.append(line)

        # Save final section
        if current_content:
            sections[current_section] = '\n'.join(current_content)

        return sections

    def generate_markdown(self, pages: list[dict]) -> str:
        """Generate markdown documentation from scraped pages."""
        sections = self.extract_sections(pages)

        lines = [
            "# TurretDefense Game Mechanics",
            "",
            "_This documentation was automatically generated via OCR from the in-game wiki._",
            "",
        ]

        # If no clear sections, just dump all content
        if len(sections) <= 1:
            lines.append("## Raw OCR Content")
            lines.append("")
            for page in pages:
                content = self.clean_ocr_text(page.get("content", ""))
                if content:
                    lines.append(f"### Page {page['page_num']}")
                    lines.append("")
                    lines.append(content)
                    lines.append("")
        else:
            # Output organized sections
            for section, content in sections.items():
                lines.append(f"## {section}")
                lines.append("")
                lines.append(content)
                lines.append("")

        # Add screenshot references
        lines.append("---")
        lines.append("")
        lines.append("## Screenshot References")
        lines.append("")
        for page in pages:
            lines.append(f"- Page {page['page_num']}: `{page['screenshot_path']}`")

        return '\n'.join(lines)

    async def run(self, output_path: Optional[str] = None) -> str:
        """Run the full wiki scraping process."""
        try:
            await self.start(headless=False)

            # Give user time to interact if needed (e.g., for login popups)
            await asyncio.sleep(3)

            pages = await self.scrape_all_pages()

            markdown = self.generate_markdown(pages)

            if output_path:
                Path(output_path).parent.mkdir(parents=True, exist_ok=True)
                Path(output_path).write_text(markdown)
                logger.info(f"Saved documentation to {output_path}")

            return markdown

        finally:
            await self.browser.close()

    async def close(self) -> None:
        """Close browser."""
        await self.browser.close()


async def main():
    """Main entry point for wiki scraping."""
    import sys

    output_path = sys.argv[1] if len(sys.argv) > 1 else "/home/eyi/td/docs/GAME_MECHANICS.md"

    scraper = WikiScraper()
    markdown = await scraper.run(output_path)

    print("\n=== Generated Documentation ===\n")
    print(markdown)


if __name__ == "__main__":
    asyncio.run(main())
