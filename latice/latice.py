import pygame
import sys
from pygame.locals import QUIT

from components import Board, Deck, Player, Tile
from ui import UIManager

SCREEN_WIDTH = 1200
SCREEN_HEIGHT = 800


def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)
    clock = pygame.time.Clock()

    # Initialize your game objects
    board = Board()
    deck = Deck()
    players = [Player("Erich"), Player("Rowan")]

    board.place_tile(Tile("sky", "fire"), 4, 4)
    ui = UIManager(screen, board, deck)

    # Main game loop
    running: bool = True
    while running:
        for event in pygame.event.get():
            if event.type == QUIT:
                running = False
            if event.type == pygame.VIDEORESIZE:
                # Recalculate layout when window size changes
                ui.tile_size, ui.board_position = ui._calculate_layout()

        # TODO: Update game state

        # Render everything
        ui.render(players, current_player=players[0])
        clock.tick(60)

    pygame.quit()


if __name__ == "__main__":
    sys.exit(main())
