import os

import pygame


def main():
    pygame.init()
    pygame.display.set_mode((640, 480))
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return


if __name__ == "__main__":
    main()
