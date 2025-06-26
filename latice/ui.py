import pygame

from components import Board, Deck

# Constants
MIN_TILE_SIZE = 40  # Minimum size for tiles in pixels


class UIManager:
    """Manages the game visualization using Pygame, independent of game logic.

    Attributes:
        screen: Pygame display surface
        board: Game board instance
        deck: Game deck instance
        colors: Color definitions for UI elements
        board_position: Calculated (x, y) position of the board
        tile_size: Calculated size of each tile based on board and screen size
    """

    def __init__(self, screen: pygame.Surface, board: Board, deck: Deck):
        """Initialize UI manager with game state references.

        Args:
            screen: Pygame display surface
            board: Game board instance with grid attribute
            deck: Game deck instance
        """
        self.screen: pygame.Surface = screen
        self.board: Board = board
        self.deck: Deck = deck

        # Color definitions
        self.colors: dict[str, tuple[int, int, int]] = {
            "background": (30, 30, 30),
            "board_bg": (245, 245, 245),
            "tile_border": (100, 100, 100),
            "coral_reef": (64, 224, 208),
            "fire": (255, 69, 0),
            "water": (30, 144, 255),
            "white": (255, 255, 255),
            "black": (0, 0, 0),
            "yellow": (255, 255, 0),
            "navy": (0, 0, 50),
            "purple": (128, 0, 128),
            "red": (255, 0, 0),
            "green": (0, 255, 0),
            "sky": (135, 206, 235),
            "grey": (105, 105, 105),
        }

        # Calculate dynamic layout
        self.tile_size: int
        self.board_position: tuple[int, int]
        self.tile_size, self.board_position = self._calculate_layout()

    def _calculate_layout(self) -> tuple[int, tuple[int, int]]:
        """Calculate tile size and board position based on screen and board size.

        Returns:
            Tuple containing (tile_size, (board_x, board_y))
        """
        screen_width: int = self.screen.get_width()
        screen_height: int = self.screen.get_height()

        rows: int = self.board.size
        cols: int = self.board.size

        # Calculate available space (accounting for sidebars and hand area)
        available_width: int = screen_width - 300  # 250 for each sidebar
        available_height: int = screen_height - 200  # 150 for hand area

        # Calculate tile size that fits the board in available space
        tile_width: int = available_width // cols if cols > 0 else MIN_TILE_SIZE
        tile_height: int = available_height // rows if rows > 0 else MIN_TILE_SIZE
        tile_size: int = max(MIN_TILE_SIZE, min(tile_width, tile_height))

        # Center the board in available space
        board_width: int = cols * tile_size
        board_height: int = rows * tile_size
        board_x: int = (screen_width - board_width) // 2
        board_y: int = (screen_height - board_height) // 2

        return tile_size, (board_x, board_y)

    def draw_board(self) -> None:
        """Draw the game board with tiles and coral reef markers."""
        board_x: int
        board_y: int
        board_x, board_y = self.board_position
        rows: int = self.board.size
        cols: int = self.board.size

        # Draw board background
        pygame.draw.rect(
            self.screen,
            self.colors["board_bg"],
            (board_x, board_y, cols * self.tile_size, rows * self.tile_size),
        )

        # Draw grid tiles
        for row in range(rows):
            for col in range(cols):
                x = board_x + col * self.tile_size
                y = board_y + row * self.tile_size

                # Draw coral reef background
                if self.board.is_coral_reef(row, col):
                    pygame.draw.circle(
                        self.screen,
                        self.colors["coral_reef"],
                        (x + self.tile_size // 2, y + self.tile_size // 2),
                        self.tile_size // 4,
                    )

                # Draw tile if present
                if (tile := self.board.get_tile(row, col)) is not None:
                    self.draw_tile(tile, x, y)

                # Draw grid lines
                pygame.draw.rect(
                    self.screen,
                    self.colors["tile_border"],
                    (x, y, self.tile_size, self.tile_size),
                    1,
                )

    def draw_tile(self, tile, x: int, y: int) -> None:
        """
        Draw a single game tile.

        Args:
            tile: Tile object with color and element_symbol attributes
            x: X position of tile's top-left corner
            y: Y position of tile's top-left corner
        """
        # Tile background
        pygame.draw.rect(
            self.screen,
            self.colors[tile.color],
            (x + 2, y + 2, self.tile_size - 4, self.tile_size - 4),
        )

        # Element symbol
        font = pygame.font.Font(None, self.tile_size // 2)
        text = font.render(tile.shape, True, (255, 255, 255))
        text_rect = text.get_rect(
            center=(x + self.tile_size // 2, y + self.tile_size // 2)
        )
        self.screen.blit(text, text_rect)

    def draw_player_hand(self, hand: list) -> None:
        """
        Draw player's hand of tiles at the bottom of the screen.

        Args:
            hand: List of 5 tiles to display
        """
        hand_y = self.screen.get_height() - 150  # 150px from bottom
        tile_spacing = self.tile_size + 10

        start_x = (self.screen.get_width() - (5 * tile_spacing)) // 2
        for i, tile in enumerate(hand):
            x = start_x + i * tile_spacing
            y = hand_y
            if tile is not None:
                self.draw_tile(tile, x, y)

    def draw_scoreboard(self, players: list) -> None:
        """
        Draw player scores and resource counters on the right sidebar.

        Args:
            players: List of player objects with score, sun_stones, half_stones
        """
        sidebar_x = self.screen.get_width() - 250  # 250px from right
        y = 50

        for player in players:
            # Player name and score
            self._draw_text(f"{player.name}: {player.score}", (sidebar_x, y), 24)
            y += 40

            # Resource counters
            self._draw_text(
                f"☀️ {player.sun_stones}  🌗 {player.half_stones}", (sidebar_x, y), 24
            )
            y += 60

    def _draw_text(self, text: str, pos: tuple[int, int], size: int) -> None:
        """
        Helper function to draw text on the screen.

        Args:
            text: Text to display
            pos: (x, y) position for text
            size: Font size
        """
        font = pygame.font.Font(None, size)
        text_surface = font.render(text, True, (255, 255, 255))
        self.screen.blit(text_surface, pos)

    def render(self, players: list, current_player) -> None:
        """
        Main render method that updates all UI components.

        Args:
            players: List of all player objects
            current_player: Currently active player
        """
        self.screen.fill(self.colors["background"])
        self.draw_board()
        self.draw_player_hand(current_player.hand)
        self.draw_scoreboard(players)
        pygame.display.flip()
