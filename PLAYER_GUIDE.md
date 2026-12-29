# Player guide

## Setup

Launching the game opens the setup screen. Choose 2, 3, or 4 players. Each
visible player slot has a Human or Computer toggle, and any mix is allowed,
including all computer players. For a Human slot, enter a non-empty name, at
most 40 characters, and make each name unique. A Computer slot shows an
automatic name, numbered Computer 1, Computer 2, and so on in slot order among
the computer slots. Toggling another slot to Computer renumbers them. The name
field for a Computer slot is disabled and shows the automatic name; toggling
the slot back to Human restores the human name typed before it became a
computer slot. A typed human name that matches an automatic computer name fails
the name uniqueness check on Start.

One Difficulty control selects Easy, Normal, or Hard for all computer players
in the game. The default is Normal, and the setting is harmless when every slot
is Human. A computer player can be the starting player.

Choose the starting player, board setup, timed mode, and match type. Press
Start to begin. Chess clocks require exactly 2 players, and the setup screen
shows an error otherwise.

## How to play

Goal: play your last tile to win at once, or hold the fewest tiles when no
player has a legal move.

On an empty board, the first tile goes on the center Moon square. Each later
tile must match every orthogonal neighbor by color or shape. Sun squares and
the Moon square are marked on the board.

Each rack holds 5 tiles and refills from the pool at the end of the turn.

Stones pay for extra moves in a turn after the first. Each extra placement or
exchange costs 1 sunstone or 2 halfstones. Placing a tile normally awards 1
halfstone for 2 matching neighbors, 1 sunstone for 3 matching neighbors, and 2
sunstones for 4 matching neighbors. A placement on a sun square also awards 1
sunstone. Kiddie mode awards 1 halfstone for 1 matching neighbor and 1 sunstone
for 2 or more matching neighbors. Sunstones above 3 are lost at the end of the
turn.

Playing a wind tile shifts one board tile one orthogonal square into an empty
square and grants a free extra move. Buy Wind takes a wind tile from the
discard pile for 3 sunstones, or 2 sunstones in a 4 player game, and needs an
open rack slot. Kiddie mode has no wind tiles.

Exchange swaps selected rack tiles for tiles from the pool and counts as a
move in the turn.

Resigning takes the current player out of the game at once. In a 2 player game
the opponent wins immediately. In a 3 or 4 player game the resigned player
cannot take any more turns or win, their placed tiles stay on the board and
still count for matching, and play continues among the remaining players until
one of them plays their last tile, no remaining player has a legal move, or
only one player is left in. The side panel marks a resigned player as out. A
resignation clears the undo history, so Undo stops at the resignation and
cannot reverse it; actions taken after it can still be undone one at a time.

Playing your last tile wins at once. When no player still in has a legal move,
the player still in with the fewest remaining tiles wins. A tie is possible
when two or more players still in share the fewest tiles. Resigned players are
ignored in that comparison. A chess clock that runs out loses the game for
that player. When the 1-minute turn timer runs out, the turn ends and the rack
refills.

You can undo the most recently completed placement, wind play, exchange, or
Buy Wind with the Undo button or Ctrl+Z. Undo always reverses the latest
completed action in the game, regardless of which player made it. Repeated
undo steps back one action at a time, across turns if needed, and restores the
exact earlier state: board tiles, racks, pools, stones, wind discard pile, turn
counters, clocks, and random state. The clock time spent after the undone
action is refunded, and repeating an undone exchange or computer action can
repeat the same draw or choice. Undoing an exchange, wind play, or Buy Wind
refunds its payment. There is no redo. Undo is unavailable in a payment choice, exchange selection, or wind
mode until you cancel that mode, and it is disabled once the game has an
outcome. A winning action or other game over stays final. Resigning clears the
undo history, so Undo cannot cross a resignation; actions taken after the
resignation can still be undone one at a time back to it.

Computer players take full legal turns automatically, applying one action at a
time about every 0.6 seconds. The status line shows the computer player's turn
using its automatic name. While the current player is a computer, game mouse
and keyboard input is locked and does nothing, except that Undo and Ctrl+Z can
still reverse the latest completed action, regardless of which player made it.
If a human ends their turn and Undo is used before the computer acts, the
human's action is reversed and control returns to that human player. After an
undo during a computer turn, computer play resumes from the restored state
after the usual delay; an undo that returns to a human player unlocks that
player's input.
There is no skip, fast-forward, pause, or takeover control. A computer player's
turn still times out on the 1-minute turn timer, and a chess clock running out
on a computer turn loses the game for that computer player.

