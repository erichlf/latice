import os
import subprocess
import sys


def test_python_m_latice_exits_cleanly_with_dummy_driver():
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    result = subprocess.run(
        [sys.executable, "-m", "latice"],
        env=env,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0


def test_latice_startup_creates_observable_display_under_dummy_driver():
    code = (
        "import runpy\n"
        "import pygame\n"
        "runpy.run_module('latice', run_name='__main__')\n"
        "surface = pygame.display.get_surface()\n"
        "assert surface is not None, 'no display surface after startup'\n"
        "assert surface.get_size() == (1200, 800), surface.get_size()\n"
        "caption = pygame.display.get_caption()[0]\n"
        "assert caption == 'Latice', caption\n"
        "print('STARTUP_OK')\n"
    )
    env = {**os.environ, "SDL_VIDEODRIVER": "dummy"}
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "STARTUP_OK" in result.stdout
