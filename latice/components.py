BOARD_SIZE = 9

# Colors
REGULAR = (0, 0, 85)
STAR = (250, 156, 28)
MIDDLE = (0, 0, 255)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
YELLOW = (255, 255, 0)
NAVY = (0, 0, 50)
PURPLE = (128, 0, 128)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
SKY = (135, 206, 235)
GREY = (105, 105, 105)


class Tile:
    def __init__(self, color: tuple[int, int, int], shape: str) -> None:
        self.color: tuple[int, int, int] = color
        self.shape: str = shape

    def __repr__(self) -> str:
        return f"{self.color} {self.shape}"


class Deck:
    def __init__(self) -> None:
        self.cards: list[Tile] = self.create_cards()

    def create_cards(self) -> list[Tile]:
        colors: list[tuple[int, int, int]] = [YELLOW, NAVY, PURPLE, RED, GREEN, SKY]
        shapes: list[str] = ["fire", "mountain", "wave", "thunder", "tree", "gemstone"]

        cards: list[Tile] = []
        for color in colors:
            for shape in shapes:
                cards.append(Tile(color, shape))
                cards.append(Tile(color, shape))

        wind_cards: list[Tile] = [Tile(GREY, "wind")] * 12
        cards.extend(wind_cards)

        return cards


class Board:
    def __init__(self):
        self.size: int = BOARD_SIZE
        self.board: list[list[tuple[str, Tile | None]]] = self.create_board()
        self.stones = {"moon": 18, "sun": 18}

    def create_board(self) -> list[list[tuple[str, Tile | None]]]:
        # Create a 9x9 board initialized with regular spaces
        board: list[list[tuple[str, Tile | None]]] = [
            [("regular", None) for _ in range(self.size)] for _ in range(self.size)
        ]

        # Define star spaces
        star_positions: list[tuple[int, int]] = [
            (0, 0),
            (1, 1),
            (2, 2),
            (0, 4),
            (4, 0),
            (0, 8),
            (1, 7),
            (2, 6),
            (4, 8),
            (8, 8),
            (7, 7),
            (6, 6),
            (8, 0),
            (8, 4),
            (7, 1),
            (6, 2),
        ]

        for pos in star_positions:
            board[pos[0]][pos[1]] = ("reef", None)

        return board

    def is_coral_reef(self, row: int, col: int) -> bool:
        return self.board[col][row][0] == "reef"

    def place_tile(self, card: Tile, row: int, col: int) -> float:
        if row > self.size or row < 0 or col > self.size or col < 0:
            return -1.0
        if self.board[col][row][1] is not None:
            return -1.0

        self.board[col][row] = (self.board[col][row][0], card)
        stones: float = self.get_stones(col, row)

        return stones

    def get_tile(self, row: int, col: int) -> Tile | None:
        return self.board[col][row][1]

    def get_stones(self, row: int, col: int) -> float:
        return 0.0
