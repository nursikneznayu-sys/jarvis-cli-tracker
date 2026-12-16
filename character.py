"""Модель персонажа для локального CLI-трекера привычек Jarvis.

Вся статистика хранится в character.json рядом с этим модулем.
Модуль использует только стандартную библиотеку Python.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_DATA_PATH = Path(__file__).with_name("character.json")
DIFFICULTY_XP = {"easy": 10, "medium": 20, "hard": 35}


class AlreadyCompleted(Exception):
    """Привычка уже выполнена в указанную дату."""


class UnknownHabit(Exception):
    """Привычка с таким идентификатором не найдена."""


class Character:
    """Персонаж: уровень, опыт, серия дней и список привычек."""

    def __init__(self, path: str | Path = DEFAULT_DATA_PATH) -> None:
        self.path = Path(path)
        self.data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            raise FileNotFoundError(f"Файл состояния не найден: {self.path}")
        with self.path.open(encoding="utf-8") as stream:
            data = json.load(stream)
        required = ("name", "level", "xp", "xp_to_next", "total_xp", "streak", "habits")
        for key in required:
            if key not in data:
                raise ValueError(f"В {self.path} отсутствует поле {key!r}")
        return data

    def save(self) -> None:
        """Атомарная запись: при сбое исходный файл не повреждается."""
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(self.data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(self.path)

    def add_xp(self, amount: int) -> dict[str, int]:
        """Начислить опыт и перевести персонажа на новые уровни."""
        if amount <= 0:
            raise ValueError("Количество XP должно быть положительным")
        self.data["xp"] += amount
        self.data["total_xp"] += amount
        levels_gained = 0
        while self.data["xp"] >= self.data["xp_to_next"]:
            self.data["xp"] -= self.data["xp_to_next"]
            self.data["level"] += 1
            levels_gained += 1
            self.data["xp_to_next"] = int(self.data["xp_to_next"] * 1.25)
        return {"levels_gained": levels_gained, "level": self.data["level"]}

    def _find_habit(self, habit_id: str) -> dict[str, Any]:
        for habit in self.data["habits"]:
            if habit["id"] == habit_id:
                return habit
        raise UnknownHabit(f"Привычка '{habit_id}' не найдена")

    @staticmethod
    def _slug(name: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")
        return slug or "habit"

    def add_habit(self, name: str, difficulty: str = "medium") -> dict[str, Any]:
        """Добавить привычку; id выводится из латинского названия."""
        if difficulty not in DIFFICULTY_XP:
            raise ValueError(f"Сложность должна быть одной из: {', '.join(DIFFICULTY_XP)}")
        base = self._slug(name)
        habit_id = base
        existing = {habit["id"] for habit in self.data["habits"]}
        suffix = 2
        while habit_id in existing:
            habit_id = f"{base}-{suffix}"
            suffix += 1
        habit = {
            "id": habit_id,
            "name": name.strip(),
            "difficulty": difficulty,
            "xp": DIFFICULTY_XP[difficulty],
            "history": [],
        }
        self.data["habits"].append(habit)
        self.save()
        return habit

    def _update_streak(self, today: date) -> None:
        last = self.data.get("last_active")
        if not last:
            self.data["streak"] = 1
        else:
            previous = date.fromisoformat(last)
            if previous == today:
                pass  # several habits per day do not increase the streak
            elif previous == today - timedelta(days=1):
                self.data["streak"] += 1
            else:
                self.data["streak"] = 1
        self.data["last_active"] = today.isoformat()

    def complete_habit(self, habit_id: str, when: date | None = None) -> dict[str, Any]:
        """Отметить выполнение: XP начисляется не более одного раза в день."""
        habit = self._find_habit(habit_id)
        today = when or date.today()
        marker = today.isoformat()
        if marker in habit["history"]:
            raise AlreadyCompleted(f"'{habit['name']}' уже отмечена {marker}")
        habit["history"].append(marker)
        self._update_streak(today)
        progress = self.add_xp(int(habit["xp"]))
        self.save()
        return {
            "habit": habit["name"],
            "xp": int(habit["xp"]),
            "streak": self.data["streak"],
            **progress,
        }

    def status(self, today: date | None = None) -> dict[str, Any]:
        """Сводка для вывода в терминале."""
        today = today or date.today()
        marker = today.isoformat()
        habits = [
            {
                "id": habit["id"],
                "name": habit["name"],
                "difficulty": habit["difficulty"],
                "xp": habit["xp"],
                "done_today": marker in habit["history"],
                "completed_total": len(habit["history"]),
            }
            for habit in self.data["habits"]
        ]
        return {
            "name": self.data["name"],
            "class": self.data.get("class", "Исследователь"),
            "level": self.data["level"],
            "xp": self.data["xp"],
            "xp_to_next": self.data["xp_to_next"],
            "total_xp": self.data["total_xp"],
            "streak": self.data["streak"],
            "focus_minutes": self.data.get("focus_minutes", 0),
            "habits": habits,
        }
