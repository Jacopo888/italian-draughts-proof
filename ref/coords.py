"""Board geometry of Italian draughts, computed by coordinate arithmetic.

Everything here follows REGOLE.md section 2.2:

* row r = 0..7 from the top (Black's side) to the bottom (White's side);
* column c = 0..7 from left to right, as seen by White;
* the dark (playable) squares are those with r + c even;
* square n = 1..32  ->  r = (n-1) div 4,  c = 2*((n-1) mod 4) + (r mod 2);
* dark square (r, c) ->  n = 4*r + (c div 2) + 1.

The neighbour table of REGOLE.md 2.3 is deliberately NOT written here: it is
derived from these formulas, and the test suite checks that the derivation
reproduces the table of the document exactly.
"""

# The four diagonal directions, named as in REGOLE.md 2.3.
# "Su" (up) = towards row 0 = towards Black; "giu" (down) = towards row 7.
SS = (-1, -1)  # su-sinistra  (up-left)
SD = (-1, +1)  # su-destra    (up-right)
GS = (+1, -1)  # giu-sinistra (down-left)
GD = (+1, +1)  # giu-destra   (down-right)
ALL_DIRECTIONS = (SS, SD, GS, GD)


def is_dark_square(r, c):
    """True if (r, c) is one of the 32 playable squares of the board."""
    return 0 <= r <= 7 and 0 <= c <= 7 and (r + c) % 2 == 0


def square_to_rc(n):
    """Square number 1..32 -> (row, column)."""
    if not (1 <= n <= 32):
        raise ValueError("square number out of range: %r" % (n,))
    r = (n - 1) // 4
    c = 2 * ((n - 1) % 4) + (r % 2)
    return (r, c)


def rc_to_square(rc):
    """(row, column) of a dark square -> square number 1..32."""
    r, c = rc
    if not is_dark_square(r, c):
        raise ValueError("not a dark square: %r" % (rc,))
    return 4 * r + (c // 2) + 1


def step(rc, direction):
    """The square next to rc in the given direction, or None if off the board."""
    r, c = rc
    dr, dc = direction
    r2, c2 = r + dr, c + dc
    if is_dark_square(r2, c2):
        return (r2, c2)
    return None


ALL_SQUARES = tuple(square_to_rc(n) for n in range(1, 33))
