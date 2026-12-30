"""Can a whole class answer at once? Runs the real students' server and simulates every phone.

    python -m evals.phones 40 150 400

Every phone loads the quiz within one second, all of them send within one second, then each checks for news every 3 seconds, as the real page
does. It needs no AI. Set DATABASE_URL to test Postgres; otherwise a temporary SQLite file is used, as with ./start.sh.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

PORT = 8499
WATCH = 9  # seconds of checking for news after sending


def prepare() -> tuple[str, str]:
    """A lesson with an open quiz. Returns its id and the code students type."""
    from app import db, loop_db, phones
    from tests.quizdata import quiz

    db.init_db()
    lesson = db.create_lesson("Load test", "Answer five questions at once.", "")
    real = json.loads((Path(__file__).parent / "lessons" / "photosynthesis.json").read_text())
    db.update_lesson(lesson["id"], content=real["content"], research=real["research"])  # as heavy as a real one
    made = quiz()
    quiz_id = loop_db.create_quiz(lesson["id"], made["questions"], made["misconceptions"])
    loop_db.update_quiz(quiz_id, frozen_at=time.time())
    phones.open_link(quiz_id)
    return quiz_id, phones.get_link(quiz_id)["code"]


class Phone:
    """One phone on its own connection. A general HTTP library spends more time managing 400 of these than the server does answering."""

    def __init__(self, code: str) -> None:
        self.path, self.token = f"/api/join/{code}", secrets.token_hex(16)
        self.line: tuple[asyncio.StreamReader, asyncio.StreamWriter] | None = None

    async def ask(self, method: str, body: bytes = b"") -> int:
        if self.line is None:
            self.line = await asyncio.open_connection("127.0.0.1", PORT)
        reader, writer = self.line
        writer.write(f"{method} {self.path} HTTP/1.1\r\nHost: x\r\nX-Lectern-Phone: {self.token}\r\nContent-Type: application/json\r\n"
                     f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        head = (await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 20)).decode().lower()
        await reader.readexactly(int(head.split("content-length:")[1].split("\r\n")[0]))
        return int(head.split()[1])

    def drop(self) -> None:
        if self.line:
            self.line[1].close()
        self.line = None


async def phone(code: str, start: asyncio.Event, times: dict[str, list[float]], failed: list[str]) -> None:
    me = Phone(code)

    async def ask(kind: str, method: str, body: bytes = b"") -> None:
        began, last = time.perf_counter(), ""
        for attempt in range(4):  # the real page lets a student press send again
            try:
                status = await me.ask(method, body)
                if status == 200:
                    times[kind].append(time.perf_counter() - began)
                    return
                last = str(status)
            except (OSError, EOFError, asyncio.TimeoutError, IndexError) as exc:
                last = type(exc).__name__
            me.drop()
            times["retries"].append(0)
            await asyncio.sleep(0.5 * (attempt + 1))
        failed.append(f"{kind}: {last}")

    await asyncio.sleep(random.random())
    await ask("open", "GET")
    await start.wait()
    await asyncio.sleep(random.random())
    await ask("send", "POST", json.dumps({"answers": {f"Q{n}": random.choice("ABCD") for n in range(1, 6)}}).encode())
    until = time.perf_counter() + WATCH
    while time.perf_counter() < until:
        await asyncio.sleep(3)
        await ask("check", "GET")
    me.drop()


async def classroom(code: str, size: int) -> None:
    times: dict[str, list[float]] = {"open": [], "send": [], "check": [], "retries": []}
    failed: list[str] = []
    start = asyncio.Event()
    jobs = [asyncio.create_task(phone(code, start, times, failed)) for _ in range(size)]
    while len(times["open"]) + len(failed) < size:
        await asyncio.sleep(0.05)
    start.set()
    await asyncio.gather(*jobs)

    def spread(kind: str) -> str:
        v = sorted(times[kind])
        return f"{kind} {1000 * v[len(v) // 2]:.0f} / {1000 * v[int(len(v) * 0.95)]:.0f} / {1000 * v[-1]:.0f} ms" if v else f"{kind} none"
    print(f"{size:4} phones   {spread('open')}   {spread('send')}   {spread('check')}   retries {len(times['retries'])}   failed {len(failed)} {sorted(set(failed))[:3]}", flush=True)


def main(sizes: list[int]) -> None:
    if not os.environ.get("DATABASE_URL"):
        os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "load.db")
        os.environ["DATABASE_URL"] = ""
    from app import phones

    print("Times are the middle, the slowest 5% and the slowest.")
    server = None
    try:
        for size in sizes:
            quiz_id, code = prepare()
            if server is None:
                server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.student:app", "--port", str(PORT), "--log-level", "error"])
                for _ in range(100):
                    try:
                        httpx.get(f"http://127.0.0.1:{PORT}/api/join/{code}", trust_env=False)
                        break
                    except httpx.HTTPError:
                        time.sleep(0.2)
            asyncio.run(classroom(code, size))
            stored = phones.count(quiz_id)
            print(f"     answers stored: {stored} of {size}{'' if stored == size else '   <-- LOST'}", flush=True)
            if stored != size:
                sys.exit(1)
    finally:
        if server:
            server.terminate()


if __name__ == "__main__":
    main([int(n) for n in sys.argv[1:]] or [40, 150, 400])
