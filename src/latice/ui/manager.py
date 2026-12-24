from enum import Enum, auto


class ScreenId(Enum):
    SETUP = auto()
    GAME = auto()
    RESULT = auto()


class ScreenManager:
    def __init__(self):
        self._screens = {}
        self._current_screen = None
        self._current_screen_id = None

    @property
    def current_screen(self):
        return self._current_screen

    @property
    def current_screen_id(self):
        return self._current_screen_id

    def register(self, screen_id, screen):
        if not isinstance(screen_id, ScreenId):
            raise TypeError("screen_id must be a ScreenId")
        if screen_id in self._screens:
            raise ValueError(f"screen already registered: {screen_id}")
        self._screens[screen_id] = screen

    def switch_to(self, screen_id, payload=None):
        if not isinstance(screen_id, ScreenId):
            raise TypeError("screen_id must be a ScreenId")
        if screen_id not in self._screens:
            raise ValueError(f"screen not registered: {screen_id}")
        if screen_id is self._current_screen_id:
            return
        screen = self._screens[screen_id]
        self._current_screen = screen
        self._current_screen_id = screen_id
        screen.enter(payload)
