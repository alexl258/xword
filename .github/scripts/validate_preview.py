import json
from pathlib import Path


def validate_puzzle(path: Path) -> None:
    puzzle = json.loads(path.read_text(encoding="utf-8"))
    rows = puzzle["size"]["rows"]
    cols = puzzle["size"]["cols"]
    grid = puzzle["grid"]
    if rows < 1 or cols < 1 or len(grid) != rows or any(len(row) != cols for row in grid):
        raise ValueError("grid does not match the puzzle dimensions")
    if not any(not cell["is_block"] and cell["answer"] for row in grid for cell in row):
        raise ValueError("grid has no playable cells")
    for direction in ("across", "down"):
        clues = puzzle["clues"][direction]
        if not isinstance(clues, list) or not clues:
            raise ValueError(f"missing {direction} clues")
        for clue in clues:
            cells = clue["cells"]
            if not cells or any(type(index) is not int or not 0 <= index < rows * cols for index in cells):
                raise ValueError(f"invalid cells for {direction} clue {clue['number']}")


if __name__ == "__main__":
    for name in ("mini", "midi", "daily"):
        path = Path("output") / f"{name}.json"
        try:
            validate_puzzle(path)
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise SystemExit(f"{path}: {error}") from error
        print(f"Validated {path}")
