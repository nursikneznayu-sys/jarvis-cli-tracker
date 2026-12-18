"""Jarvis — локальный CLI-трекер привычек с RPG-прокачкой.

Запуск: python jarvis.py status
Справка: python jarvis.py --help
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from character import AlreadyCompleted, Character, DIFFICULTY_XP, UnknownHabit
from focus import FocusTracker

ROOT = Path(__file__).resolve().parent


def build_parser() -> argparse.ArgumentParser:
    """Собрать парсер аргументов командной строки.

    Подкоманды соответствуют разделам README: status, habits, add, check и focus.
    """
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="Локальный трекер привычек: привычки, серии дней и RPG-прокачка.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="показать карточку персонажа")
    commands.add_parser("habits", help="список привычек и их id")

    add = commands.add_parser("add", help="добавить привычку")
    add.add_argument("name", help="название привычки")
    add.add_argument(
        "-d",
        "--difficulty",
        choices=list(DIFFICULTY_XP),
        default="medium",
        help="сложность определяет награду в XP",
    )

    check = commands.add_parser("check", help="отметить выполнение привычки")
    check.add_argument("habit_id", help="идентификатор из команды 'habits'")

    focus = commands.add_parser("focus", help="управление фокус-сессиями")
    focus_commands = focus.add_subparsers(dest="focus_command", required=True)

    start = focus_commands.add_parser("start", help="запустить таймер")
    start.add_argument("label", nargs="?", default="Без названия", help="метка сессии")

    focus_commands.add_parser("stop", help="остановить таймер и получить XP")

    log = focus_commands.add_parser("log", help="записать сессию вручную")
    log.add_argument("minutes", type=int, help="длительность в минутах")
    log.add_argument("label", nargs="?", default="Без названия", help="метка сессии")

    return parser


def _print_status(character: Character) -> None:
    """Вывести карточку персонажа: уровень, XP, серию, фокус и привычки."""
    info = character.status()
    print(f"{info['name']} — {info['class']}, уровень {info['level']}")
    print(f"XP: {info['xp']}/{info['xp_to_next']} (всего {info['total_xp']})")
    print(f"Серия дней: {info['streak']} | Фокус: {info['focus_minutes']} мин")
    print("Привычки:")
    for habit in info["habits"]:
        mark = "[x]" if habit["done_today"] else "[ ]"
        print(
            f"  {mark} {habit['id']:<18} {habit['name']:<28} "
            f"+{habit['xp']} XP ({habit['difficulty']})"
        )


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI.

    Возвращает 0 при успехе и 1, если команда завершилась доменной ошибкой
    (например, привычка уже отмечена или файл состояния не найден).
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)

    try:
        character = Character(ROOT / "character.json")
        tracker = FocusTracker(character)

        if args.command == "status":
            _print_status(character)
        elif args.command == "habits":
            for habit in character.data["habits"]:
                print(f"{habit['id']:<18} {habit['name']:<28} +{habit['xp']} XP")
        elif args.command == "add":
            habit = character.add_habit(args.name, args.difficulty)
            print(f"Добавлена привычка '{habit['name']}' (id: {habit['id']}, +{habit['xp']} XP)")
        elif args.command == "check":
            result = character.complete_habit(args.habit_id)
            level_up = (
                f" Новый уровень: {result['level']}!" if result["levels_gained"] else ""
            )
            print(
                f"+{result['xp']} XP за '{result['habit']}'. "
                f"Серия: {result['streak']} дн.{level_up}"
            )
        elif args.command == "focus" and args.focus_command == "start":
            session = tracker.start(args.label)
            print(f"Таймер запущен: {session['label']} ({session['started_at']})")
        elif args.command == "focus" and args.focus_command == "stop":
            result = tracker.stop()
            if result is None:
                print("Активной сессии нет.")
            else:
                print(
                    f"Сессия '{result['label']}': {result['minutes']} мин, "
                    f"+{result['xp']} XP"
                )
        elif args.command == "focus" and args.focus_command == "log":
            result = tracker.log_session(args.minutes, args.label)
            print(f"Записано: {result['minutes']} мин, +{result['xp']} XP")
    except (AlreadyCompleted, UnknownHabit, RuntimeError, ValueError, FileNotFoundError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
