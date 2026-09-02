"""Универсальный запуск The Time Capsule — Linux / macOS / Windows.

Делает всё вместо вас: при необходимости создаёт .venv, ставит зависимости,
наполняет базу демо-данными (если она пуста) и поднимает uvicorn.

Запуск из корня проекта:

    python run.py                 # http://localhost:8000
    python run.py --port 8080
    python run.py --dev           # autoreload + CORS для локальной отладки
    python run.py --reset-db      # стереть базу и демо-данные
    python run.py --no-seed       # не наполнять базу
    python run.py --no-browser    # не открывать браузер

Флаги pip/python намеренно не требуют ручной активации venv: на Windows путь
внутри виртуального окружения — `.venv\\Scripts\\python.exe`, а не `.venv/bin/python`.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
DB_FILE = BASE_DIR / "data" / "capsules.db"
IMPORT_CHECK = "import fastapi, sqlalchemy, pydantic_settings, cryptography, argon2, jwt"


def _fix_console_encoding() -> None:
    """Windows-консоль в cp866/cp1251 иначе падает на кириллице в логах."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            pass


def venv_python(venv_dir: Path) -> Path:
    """Путь к интерпретатору внутри venv с учётом ОС."""
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def create_venv() -> Path:
    print(f"→ Создаю виртуальное окружение в {VENV_DIR.name}/ ...")
    subprocess.check_call([sys.executable, "-m", "venv", str(VENV_DIR)])
    python = venv_python(VENV_DIR)
    if not python.exists():
        sys.exit(
            "venv создался без pip (типично для Microsoft Store сборки Python).\n"
            "Установите Python с python.org или выполните:\n"
            f"  {sys.executable} -m ensurepip --upgrade --altinstall"
        )
    return python


def install_deps(python: Path) -> None:
    print("→ Ставлю зависимости из requirements.txt ...")
    subprocess.check_call([str(python), "-m", "pip", "install", "--upgrade", "pip", "-q"])
    subprocess.check_call(
        [str(python), "-m", "pip", "install", "-r", str(BASE_DIR / "requirements.txt"), "-q"]
    )


def resolve_python() -> Path:
    """Возвращает интерпретатор, в котором стоит окружение проекта (.venv)."""
    _fix_console_encoding()

    python = venv_python(VENV_DIR)
    if python.exists():
        check = subprocess.run(
            [str(python), "-c", IMPORT_CHECK], capture_output=True, text=True
        )
        if check.returncode == 0:
            return python
        print("→ В .venv не хватает пакетов, досстанавливаю ...")
        install_deps(python)
        return python

    try:
        python = create_venv()
    except Exception as exc:  # noqa: BLE001
        print(f"→ Не удалось создать .venv ({exc}) — работаю в текущем интерпретаторе")
        return Path(sys.executable)
    install_deps(python)
    return python


def run(python: Path, *args: str) -> None:
    subprocess.check_call([str(python), *args], cwd=str(BASE_DIR))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Запуск The Time Capsule")
    parser.add_argument("--host", default="127.0.0.1", help="адрес (0.0.0.0 — доступен из сети)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--dev", action="store_true", help="autoreload + IMMORTALITY_DEBUG=1")
    parser.add_argument("--seed", action="store_true", help="перезаписать демо-данными")
    parser.add_argument("--no-seed", action="store_true", help="не трогать базу")
    parser.add_argument("--reset-db", action="store_true", help="удалить data/ и начать с нуля")
    parser.add_argument("--no-browser", action="store_true", help="не открывать браузер")
    return parser.parse_args()


def reset_db() -> None:
    data_dir = BASE_DIR / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir, ignore_errors=True)
        print("→ Каталог data/ удалён")


def open_browser_later(host: str, port: int) -> None:
    url = f"http://{'localhost' if host in ('0.0.0.0', '127.0.0.1') else host}:{port}"

    def worker() -> None:
        time.sleep(2.0)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def main() -> None:
    args = parse_args()
    os.chdir(BASE_DIR)

    if args.reset_db:
        reset_db()

    python = resolve_python()

    if args.seed:
        run(python, "seed_demo.py", "--reset")
    elif not args.no_seed and not DB_FILE.exists():
        print("→ База пуста — наполняю демо-данными")
        run(python, "seed_demo.py")

    if args.dev:
        os.environ["IMMORTALITY_DEBUG"] = "1"

    host = "0.0.0.0" if os.environ.get("ARENA_PREVIEW") else args.host
    cmd = [str(python), "-m", "uvicorn", "app.main:app", "--host", host, "--port", str(args.port)]
    if args.dev:
        cmd.append("--reload")

    print(f"\n  The Time Capsule → http://localhost:{args.port}   (Ctrl+C — остановить)\n")
    if not args.no_browser:
        open_browser_later(host, args.port)

    try:
        subprocess.check_call(cmd, cwd=str(BASE_DIR))
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
