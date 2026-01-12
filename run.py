#!/usr/bin/env python3
"""Entry point for the TurretDefense bot."""

import asyncio
import sys

from src.turret_bot.bot import TurretBot


async def run_wiki_scraper():
    """Run the wiki scraper to document game mechanics."""
    from src.turret_bot.wiki_scraper import WikiScraper

    output_path = "/home/eyi/td/docs/GAME_MECHANICS.md"
    if len(sys.argv) > 2:
        output_path = sys.argv[2]

    scraper = WikiScraper()
    try:
        markdown = await scraper.run(output_path)
        print("\n=== Documentation Generated ===")
        print(f"Output: {output_path}")
        print(f"Pages scraped: {len(scraper.pages)}")
    except Exception as e:
        print(f"Error: {e}")
        raise


async def main():
    """Run the bot."""
    mode = sys.argv[1] if len(sys.argv) > 1 else "run"

    if mode == "wiki":
        await run_wiki_scraper()
        return

    # Default to headless=True for servers without display
    headless = "--visible" not in sys.argv
    bot = TurretBot(tick_rate=0.5, headless=headless)

    if mode == "calibrate":
        await bot.calibrate()
    else:
        try:
            await bot.start()
            await bot.run()
        finally:
            await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
