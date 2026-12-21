"""Снимок SQLite, в том числе при запущенном сервере."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


def backup(source, output):
    if not source.is_file():
        raise FileNotFoundError(f"База не найдена. Проверьте путь {source}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.touch(exist_ok=False)
    try:
        with (
            closing(sqlite3.connect(source)) as src,
            closing(sqlite3.connect(output)) as dest,
        ):
            src.backup(dest)
            # Авторизация со старой cookie после восстановления недопустима.
            dest.execute("DELETE FROM sessions")
            dest.commit()
            if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Ошибка целостности копии")
    except Exception:
        output.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Резервное копирование BankFlow")
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        backup(args.source, args.output)
    except (OSError, ValueError, sqlite3.Error) as exc:
        cli.error(str(exc))
    print("Копия создана", args.output)
