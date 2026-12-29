from __future__ import annotations

import copy
import itertools
import random
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING

from latice.board import BOARD_SIZE, Board
from latice.scoring import NEIGHBOR_OFFSETS, ScoringMode, award_for_matches
from latice.tiles import Tile

if TYPE_CHECKING:
    from latice.game import Game, Payment

# Hard deep-copies the game per candidate; cap simulated follow-ups so an
# unbounded chain of free moves, shifts, or wind purchases cannot stall the
# UI thread. Four is enough to cover buying/playing wind and a free placement.
_HARD_MAX_FOLLOW_UPS = 4

type _RngState = tuple[int, tuple[int, ...], float | None]


def _rng_supports_snapshot(rng: random.Random) -> bool:
    try:
        state = rng.getstate()
        rng.setstate(state)
    except NotImplementedError:
        return False
    return True


def _neighbors(pos: tuple[int, int]):
    row, col = pos
    for dr, dc in NEIGHBOR_OFFSETS:
        neighbor = (row + dr, col + dc)
        if 0 <= neighbor[0] < BOARD_SIZE and 0 <= neighbor[1] < BOARD_SIZE:
            yield neighbor


def _matches_all(tile: Tile, neighbors: list[Tile]) -> bool:
    return bool(neighbors) and all(
        tile.matches(neighbor) for neighbor in neighbors
    )


def _matches_any(tiles: list[Tile], neighbors: list[Tile]) -> bool:
    return any(_matches_all(tile, neighbors) for tile in tiles)


def _neighbor_tiles_after_shift(
    board: Board,
    pos: tuple[int, int],
    source: tuple[int, int],
    dest: tuple[int, int],
    moved_tile: Tile,
) -> list[Tile]:
    """Return neighbours at pos with moved_tile shifted from source to dest."""
    neighbor_tiles = []
    for neighbor in _neighbors(pos):
        if neighbor == dest:
            tile = moved_tile
        elif neighbor == source:
            tile = None
        else:
            tile = board.tile_at(neighbor)
        if tile is not None:
            neighbor_tiles.append(tile)
    return neighbor_tiles


class Difficulty(Enum):
    EASY = auto()
    NORMAL = auto()
    HARD = auto()


class PlayerKind(Enum):
    HUMAN = auto()
    COMPUTER = auto()


class ActionKind(Enum):
    PLACE = auto()
    PLAY_WIND = auto()
    EXCHANGE = auto()
    BUY_WIND = auto()
    END_TURN = auto()


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    index: int | None = None
    pos: tuple[int, int] | None = None
    source: tuple[int, int] | None = None
    dest: tuple[int, int] | None = None
    indices: tuple[int, ...] = ()
    payment: Payment | None = None

    def apply(self, game: Game) -> None:
        if self.kind is ActionKind.PLACE:
            assert self.index is not None and self.pos is not None
            game.place_tile(self.index, self.pos, self.payment)
        elif self.kind is ActionKind.PLAY_WIND:
            assert self.index is not None
            assert self.source is not None and self.dest is not None
            game.play_wind_tile(
                self.index, self.source, self.dest, self.payment
            )
        elif self.kind is ActionKind.EXCHANGE:
            game.exchange_tiles(self.indices, self.payment)
        elif self.kind is ActionKind.BUY_WIND:
            game.buy_back_wind()
        elif self.kind is ActionKind.END_TURN:
            game.end_turn()
        else:
            raise AssertionError(f"unknown action kind: {self.kind}")


