"""Small deterministic library API."""


def area(width: float, height: float) -> float:
    if width <= 0 or height <= 0:
        raise ValueError("dimensions must be positive")
    return width * height
