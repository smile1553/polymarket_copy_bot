from __future__ import annotations

import threading
import time
from collections.abc import Callable

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.schemas.shadow import ShadowRunnerStateResponse, ShadowRunnerStatusResponse
from app.services.live_shadow_runner import LiveShadowRunnerService


class ShadowScheduler:
    """Lightweight local loop wrapper for continuous non-live shadow cycles."""

    def __init__(self, session_factory: Callable[[], object] = SessionLocal):
        self.settings = get_settings()
        self.session_factory = session_factory
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    def start(self) -> ShadowRunnerStatusResponse:
        if self._thread is not None and self._thread.is_alive():
            with self.session_factory() as db:
                return LiveShadowRunnerService(db).get_state()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="shadow-runner-loop")
        self._thread.start()
        with self.session_factory() as db:
            return LiveShadowRunnerService(db).get_state()

    def pause(self) -> ShadowRunnerStateResponse:
        with self.session_factory() as db:
            return LiveShadowRunnerService(db).pause()

    def resume(self) -> ShadowRunnerStateResponse:
        with self.session_factory() as db:
            state = LiveShadowRunnerService(db).resume()
        if self._thread is None or not self._thread.is_alive():
            self.start()
        return state

    def run_once(self) -> ShadowRunnerStatusResponse:
        with self._lock:
            with self.session_factory() as db:
                LiveShadowRunnerService(db).run_cycle(continuous=False)
                return LiveShadowRunnerService(db).get_state()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            if not self.settings.shadow_runner_enabled:
                time.sleep(max(self.settings.shadow_runner_interval_seconds, 1))
                continue
            with self.session_factory() as db:
                service = LiveShadowRunnerService(db)
                state = service.get_state().state
                if state.status == "paused":
                    time.sleep(max(self.settings.shadow_runner_interval_seconds, 1))
                    continue
            with self._lock:
                with self.session_factory() as db:
                    try:
                        LiveShadowRunnerService(db).run_cycle(continuous=True)
                    except Exception:
                        pass
            time.sleep(max(self.settings.shadow_runner_interval_seconds, 1))


shadow_scheduler = ShadowScheduler()
