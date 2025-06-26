from enum import Enum

BOARD_SIZE = 9


class TileColor(Enum):
    YELLOW = "yellow"
    NAVY = "navy"
    PURPLE = "purple"
    RED = "red"
    GREEN = "green"
    SKY = "sky"


class TileShape(Enum):
    FIRE = "fire"
    MOUNTAIN = "mountain"
    WAVE = "wave"
    THUNDER = "thunder"
    TREE = "tree"
    GEMSTONE = "gemstone"
    WIND = "wind"


class Tile:
    def __init__(self, color: str, shape: str) -> None:
        self.color: str = color
        self.shape: str = shape

    def __eq__(self, other) -> bool:
        """
        Determine if two tiles are equivalent.

        Args:
            other (Tile): Another tile to compare with

        Returns:
            True if the tiles have same color or same shape, False otherwise.
        """
        return self.color == other.color or self.shape == other.shape

    def __ne__(self, other) -> bool:
        """
        Determine if two tiles are not equivalent.

        Args:
            other (Tile): Another tile to compare with

        Returns:
            False if the tiles have same color or same shape, True otherwise.
        """
        return not self.__eq__(other)

    def __repr__(self) -> str:
        return f"{self.color} {self.shape}"


class Deck:
    def __init__(self) -> None:
        self.tiles: list[Tile] = self.create_tiles()

    def create_tiles(self) -> list[Tile]:
        colors: list[str] = ["yellow", "navy", "purple", "red", "green", "sky"]
        shapes: list[str] = ["fire", "mountain", "wave", "thunder", "tree", "gemstone"]

        tiles: list[Tile] = []
        for color in colors:
            for shape in shapes:
                tiles.append(Tile(color, shape))
                tiles.append(Tile(color, shape))

        wind_tiles: list[Tile] = [Tile("grey", "wind")] * 12
        tiles.extend(wind_tiles)

        return tiles


class SpaceType(Enum):
    REGULAR = 1
    REEF = 2


class Board:
    """
    Represents the game board.

    Attributes:
        size: Size of the board (9x9)
        board: 2D list representing the board with tuples of (color, Tile)
        stones: Dictionary of moon and sun stones on the board

    """

    def __init__(self):
        """Initialize a new board."""
        self.size: int = BOARD_SIZE
        self.board: list[list[tuple[SpaceType, Tile | None]]]
        self.stones = {"moon": 18, "sun": 18}

        self._create_board()

    def _create_board(self):
        """Create a 9x9 board."""
        # Create a 9x9 board initialized with regular spaces
        self.board = [
            [(SpaceType.REGULAR, None) for _ in range(self.size)]
            for _ in range(self.size)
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
            self.board[pos[0]][pos[1]] = (SpaceType.REEF, None)

        return self.board

    def is_coral_reef(self, row: int, col: int) -> bool:
        """
        Determine if the spot (row, col) is a reef.

        Args:
            row (int): Row coordinate of the spot.
            col (int): Column coordinate of the spot.

        Returns:
            bool: True if the spot is a reef, False otherwise.
        """
        return self.board[col][row][0] == SpaceType.REEF

    def is_valid_move(self, tile: Tile, row: int, col: int) -> bool:
        """
        Check if the specified move is valid.

        Args:
            tile (Tile): The tile to be placed.
            row (int): Row coordinate of the spot.
            col (int): Column coordinate of the spot.

        Returns:
            bool: True if the move is valid, False otherwise.
        """
        # out of bounds
        if row >= self.size or row < 0 or col >= self.size or col < 0:
            return False

        # location already filled
        if self.board[col][row][1] is not None:
            return False

        if row >= 1 and tile != self.get_tile(row - 1, col):
            return False
        if row < self.size - 1 and tile != self.get_tile(row + 1, col):
            return False
        if col >= 1 and tile != self.get_tile(row, col - 1):
            return False
        if col < self.size - 1 and tile != self.get_tile(row, col + 1):
            return False

        return True

    def place_tile(self, tile: Tile, row: int, col: int) -> float:
        """
        Place a tile at the specified location.

        Args:
            tile (Tile): The tile to be placed.
            row (int): Row coordinate of the spot.
            col (int): Column coordinate of the spot.

        Returns:
            float: Stone count after placing the tile. If the spot is invalid, return -1.0.
        """
        if not self.is_valid_move(tile, row, col):
            return -1.0

        self.board[col][row] = (self.board[col][row][0], tile)
        stones: float = self.get_stones(tile, col, row)

        return stones

    def get_tile(self, row: int, col: int) -> Tile | None:
        """
        Retrieve the tile at the specified location.

        Args:
            row (int): Row coordinate of the spot.
            col (int): Column coordinate of the spot.

        Returns:
            Tile | None: The tile at the specified location, or None if there is no tile.
        """
        if col < 0 or col >= self.size or row < 0 or row >= self.size:
            raise IndexError(f"Invalid position: {row}, {col}")

        return self.board[col][row][1]

    def get_stones(self, tile: Tile, row: int, col: int) -> float:
        """
        Calculate the stone count for the specified tile at the specified location.

        Args:
            tile (Tile): The tile to be counted.
            row (int): Row coordinate of the spot.
            col (int): Column coordinate of the spot.

        Returns:
            float: The stone count for the specified tile.
        """
        stones = 0.0
        if self.board[col][row][0] == SpaceType.REEF:
            stones += 1.0

        match_count = 0.0
        if row >= 1 and tile != self.get_tile(row - 1, col):
            match_count += 1
        if row < self.size - 1 and tile != self.get_tile(row + 1, col):
            match_count += 1
        if col >= 1 and tile != self.get_tile(row, col - 1):
            match_count += 1
        if col < self.size - 1 and tile != self.get_tile(row, col + 1):
            match_count += 1

        if match_count == 1:
            stones += 0.0
        elif match_count == 2:
            stones += 0.5
        elif match_count == 3:
            stones += 1.0
        elif match_count == 4:
            stones += 2.0

        return stones


class Player:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.hand: list[Tile] = []
        self.score: int = 0
        self.sun_stones: int = 0
        self.half_stones: int = 0
