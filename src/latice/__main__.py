import os

import pygame

from latice.assets import AssetLoader


def main():
    pygame.init()
    pygame.display.set_mode((640, 480))
    loader = AssetLoader()
    pygame.display.set_icon(loader.app_icon())
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return


if __name__ == "__main__":
    main()
