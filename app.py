"""Запуск из терминала IDE: python app.py"""

import argparse
import sqlite3
import sys
import webbrowser
from pathlib import Path

from bank.server import create_server


def main():
    # Сохраняем читаемый вывод и при запуске с перенаправлением в Windows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="BankFlow — цифровизация процессов банка"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Порт сервера (по умолчанию 8000)"
    )
    parser.add_argument(
        "--empty", action="store_true", help="Отдельная база без примеров"
    )
    parser.add_argument("--db", type=Path, help="Свой файл SQLite")
    parser.add_argument("--open", action="store_true", help="Открыть в браузере")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Номер порта должен быть от 0 до 65535.")
    name = "work.sqlite3" if args.empty else "demo.sqlite3"
    path = args.db or Path(__file__).resolve().parent / "data" / name
    try:
        with create_server(path, port=args.port, demo=not args.empty) as server:
            print(f"BankFlow  http://127.0.0.1:{server.server_port}/", flush=True)
            print(f"SQLite   {path.resolve()}\nОстановка: Ctrl+C", flush=True)
            if args.open:
                webbrowser.open(f"http://127.0.0.1:{server.server_port}/")
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен.")
    except (OSError, sqlite3.Error) as exc:
        parser.exit(
            1, f"Ошибка запуска: {exc}\nЕсли порт занят: python app.py --port 8080\n"
        )


if __name__ == "__main__":
    main()
