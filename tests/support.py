"""Вспомогательные средства для тестов API и Streamlit."""
from __future__ import annotations
from unittest.mock import patch

import base64
import os
import socket
import threading
import time

import uvicorn

from main import app

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAAAwCAIAAAAuKetIAAAAZ0lEQVR4nNXO"
    "QREAIAzAsFL/JvdDBiJ47BoFOXOHMomTOImTOImTOImTOImTOImTOImTOImT"
    "OImTOImTOImTOImTOImTOImTOImTOImTOImTOImTOImTOImTOImTOImTOImT"
    "OLcDvx5VxQMKk7htQQAAAABJRU5ErkJggg=="
)


class RunningApiServer:
    """Поднимает FastAPI в daemon-потоке для интеграционных тестов."""

    def __init__(self) -> None:
        self.base_url = ""
        self._previous_api_url: str | None = None
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> str:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]

        self.base_url = f"http://127.0.0.1:{port}"
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="error",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run,
            name="ai-kitchen-test-api",
            daemon=True,
        )
        self.ml = patch("main.QwenVLModule.analyze_to_allowed_list", return_value="Рис, Яйцо, Морковь")
        self.ml.start()
        self._thread.start()

        for _ in range(200):
            if self._server.started:
                break
            if not self._thread.is_alive():
                raise RuntimeError("Тестовый API-сервер не запустился.")
            time.sleep(0.05)
        else:
            raise RuntimeError("Тестовый API-сервер не успел запуститься.")

        self._previous_api_url = os.environ.get("AI_KITCHEN_API_URL")
        os.environ["AI_KITCHEN_API_URL"] = self.base_url
        return self.base_url

    def stop(self) -> None:
        self.ml.stop()
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=10)

        if self._previous_api_url is None:
            os.environ.pop("AI_KITCHEN_API_URL", None)
        else:
            os.environ["AI_KITCHEN_API_URL"] = self._previous_api_url
        self._server = None
        self._thread = None
