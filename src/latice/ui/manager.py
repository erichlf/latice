from __future__ import annotations

from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from latice.ui.screens import Screen


class ScreenId(Enum):
    SETUP = auto()
    GAME = auto()
    RESULT = auto()


class ScreenManager:
    def __init__(self) -> None:
        self._screens: dict[ScreenId, Screen] = {}
        self._current_screen: Screen | None = None
        self._current_screen_id: ScreenId | None = None

    @property
    def current_screen(self) -> Screen | None:
        return self._current_screen

    @property
    def current_screen_id(self) -> ScreenId | None:
        return self._current_screen_id

    def register(self, screen_id: ScreenId, screen: Screen) -> None:
        if not isinstance(screen_id, ScreenId):
            raise TypeError("screen_id must be a ScreenId")
        if screen_id in self._screens:
            raise ValueError(f"screen already registered: {screen_id}")
        self._screens[screen_id] = screen

    def switch_to(
        self, screen_id: ScreenId, payload: object | None = None
    ) -> None:
        if not isinstance(screen_id, ScreenId):
            raise TypeError("screen_id must be a ScreenId")
        if screen_id not in self._screens:
            raise ValueError(f"screen not registered: {screen_id}")
        if screen_id is self._current_screen_id:
            return
        screen = self._screens[screen_id]
        previous_screen = self._current_screen
        previous_id = self._current_screen_id
        self._current_screen = screen
        self._current_screen_id = screen_id
        try:
            screen.enter(payload)
        except Exception:
            self._current_screen = previous_screen
            self._current_screen_id = previous_id
            raise
