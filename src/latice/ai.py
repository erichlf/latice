from __future__ import annotations

import copy
import itertools
import random
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from latice.game import Game, Payment

_BOARD_SIZE = 9
_NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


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

    @property
    def difficulty(self) -> Difficulty:
        return self._difficulty

    def next_action(self) -> Action | None:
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
        return getattr(game.mode, "name", None) == "KIDDIE"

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
        payments = game.available_payments()
        return tuple(
            sorted(
                payments,
                key=lambda payment: (
                    0 if payment.name == "HALFSTONES" else 1,
                    payment.name,
                ),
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

    def _placement_rank(
        self, game: Game, index: int, pos: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        tile = game.current_player.rack[index]
        matches = 0
        row, col = pos
        for dr, dc in _NEIGHBOR_OFFSETS:
            neighbor_pos = (row + dr, col + dc)
            if not game.board.in_bounds(neighbor_pos):
                continue
            neighbor = game.board.tile_at(neighbor_pos)
            if neighbor is not None and tile.matches(neighbor):
                matches += 1
        if self._is_kiddie(game):
            table = {0: (0, 0), 1: (0, 1), 2: (1, 0), 3: (1, 0), 4: (1, 0)}
        else:
            table = {0: (0, 0), 1: (0, 0), 2: (0, 1), 3: (1, 0), 4: (2, 0)}
        sunstones, halfstones = table[matches]
        sun_bonus = 1 if game.board.is_sun_square(pos) else 0
        return (sunstones + sun_bonus, halfstones, matches, sun_bonus)

    def _best_placement_action(
        self, game: Game, actions: list[Action]
    ) -> Action:
        ranked = [
            (
                self._placement_rank(game, action.index, action.pos),
                self._action_sort_key(action),
                action,
            )
            for action in actions
        ]
        best_rank = max(rank for rank, _key, _action in ranked)
        tied = sorted(
            (item for item in ranked if item[0] == best_rank),
            key=lambda item: item[1],
        )
        return self._rng.choice([item[2] for item in tied])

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
    ) -> list[tuple[int, tuple[int, int], tuple[int, int]]]:
        board = game.board
        results = []
        for index, tile in enumerate(game.current_player.rack):
            if not tile.is_wind:
                continue
            for row in range(_BOARD_SIZE):
                for col in range(_BOARD_SIZE):
                    source = (row, col)
                    if board.tile_at(source) is None:
                        continue
                    for dr, dc in _NEIGHBOR_OFFSETS:
                        dest = (row + dr, col + dc)
                        if board.can_shift(source, dest):
                            results.append((index, source, dest))
        return results

    def _wind_enables_placement(
        self, game: Game, action: Action
    ) -> bool:
        sim = copy.deepcopy(game)
        try:
            action.apply(sim)
        except (TypeError, ValueError):
            return False
        if sim.game_over or sim.current_player_index != game.current_player_index:
            return False
        return sim.is_next_move_free and bool(self._placements(sim))

    def _wind_actions(
        self, game: Game, *, all_payments: bool = False
    ) -> list[Action]:
        if self._is_kiddie(game):
            return []
        shifts = self._wind_shifts(game)
        if not shifts:
            return []
        options = self._payment_options(game, all_payments=all_payments)
        if not options:
            return []
        actions = []
        for index, source, dest in shifts:
            for payment in options:
                action = Action(
                    ActionKind.PLAY_WIND,
                    index=index,
                    source=source,
                    dest=dest,
                    payment=payment,
                )
                if self._wind_enables_placement(game, action):
                    actions.append(action)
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
                if (
                    action.kind is not ActionKind.END_TURN
                    and not sim.game_over
                    and sim.current_player_index == original_index
                ):
                    follow_up = self._normal_action(sim)
                    if follow_up is not None:
                        follow_up.apply(sim)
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
            )
            ranked.append((rank, self._action_sort_key(action), action))
        if not ranked:
            return Action(ActionKind.END_TURN)
        best_rank = max(rank for rank, _key, _action in ranked)
        tied = sorted(
            (item for item in ranked if item[0] == best_rank),
            key=lambda item: item[1],
        )
        return self._rng.choice([item[2] for item in tied])
