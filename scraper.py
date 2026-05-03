#!/usr/bin/env python3
from playwright.sync_api import sync_playwright
import os
import json

PUZZLES = {
    "mini":  "https://www.nytimes.com/crosswords/game/mini",
    "midi":  "https://www.nytimes.com/crosswords/game/midi",
    "daily": "https://www.nytimes.com/crosswords/game/daily",
}
OUTPUT_DIR = "output"


def parse(api_data: dict) -> dict:
    body = api_data["body"][0]
    dims = body["dimensions"]
    raw_cells = body["cells"]
    raw_clues = body["clues"]

    cells = []
    for i, cell in enumerate(raw_cells):
        cells.append({
            "index": i,
            "row": i // dims["width"],
            "col": i % dims["width"],
            "answer": cell.get("answer"),
            "label": cell.get("label"),
            "type": cell.get("type", 1),
            "is_block": "answer" not in cell,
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
            "clue": clue["text"][0]["plain"],
            "answer": answer,
            "cells": clue["cells"],
        })

    return {
        "size": {"rows": dims["height"], "cols": dims["width"]},
        "grid": grid,
        "clues": clues,
    }


def scrape_one(page, name: str, url: str) -> dict | None:
    api_data = None

    def handle_response(response):
        nonlocal api_data
        if api_data:
            return
        if "svc/crosswords/v" in response.url and response.url.endswith(".json"):
            try:
                data = response.json()
                if "body" in data:
                    api_data = data
                    print(f"[{name}] Intercepted: {response.url}")
            except Exception:
                pass

    page.on("response", handle_response)
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_timeout(5000)
    page.remove_listener("response", handle_response)

    if not api_data:
        print(f"[{name}] No API response intercepted — skipping")
        return None

    return parse(api_data)


def scrape_all():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()

        for name, url in PUZZLES.items():
            print(f"\nScraping {name}...")
            data = scrape_one(page, name, url)
            if data:
                path = os.path.join(OUTPUT_DIR, f"{name}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                print(f"[{name}] Saved to {path}")

        browser.close()


if __name__ == "__main__":
    scrape_all()