In a match series, the game over overlay shows the wins so far, Next Game
starts the next game, and a tied game is replayed with no score change. The
series ends when a player reaches 1 win in a single game, 2 wins in a normal
match, or 3 wins in a championship match.

## Controls

### Setup screen keyboard

- Tab and Shift+Tab move focus between controls.
- Arrow keys change the focused player count, starting player, Human/Computer
  toggle, difficulty, or mode group.
- Enter and Space advance focus, or press Start when Start has focus.
- Keys 2, 3, and 4 set the player count when the count control has focus.
- Left and Right in a name field move focus to the previous or next control,
  with Right moving to that slot's Human/Computer toggle.
- Backspace edits the focused name field, and typed text goes to that field.
  A Computer slot's disabled name field accepts no edits.

### Game screen mouse

- Click a rack tile, then click a board square to place it. You can also drag a
  rack tile onto a board square.
- Legal squares highlight while a tile is selected. Clicking the selected rack
  tile again deselects it.
- Click End Turn to end your turn, or Exchange to start an exchange.
- Click Undo to reverse the latest completed action, whichever player made it.
  Undo is disabled when there is nothing to undo, during a payment choice,
  exchange selection, or wind mode, and after game over. The panel omits Undo
  while one of those modes is active; cancel the mode with Cancel or Esc
  first.
- In exchange mode, click rack tiles to select or deselect them, then click
  Confirm to exchange or Cancel to leave exchange mode. Confirm is disabled
  until you select at least one tile.
- Click Buy Wind to buy a wind tile. The button shows its sunstone cost, such
  as `Buy Wind (3)`.
- Click Resign on your turn to open a confirmation dialog. It names the current
  player and states whether they lose the game or are out with play
  continuing. Click Resign in the dialog to resign, or click Cancel or press
  Esc to close it and return to the game as it was. Board, rack, panel, and
  other input does nothing while the dialog is open. Clocks keep running while
  it is open: if the 1-minute turn timer runs out, the turn ends as usual and
  the dialog closes, and if a chess clock runs out, the game ends by timeout.
  Resign does nothing during a computer turn or during a payment choice,
  exchange selection, or wind mode.
- Click a wind tile in the rack to enter wind mode. Click a source board tile,
  then click a legal destination square. Click the same wind tile again or
  click Cancel to leave wind mode.
- When a move after the first in a turn needs stones, the panel shows
  1 Sunstone, 2 Halfstones, and Cancel with the available counts. Click a
  payment to complete the pending placement, exchange, or wind shift, or click
  Cancel to cancel it.
- Right-click or Esc cancels the current selection, exchange mode, wind mode,
  or pending payment. Losing window focus also cancels.
- Game mouse and keyboard input is ignored while a computer player is taking
  its turn, except for Undo and Ctrl+Z, which reverse the latest completed
  action regardless of which player made it. If a human ends their turn and
  undoes before the computer acts, the human's action is reversed and control
  returns to that human player. If the turn remains with a computer, computer
  play resumes from the restored state. There is no skip, pause, fast-forward,
  or takeover control.

### Game screen keyboard

- Ctrl+Z reverses the latest completed action, whichever player made it, the
  same as clicking Undo. Hold and key repeat do not undo extra actions; each
  physical press undoes one action.
- Esc or right-click cancels the current selection, exchange mode, wind mode,
  or pending payment. While the resignation dialog is open, Esc closes the
  dialog. There is no keyboard shortcut for Resign.
- Undo and Ctrl+Z work during a computer player's turn. If a human ends their
  turn and undoes before the computer acts, the human's action is reversed and
  control returns to that human player. After an undo that returns to a human
  player, that player's input is active again.
- Game over is final, so Undo and Ctrl+Z do nothing after an outcome.

### Game over overlay

- The overlay names the winner and, after a resignation, the player or players
  who resigned.
- New Game starts a fresh game with the same setup.
- Next Game appears in an unfinished match series and starts the next game.
- Return to Setup returns to the setup screen.
