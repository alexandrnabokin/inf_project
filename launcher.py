"""One local instance of AI Kitchen. The batch file selects CPython 3.11."""
import json
import os
from pathlib import Path
import socket
import subprocess as sp
import sys
import time
from urllib.request import build_opener, ProxyHandler
import webbrowser

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ.update(NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost",
                  PYTHONUTF8="1", AI_KITCHEN_API_URL="http://127.0.0.1:8000")
local = build_opener(ProxyHandler({}))
ui = "http://127.0.0.1:8501"
api = os.environ["AI_KITCHEN_API_URL"]


def install():
    if sys.version_info[:2] != (3, 11) or sys.maxsize < 2**32 or sys.platform != "win32":
        raise RuntimeError("Нужен Python 3.11 x64 для Windows. Проверьте py -3.11 --version")
    python = ROOT / ".venv/Scripts/python.exe"
    if not python.exists():
        print("Подготовка окружения Python 3.11…", flush=True)
        sp.run([sys.executable, "-m", "venv", ".venv"], check=True)
    marker = ROOT / ".venv/installed.txt"
    spec = Path("requirements.txt").read_bytes()
    if not marker.exists() or marker.read_bytes() != spec:
        print("Установка библиотек из папки wheels…", flush=True)
        sp.run([python, "-m", "pip", "--disable-pip-version-check", "install",
                "--no-index", "--only-binary=:all:", "--find-links=./wheels",
                "-r", "requirements.txt"], check=True)
        sp.run([python, "-m", "pip", "check"], check=True)
        marker.write_bytes(spec)
    return python


def check_model():
    try:
        with local.open("http://127.0.0.1:11434/api/tags", timeout=4) as r:
            models = json.load(r)["models"]
        if any(m.get("name") == "qwen2.5vl:7b" for m in models):
            print("Ollama отвечает. Модель qwen2.5vl:7b найдена. Проверьте фото в приложении.")
            return
        print("Модель qwen2.5vl:7b отсутствует в списке Ollama. Проверьте ollama list.")
    except (OSError, ValueError, KeyError, TypeError):
        print("Ollama не отвечает. Запустите Ollama из меню Пуск и повторите загрузку фото.")
    print("Ручной подбор доступен без модели.")


def wait_for(url, children):
    for _ in range(120):
        if any(p.poll() is not None for p in children):
            raise RuntimeError("Сервис завершился. Проверьте сообщения выше.")
        try:
            with local.open(url, timeout=1) as r:
                if r.status == 200:
                    return
        except OSError:
            pass
        time.sleep(.25)
    raise RuntimeError("Нет ответа от " + url)


def run(python, browser=True):
    for port in (8000, 8501):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError as exc:
                raise RuntimeError(f"Порт {port} занят. Проверьте, открыт ли уже AI Kitchen.") from exc
    check_model()
    children = []
    try:
        children.append(sp.Popen([python, "-m", "uvicorn", "main:app", "--host",
                                  "127.0.0.1", "--port", "8000"]))
        wait_for(api + "/api/v1/ping", children)
        children.append(sp.Popen([python, "-m", "streamlit", "run", "app.py",
                                  "--server.address=127.0.0.1", "--server.port=8501",
                                  "--server.headless=true", "--server.fileWatcherType=none"]))
        wait_for(ui + "/_stcore/health", children)
        print(f"Готово! {ui}   Для остановки нажмите Ctrl+C.", flush=True)
        if browser:
            webbrowser.open(ui)
        while all(p.poll() is None for p in children):
            time.sleep(.5)
        raise RuntimeError("Один из сервисов остановился.")
    finally:
        for p in reversed(children):
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=5)
                except sp.TimeoutExpired:
                    p.kill()
                    p.wait()


if __name__ == "__main__":
    try:
        run(install())
    except KeyboardInterrupt:
        print("Работа завершена.")
    except (RuntimeError, OSError, sp.CalledProcessError) as err:
        sys.exit(f"Ошибка запуска: {err}")
