"""Тесты основной логики на временных файлах, без изменения реальных данных.

Запуск: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from character import AlreadyCompleted, Character, UnknownHabit  # noqa: E402
from focus import FocusTracker  # noqa: E402

FIXTURE = {
    "schema_version": 1,
    "name": "Тест",
    "class": "Исследователь",
    "level": 1,
    "xp": 0,
    "xp_to_next": 100,
    "total_xp": 0,
    "streak": 0,
    "last_active": None,
    "focus_minutes": 0,
    "habits": [
        {"id": "test", "name": "Тестовая привычка", "difficulty": "medium", "xp": 20, "history": []}
    ],
}


class CharacterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "character.json"
        self.path.write_text(json.dumps(FIXTURE, ensure_ascii=False), encoding="utf-8")
        self.character = Character(self.path)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_add_xp_levels_up_and_keeps_remainder(self) -> None:
        result = self.character.add_xp(125)
        self.assertEqual(result, {"levels_gained": 1, "level": 2})
        self.assertEqual(self.character.data["xp"], 25)
        self.assertEqual(self.character.data["total_xp"], 125)
        self.assertEqual(self.character.data["xp_to_next"], 125)

    def test_complete_habit_only_once_per_day(self) -> None:
        today = datetime.now().date()
        first = self.character.complete_habit("test", today)
        self.assertEqual(first["xp"], 20)
        self.assertEqual(first["streak"], 1)
        with self.assertRaises(AlreadyCompleted):
            self.character.complete_habit("test", today)
        self.assertEqual(self.character.data["total_xp"], 20)

    def test_streak_grows_and_resets(self) -> None:
        today = datetime.now().date()
        self.character.complete_habit("test", today - timedelta(days=2))
        self.character.complete_habit("test", today - timedelta(days=1))
        self.assertEqual(self.character.data["streak"], 2)
        self.character.complete_habit("test", today)
        self.assertEqual(self.character.data["streak"], 3)
        # Имитируем долгий пропуск: очищаем историю, чтобы отметить привычку повторно.
        self.character.data["habits"][0]["history"].clear()
        self.character.data["last_active"] = (today - timedelta(days=10)).isoformat()
        self.character.complete_habit("test", today)
        self.assertEqual(self.character.data["streak"], 1)

    def test_add_habit_generates_unique_id(self) -> None:
        first = self.character.add_habit("Read", "easy")
        second = self.character.add_habit("Read", "hard")
        self.assertEqual((first["id"], second["id"]), ("read", "read-2"))
        self.assertEqual(second["xp"], 35)

    def test_unknown_habit_raises(self) -> None:
        with self.assertRaises(UnknownHabit):
            self.character.complete_habit("missing")


class FocusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.character_path = Path(self.temporary.name) / "character.json"
        self.character_path.write_text(json.dumps(FIXTURE, ensure_ascii=False), encoding="utf-8")
        self.character = Character(self.character_path)
        self.log_path = Path(self.temporary.name) / "focus_log.json"
        self.tracker = FocusTracker(self.character, self.log_path)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_log_session_awards_xp_and_tracks_minutes(self) -> None:
        result = self.tracker.log_session(60, "Работа над отчётом")
        self.assertEqual(result["xp"], 40)
        self.assertEqual(self.character.data["focus_minutes"], 60)
        self.assertEqual(self.character.data["total_xp"], 40)
        self.assertEqual(len(self.tracker.log["sessions"]), 1)

    def test_start_and_stop_compute_duration(self) -> None:
        frozen = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc)
        with patch.object(FocusTracker, "_now", return_value=frozen):
            self.tracker.start("Помодоро")
        with patch.object(FocusTracker, "_now", return_value=frozen + timedelta(minutes=25)):
            result = self.tracker.stop()
        self.assertEqual(result["minutes"], 25)
        self.assertEqual(result["xp"], 17)
        self.assertIsNone(self.tracker.log["active"])

    def test_reject_negative_duration(self) -> None:
        with self.assertRaises(ValueError):
            self.tracker.log_session(0)


if __name__ == "__main__":
    unittest.main()
