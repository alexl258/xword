#!/usr/bin/env python3
from playwright.async_api import async_playwright
from html.parser import HTMLParser
import asyncio
import os
import json
import time

PUZZLES = {
    "mini":  "https://www.nytimes.com/crosswords/game/mini",
    "midi":  "https://www.nytimes.com/crosswords/game/midi",
    "daily": "https://www.nytimes.com/crosswords/game/daily",
}
OUTPUT_DIR = "output"
SCRAPE_TIMEOUT_SECONDS = 30


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return "".join(self.parts)


def extract_text(parts: list[dict]) -> str:
    text = []
    for part in parts:
        if "plain" in part:
            text.append(part["plain"])
        elif "formatted" in part:
            parser = TextExtractor()
            parser.feed(part["formatted"])
            text.append(parser.text())
    return "".join(text)


def parse(api_data: dict) -> dict:
    body = api_data["body"][0]
    dims = body["dimensions"]
    raw_cells = body["cells"]
    raw_clues = body["clues"]
    # Some themed squares deliberately have no answer (a blank is valid).
    # Clue membership, rather than an answer field, identifies playable cells.
    playable_cells = {i for clue in raw_clues for i in clue["cells"]}

    cells = []
    for i, cell in enumerate(raw_cells):
        cells.append({
            "index": i,
            "row": i // dims["width"],
            "col": i % dims["width"],
            "answer": cell.get("answer", "" if i in playable_cells else None),
            "label": cell.get("label"),
            "type": cell.get("type", 1),
            "is_block": i not in playable_cells and "answer" not in cell,
        })

    grid = [[None] * dims["width"] for _ in range(dims["height"])]
    for cell in cells:
        grid[cell["row"]][cell["col"]] = cell

    clues = {"across": [], "down": []}
    for clue in raw_clues:
        direction = clue["direction"].lower()
        answer = "".join(raw_cells[i].get("answer", "") for i in clue["cells"])
        clues[direction].append({
            "number": int(clue["label"]),
            "clue": extract_text(clue["text"]),
            "answer": answer,
            "cells": clue["cells"],
        })

    result = {
        "size": {"rows": dims["height"], "cols": dims["width"]},
        "grid": grid,
        "clues": clues,
    }
    # Overlay references are one-based indexes into the puzzle's assets.
    # The transparent image spans the whole grid, including themed squares.
    overlay_index = body.get("overlays", {}).get("beforeStart")
    assets = api_data.get("assets", [])
    if isinstance(overlay_index, int) and 1 <= overlay_index <= len(assets):
        result["overlay"] = assets[overlay_index - 1]["uri"]
    return result


async def scrape_one(page, name: str, url: str) -> dict | None:
    api_data = asyncio.get_running_loop().create_future()

    async def handle_response(response):
        if api_data.done():
            return
        if "svc/crosswords/v" in response.url and response.url.endswith(".json"):
            try:
                data = await response.json()
                if "body" in data and not api_data.done():
                    api_data.set_result(data)
                    print(f"[{name}] Intercepted: {response.url}")
            except Exception:
                pass

    page.on("response", handle_response)
    try:
        async with asyncio.timeout(SCRAPE_TIMEOUT_SECONDS):
            await page.goto(url, wait_until="commit")
            return parse(await api_data)
    except Exception as exc:
        print(f"[{name}] Unable to scrape — {type(exc).__name__}: {exc}")
        return None
    finally:
        page.remove_listener("response", handle_response)
        if not api_data.done():
            api_data.cancel()


async def scrape_all():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    started = time.perf_counter()

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        context = await browser.new_context()

        async def scrape_and_save(name, url):
            print(f"\nScraping {name}...")
            page = await context.new_page()
            try:
                data = await scrape_one(page, name, url)
            finally:
                await page.close()
            if data:
                path = os.path.join(OUTPUT_DIR, f"{name}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                print(f"[{name}] Saved to {path}")

        try:
            await asyncio.gather(*(scrape_and_save(name, url) for name, url in PUZZLES.items()))
        finally:
            await browser.close()

    print(f"\nScraping finished in {time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    asyncio.run(scrape_all())
