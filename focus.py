"""Учёт фокус-сессий и начисление XP за время собранной работы.

История сессий хранится в focus_log.json, суммарные минуты и XP —
в character.json через объект Character.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from character import Character

DEFAULT_LOG_PATH = Path(__file__).with_name("focus_log.json")
XP_PER_HOUR = 40
MIN_SESSION_MINUTES = 1


class FocusTracker:
    """Таймер фокус-сессий: start -> stop или мгновенный log."""

    def __init__(self, character: Character, path: str | Path = DEFAULT_LOG_PATH) -> None:
        self.character = character
        self.path = Path(path)
        self.log: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"sessions": [], "active": None}
        with self.path.open(encoding="utf-8") as stream:
            data = json.load(stream)
        data.setdefault("sessions", [])
        data.setdefault("active", None)
        return data

    def _save(self) -> None:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(self.log, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(self.path)

    @staticmethod
    def _now() -> datetime:
        return datetime.now().astimezone()

    def start(self, label: str = "Без названия") -> dict[str, str]:
        """Запустить сессию. Одновременно может быть только одна."""
        if self.log["active"] is not None:
            raise RuntimeError("Уже есть активная сессия: сначала выполните 'focus stop'")
        started_at = self._now().isoformat(timespec="seconds")
        self.log["active"] = {"label": label, "started_at": started_at}
        self._save()
        return {"label": label, "started_at": started_at}

    def stop(self) -> dict[str, Any] | None:
        """Закрыть активную сессию и начислить XP за её длительность."""
        active = self.log["active"]
        if active is None:
            return None
        started = datetime.fromisoformat(active["started_at"])
        minutes = max(
            MIN_SESSION_MINUTES,
            round((self._now() - started).total_seconds() / 60),
        )
        self.log["active"] = None
        self._save()
        return self.log_session(minutes, active["label"])

    def log_session(self, minutes: int, label: str = "Без названия") -> dict[str, Any]:
        """Добавить завершённую сессию вручную."""
        if minutes < MIN_SESSION_MINUTES:
            raise ValueError("Сессия должна длиться хотя бы 1 минуту")
        xp = max(1, round(minutes / 60 * XP_PER_HOUR))
        session = {
            "label": label,
            "minutes": minutes,
            "xp": xp,
            "finished_at": self._now().isoformat(timespec="seconds"),
        }
        self.log["sessions"].append(session)
        self.character.data["focus_minutes"] = (
            self.character.data.get("focus_minutes", 0) + minutes
        )
        progress = self.character.add_xp(xp)
        self.character.save()
        self._save()
        return {**session, **progress}