class ComputerPlayer:
    def __init__(
        self,
        game: Game,
        difficulty: Difficulty = Difficulty.NORMAL,
        rng: random.Random | None = None,
    ) -> None:
        if not isinstance(difficulty, Difficulty):
            raise TypeError("difficulty must be a Difficulty")
        if rng is not None and not isinstance(rng, random.Random):
            raise TypeError("rng must be a random.Random or None")
        self._game = game
        self._difficulty = difficulty
        self._rng = rng if rng is not None else random.Random()
        self._can_snapshot_rng = _rng_supports_snapshot(self._rng)
        self._rng_before_decision: _RngState | None = None

    @property
    def difficulty(self) -> Difficulty:
        return self._difficulty

    def _snapshot_rng_state(self, *, consume_checkpoint: bool) -> _RngState:
        if consume_checkpoint:
            state = self._rng_before_decision
            self._rng_before_decision = None
            if state is not None:
                return state
        return self._rng.getstate()

    def _restore_rng_state(self, state: _RngState) -> None:
        self._rng.setstate(state)
        self._rng_before_decision = None

    def next_action(self) -> Action | None:
        self._rng_before_decision = (
            self._rng.getstate() if self._can_snapshot_rng else None
        )
        game = self._game
        if game.game_over:
            return None
        if self._difficulty is Difficulty.EASY:
            return self._easy_action(game)
        if self._difficulty is Difficulty.NORMAL:
            return self._normal_action(game)
        return self._hard_action(game)

    @staticmethod
    def _is_kiddie(game: Game) -> bool:
        return game.mode is ScoringMode.KIDDIE

    @staticmethod
    def _action_sort_key(action: Action) -> tuple[object, ...]:
        return (
            action.kind.name,
            -1 if action.index is None else action.index,
            action.pos or (-1, -1),
            action.source or (-1, -1),
            action.dest or (-1, -1),
            action.indices,
            "" if action.payment is None else action.payment.name,
        )

    @staticmethod
    def _ordered_payments(game: Game) -> tuple[Payment, ...]:
        return tuple(
            sorted(
                game.available_payments(),
                key=game.payment_preference,
            )
        )

    def _payment_options(
        self, game: Game, *, all_payments: bool = False
    ) -> list[Payment | None]:
        if game.is_next_move_free:
            return [None]
        payments = self._ordered_payments(game)
        if not payments:
            return []
        return list(payments if all_payments else payments[:1])

    @staticmethod
    def _placements(game: Game) -> list[tuple[int, tuple[int, int]]]:
        rack = game.current_player.rack
        squares = game.board.empty_squares()
        result = []
        for index, tile in enumerate(rack):
            if tile.is_wind:
                continue
            for pos in squares:
                if game.board.can_place(tile, pos):
                    result.append((index, pos))
        return result

    def _placement_actions(
        self, game: Game, *, all_payments: bool = False
    ) -> list[Action]:
        pairs = self._placements(game)
        if not pairs:
            return []
        options = self._payment_options(game, all_payments=all_payments)
        actions = []
        for index, pos in pairs:
            for payment in options:
                actions.append(
                    Action(
                        ActionKind.PLACE,
                        index=index,
                        pos=pos,
                        payment=payment,
                    )
                )
        return actions

    @staticmethod
    def _placement_rank(
        game: Game, index: int, pos: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        tile = game.current_player.rack[index]
        matches = 0
        for neighbor_pos in _neighbors(pos):
            neighbor = game.board.tile_at(neighbor_pos)
            if neighbor is not None and tile.matches(neighbor):
                matches += 1
        sun_square = game.board.is_sun_square(pos)
        award = award_for_matches(matches, game.mode, sun_square=sun_square)
        sun_bonus = 1 if sun_square else 0
        return (award.sunstones, award.halfstones, matches, sun_bonus)

    def _choose_best(
        self, ranked: list[tuple[tuple[object, ...], Action]]
    ) -> Action:
        best_rank = max(rank for rank, _action in ranked)
        tied = sorted(
            (item for item in ranked if item[0] == best_rank),
            key=lambda item: self._action_sort_key(item[1]),
        )
        return self._rng.choice([action for _rank, action in tied])

    def _best_placement_action(
        self, game: Game, actions: list[Action]
    ) -> Action:
        ranked = [
            (self._placement_rank(game, action.index, action.pos), action)
            for action in actions
        ]
        return self._choose_best(ranked)

    def _unplaceable_indices(self, game: Game) -> list[int]:
        squares = game.board.empty_squares()
        indices = []
        for index, tile in enumerate(game.current_player.rack):
            if tile.is_wind or not any(
                game.board.can_place(tile, pos) for pos in squares
            ):
                indices.append(index)
        return indices

    def _exchange_action(
        self, game: Game, *, all_payments: bool = False
    ) -> Action | None:
        options = self._payment_options(game, all_payments=all_payments)
        if not options:
            return None
        pool_size = len(game.current_player.pool)
        if pool_size <= 0:
            return None
        indices = tuple(self._unplaceable_indices(game)[:pool_size])
        if not indices:
            return None
        return Action(
            ActionKind.EXCHANGE, indices=indices, payment=options[0]
        )

    def _wind_shifts(
        self, game: Game
    ) -> list[tuple[tuple[int, int], tuple[int, int]]]:
        board = game.board
        results = []
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                source = (row, col)
                if board.tile_at(source) is None:
                    continue
                for dest in _neighbors(source):
                    if board.can_shift(source, dest):
                        results.append((source, dest))
        return results

    def _enabled_wind_shifts(
        self,
        game: Game,
        shifts: list[tuple[tuple[int, int], tuple[int, int]]],
    ) -> list[tuple[tuple[int, int], tuple[int, int]]]:
        """Return shifts that leave at least one rack tile placeable.

        Only empty squares next to source or dest can have their neighbour
        tiles changed by a shift, so a placeable square outside that affected
        set stays placeable. Inside it, legality is checked from hypothetical
        neighbour tiles instead of deep-copying the game per shift.
        """
        board = game.board
        tiles = [
            tile for tile in game.current_player.rack if not tile.is_wind
        ]
        if not tiles:
            return []
        empty_squares = board.empty_squares()
        empty_set = set(empty_squares)
        original_placeable = set()
        for pos in empty_squares:
            neighbor_tiles = [
                tile
                for neighbor in _neighbors(pos)
                if (tile := board.tile_at(neighbor)) is not None
            ]
            if _matches_any(tiles, neighbor_tiles):
                original_placeable.add(pos)
        enabled = []
        for source, dest in shifts:
            moved_tile = board.tile_at(source)
            if moved_tile is None:
                continue
            affected = {dest}
            for base in (source, dest):
                affected.update(_neighbors(base))
            if any(pos not in affected for pos in original_placeable):
                enabled.append((source, dest))
                continue
            for pos in affected:
                if pos == dest:
                    continue
                if pos != source and pos not in empty_set:
                    continue
                neighbor_tiles = _neighbor_tiles_after_shift(
                    board, pos, source, dest, moved_tile
                )
                if _matches_any(tiles, neighbor_tiles):
                    enabled.append((source, dest))
                    break
        return enabled

    def _wind_actions(
        self, game: Game, *, all_payments: bool = False
    ) -> list[Action]:
        if self._is_kiddie(game):
            return []
        wind_indices = [
            index
            for index, tile in enumerate(game.current_player.rack)
            if tile.is_wind
        ]
        if not wind_indices:
            return []
        shifts = self._wind_shifts(game)
        if not shifts:
            return []
        options = self._payment_options(game, all_payments=all_payments)
        if not options:
            return []
        enabled = self._enabled_wind_shifts(game, shifts)
        actions = []
        for index in wind_indices:
            for source, dest in enabled:
                for payment in options:
                    actions.append(
                        Action(
                            ActionKind.PLAY_WIND,
                            index=index,
                            source=source,
                            dest=dest,
                            payment=payment,
                        )
                    )
        return actions

    def _buy_wind_action(self, game: Game) -> Action | None:
        if self._is_kiddie(game):
            return None
        if not game.can_buy_back_wind():
            return None
        sim = copy.deepcopy(game)
        try:
            Action(ActionKind.BUY_WIND).apply(sim)
        except (TypeError, ValueError):
            return None
        if sim.game_over or not self._wind_actions(sim):
            return None
        return Action(ActionKind.BUY_WIND)

    def _easy_action(self, game: Game) -> Action:
        if game.is_next_move_free:
            pairs = sorted(self._placements(game))
            if pairs:
                index, pos = self._rng.choice(pairs)
                return Action(ActionKind.PLACE, index=index, pos=pos)
            exchange = self._exchange_action(game)
            if exchange is not None:
                return exchange
        return Action(ActionKind.END_TURN)

    def _normal_action(self, game: Game) -> Action:
        placements = self._placement_actions(game)
        if placements:
            return self._best_placement_action(game, placements)
        if not self._is_kiddie(game):
            wind_actions = self._wind_actions(game)
            if wind_actions:
                ordered = sorted(wind_actions, key=self._action_sort_key)
                return self._rng.choice(ordered)
            buy = self._buy_wind_action(game)
            if buy is not None:
                return buy
        exchange = self._exchange_action(game)
        if exchange is not None:
            return exchange
        return Action(ActionKind.END_TURN)

    def _hard_exchange_actions(self, game: Game) -> list[Action]:
        options = self._payment_options(game, all_payments=True)
        if not options:
            return []
        rack_len = len(game.current_player.rack)
        max_size = min(rack_len, len(game.current_player.pool))
        actions = []
        for size in range(1, max_size + 1):
            for combo in itertools.combinations(range(rack_len), size):
                for payment in options:
                    actions.append(
                        Action(
                            ActionKind.EXCHANGE,
                            indices=combo,
                            payment=payment,
                        )
                    )
        return actions

    def _hard_candidates(self, game: Game) -> list[Action]:
        actions = self._placement_actions(game, all_payments=True)
        actions.extend(self._wind_actions(game, all_payments=True))
        buy = self._buy_wind_action(game)
        if buy is not None:
            actions.append(buy)
        actions.extend(self._hard_exchange_actions(game))
        actions.append(Action(ActionKind.END_TURN))
        return actions

    def _best_leaf_placement_rank(
        self, game: Game
    ) -> tuple[int, int, int, int]:
        actions = self._placement_actions(game)
        if not actions:
            return (0, 0, 0, 0)
        return max(
            self._placement_rank(game, action.index, action.pos)
            for action in actions
        )

    def _hard_action(self, game: Game) -> Action:
        original_index = game.current_player_index
        ranked = []
        for action in self._hard_candidates(game):
            sim = copy.deepcopy(game)
            try:
                action.apply(sim)
                follow_ups = 0
                while (
                    follow_ups < _HARD_MAX_FOLLOW_UPS
                    and not sim.game_over
                    and sim.current_player_index == original_index
                ):
                    follow_up = self._normal_action(sim)
                    if follow_up is None:
                        break
                    follow_up.apply(sim)
                    follow_ups += 1
                    # Placements already dominate leaf_rank; stopping here
                    # bounds deep-copy work on chains of free moves.
                    if follow_up.kind is ActionKind.PLACE:
                        break
            except (TypeError, ValueError):
                continue
            leaf_player = sim.players[original_index]
            if not sim.game_over and sim.current_player_index == original_index:
                leaf_rank = self._best_leaf_placement_rank(sim)
            else:
                leaf_rank = (0, 0, 0, 0)
            rank = (
                -leaf_player.remaining_tiles,
                leaf_player.sunstones,
                leaf_player.halfstones,
                leaf_rank,
                action.kind is not ActionKind.END_TURN,
            )
            ranked.append((rank, action))
        if not ranked:
            return Action(ActionKind.END_TURN)
        return self._choose_best(ranked)
