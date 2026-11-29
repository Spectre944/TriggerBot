"""
Область захвата экрана из текста.

Поддерживаемые форматы (пробелы и регистр не важны):
    100,200,400,300          x, y, w, h
    100 200 400 300          то же через пробелы
    400x300+100+200          WxH+X+Y (как geometry в X11)
    100,200-500,500          два угла: x1,y1 - x2,y2
    center 200x200           квадрат/прямоугольник по центру экрана
    center 200               то же, квадрат 200x200
    200x200                  без координат — тоже по центру
    full                     весь экран
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_NUM = r"(-?\d+)"


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    def __str__(self) -> str:
        return f"{self.x},{self.y},{self.w},{self.h}"

    def describe(self) -> str:
        cx, cy = self.center
        return f"x={self.x} y={self.y}  {self.w}×{self.h}  центр ({cx}, {cy})"


def parse_region(text: str, screen_w: int, screen_h: int, clamp: bool = True) -> Region:
    """Разбирает текст в Region. Бросает ValueError с понятным сообщением."""
    s = text.strip().lower().replace("×", "x").replace("х", "x")  # кириллическая «х» тоже
    if not s:
        raise ValueError("Пустая строка")

    def centered(w: int, h: int) -> Region:
        return Region((screen_w - w) // 2, (screen_h - h) // 2, w, h)

    if s in ("full", "fullscreen", "весь", "экран"):
        r = Region(0, 0, screen_w, screen_h)
    elif m := re.fullmatch(rf"(?:center|центр)\s+{_NUM}(?:\s*x\s*{_NUM})?", s):
        w = int(m[1])
        h = int(m[2]) if m[2] else w
        r = centered(w, h)
    elif m := re.fullmatch(rf"{_NUM}\s*x\s*{_NUM}", s):
        r = centered(int(m[1]), int(m[2]))
    elif m := re.fullmatch(rf"{_NUM}\s*x\s*{_NUM}\s*([+-]\d+)\s*([+-]\d+)", s):
        r = Region(int(m[3]), int(m[4]), int(m[1]), int(m[2]))
    elif m := re.fullmatch(rf"{_NUM}\s*[,; ]\s*{_NUM}\s*-\s*{_NUM}\s*[,; ]\s*{_NUM}", s):
        x1, y1, x2, y2 = map(int, m.groups())
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        r = Region(x1, y1, x2 - x1, y2 - y1)
    elif m := re.fullmatch(rf"{_NUM}\s*[,; ]\s*{_NUM}\s*[,; ]\s*{_NUM}\s*[,; ]\s*{_NUM}", s):
        r = Region(*map(int, m.groups()))
    else:
        raise ValueError(
            "Не понял формат. Примеры: «100,200,400,300», «400x300+100+200», "
            "«100,200-500,500», «center 200x200»"
        )

    if r.w < 8 or r.h < 8:
        raise ValueError(f"Слишком маленькая область: {r.w}×{r.h} (минимум 8×8)")

    if clamp:
        x = min(max(0, r.x), max(0, screen_w - 8))
        y = min(max(0, r.y), max(0, screen_h - 8))
        w = min(r.w - (x - r.x) if x > r.x else r.w, screen_w - x)
        h = min(r.h - (y - r.y) if y > r.y else r.h, screen_h - y)
        r = Region(x, y, w, h)
    elif r.x < 0 or r.y < 0 or r.x + r.w > screen_w or r.y + r.h > screen_h:
        raise ValueError(f"Область {r} выходит за экран {screen_w}×{screen_h}")
    return r
