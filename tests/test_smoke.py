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
