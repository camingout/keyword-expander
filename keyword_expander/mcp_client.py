"""Small stdio MCP client for the upstream Google Keyword Planner server."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class KeywordPlannerError(RuntimeError):
    """Raised when the local Keyword Planner MCP server fails."""


class KeywordPlannerClient:
    def __init__(self, binary_path: str | Path | None = None):
        configured_path = binary_path or os.getenv("KEYWORD_PLANNER_BINARY")
        if configured_path is None:
            configured_path = (
                "bin/kwp-mcp-go-windows-amd64.exe"
                if os.name == "nt"
                else "bin/kwp-mcp-go-linux-amd64"
            )
        self.binary_path = Path(configured_path)
        self.process: subprocess.Popen[str] | None = None
        self.request_id = 0

    def __enter__(self) -> "KeywordPlannerClient":
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start(self) -> None:
        if not self.binary_path.is_file():
            raise KeywordPlannerError(
                "Не знайдено виконуваний файл Keyword Planner MCP. Перевірте шлях KEYWORD_PLANNER_BINARY та встановлення рушія."
            )

        env = os.environ.copy()
        required = (
            "GOOGLE_ADS_CLIENT_ID",
            "GOOGLE_ADS_CLIENT_SECRET",
            "GOOGLE_ADS_REFRESH_TOKEN",
            "GOOGLE_ADS_CUSTOMER_ID",
        )
        missing = [key for key in required if not env.get(key, "").strip()]
        if missing:
            raise KeywordPlannerError(
                "Не налаштовано обов’язкові змінні середовища або .env: " + ", ".join(missing)
            )

        self.process = subprocess.Popen(
            [str(self.binary_path.resolve())],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
        )
        self._request(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "keyword-expander", "version": "0.1.0"},
            },
        )
        self._notify("notifications/initialized", {})

    def close(self) -> None:
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None

    def _send(self, payload: dict[str, Any]) -> None:
        if not self.process or not self.process.stdin:
            raise KeywordPlannerError("MCP-процес не запущений.")
        self.process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def _read_response(self, request_id: int) -> dict[str, Any]:
        if not self.process or not self.process.stdout:
            raise KeywordPlannerError("MCP-процес не запущений.")
        while True:
            line = self.process.stdout.readline()
            if not line:
                error = ""
                if self.process.stderr:
                    error = self.process.stderr.read().strip()
                raise KeywordPlannerError(
                    "Keyword Planner MCP завершив роботу. " + (error or "Немає відповіді.")
                )
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if message.get("id") == request_id:
                if "error" in message:
                    raise KeywordPlannerError(str(message["error"]))
                return message.get("result", {})

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.request_id += 1
        request_id = self.request_id
        self._send(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "method": method,
                "params": params,
            }
        )
        return self._read_response(request_id)

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        result = self._request(
            "tools/call", {"name": name, "arguments": arguments}
        )
        if result.get("isError"):
            content = result.get("content", [])
            message = " ".join(item.get("text", "") for item in content)
            raise KeywordPlannerError(message or f"Помилка інструмента {name}.")

        for item in result.get("content", []):
            if item.get("type") == "text":
                raw = item.get("text", "")
                try:
                    return json.loads(raw)
                except (TypeError, json.JSONDecodeError):
                    return raw
        return result
