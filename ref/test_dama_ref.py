"""Unit tests of the reference implementation (run by `dama_ref.py selftest`
or by `python3 -m unittest` from inside ref/)."""

import io
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from coords import (ALL_SQUARES, GD, GS, SD, SS, is_dark_square,  # noqa: E402
                    rc_to_square, square_to_rc, step)
from fen import INITIAL_FEN, FenError, parse_fen, to_fen  # noqa: E402
from position import BLACK, WHITE, Position, opponent  # noqa: E402
from rules import legal_moves, perft, successors  # noqa: E402
import dama_ref  # noqa: E402


# ---------------------------------------------------------------------------
# REGOLE.md 2.3, copied by hand from the document: n -> (SS, SD, GS, GD).
# None = off the board.
# ---------------------------------------------------------------------------
_ = None
NEIGHBOUR_TABLE = {
    1: (_, _, _, 5),      17: (_, 13, _, 21),
    2: (_, _, 5, 6),      18: (13, 14, 21, 22),
    3: (_, _, 6, 7),      19: (14, 15, 22, 23),
    4: (_, _, 7, 8),      20: (15, 16, 23, 24),
    5: (1, 2, 9, 10),     21: (17, 18, 25, 26),
    6: (2, 3, 10, 11),    22: (18, 19, 26, 27),
    7: (3, 4, 11, 12),    23: (19, 20, 27, 28),
    8: (4, _, 12, _),     24: (20, _, 28, _),
    9: (_, 5, _, 13),     25: (_, 21, _, 29),
    10: (5, 6, 13, 14),   26: (21, 22, 29, 30),
    11: (6, 7, 14, 15),   27: (22, 23, 30, 31),
    12: (7, 8, 15, 16),   28: (23, 24, 31, 32),
    13: (9, 10, 17, 18),  29: (25, 26, _, _),
    14: (10, 11, 18, 19), 30: (26, 27, _, _),
    15: (11, 12, 19, 20), 31: (27, 28, _, _),
    16: (12, _, 20, _),   32: (28, _, _, _),
}


class TestGeometry(unittest.TestCase):

    def test_neighbour_table_matches_regole_2_3(self):
        computed = {}
        for n in range(1, 33):
            rc = square_to_rc(n)
            row = []
            for d in (SS, SD, GS, GD):
                t = step(rc, d)
                row.append(None if t is None else rc_to_square(t))
            computed[n] = tuple(row)
        self.assertEqual(computed, NEIGHBOUR_TABLE)

    def test_square_coordinates_round_trip(self):
        self.assertEqual(len(set(ALL_SQUARES)), 32)
        for n in range(1, 33):
            r, c = square_to_rc(n)
            self.assertTrue(is_dark_square(r, c))
            self.assertEqual(rc_to_square((r, c)), n)

    def test_landmarks_of_regole_2_2(self):
        self.assertEqual(square_to_rc(1), (0, 0))
        self.assertEqual(square_to_rc(32), (7, 7))
        self.assertEqual([n for n in range(1, 33) if square_to_rc(n)[1] == 0], [1, 9, 17, 25])
        self.assertEqual([n for n in range(1, 33) if square_to_rc(n)[1] == 7], [8, 16, 24, 32])
        main_diagonal = [n for n in range(1, 33) if square_to_rc(n)[0] == square_to_rc(n)[1]]
        self.assertEqual(main_diagonal, [1, 5, 10, 14, 19, 23, 28, 32])

    def test_jump_exists_iff_both_squares_on_board(self):
        # REGOLE 2.3: a jump from n in direction d passes m = d(n), lands on t = d(m).
        for n, row in NEIGHBOUR_TABLE.items():
            for i, d in enumerate((SS, SD, GS, GD)):
                m = row[i]
                expected = None if m is None else NEIGHBOUR_TABLE[m][i]
                rc = step(square_to_rc(n), d)
                got = None if rc is None else step(rc, d)
                self.assertEqual(None if got is None else rc_to_square(got), expected)


# ---------------------------------------------------------------------------
# Worked examples E1-E16 of REGOLE.md section 8.
# Each entry: (name, fen, set of legal moves in extended notation,
#              list of successor FENs or None if not stated in REGOLE.md).
# ---------------------------------------------------------------------------
EXAMPLES = [
    ("E1", INITIAL_FEN,
     {"21-17", "21-18", "22-18", "22-19", "23-19", "23-20", "24-20"}, None),
    ("E2", "W:W7,K14,28:B1",
     {"7-3", "7-4", "14-10", "14-11", "14-18", "14-19", "28-23", "28-24"}, None),
    ("E3", "W:W29:B10,18,19,26", {"29x22x13x6"}, None),
    ("E4", "W:WK21,31:B10,18,27", {"31x22x13x6"}, None),
    ("E5", "W:WK23,31:B19,26,27", {"23x30x21"}, None),
    ("E6", "W:WK23:B19,K28", {"23x32"}, None),
    ("E7", "W:WK30:B10,12,18,K20,K26,27", {"30x21x14x5"}, None),
    ("E8", "W:WK30:B10,K12,K18,20,K26,K27", {"30x21x14x5"}, None),
    ("E9", "W:WK30:BK10,12,K18,20,26,K27", {"30x21x14x5"}, None),
    ("E10", "W:WK31:B18,20,K27,K28", {"31x22x13", "31x24x15"}, None),
    ("E11a", "W:W22:BK18", {"22-19"}, None),
    ("E11b", "B:W22:BK18", {"18x27"}, None),
    ("E12", "W:W10:B6,7", {"10x3"}, ["B:WK3:B7"]),
    # E13: only P1 is a legal *sequence* (R4); the position is the same as P2's.
    ("E13", "W:WK27:B1,14,15,22,K23", {"27x20x11x18x27"}, ["B:WK27:B1"]),
    ("E14", "W:WK22:B4,10,11,18,19,26",
     {"22x13x6x15x22x29", "22x15x6x13x22x29"}, ["B:WK29:B4"]),
    ("E15a", "W:W30:BK26,K27", set(), []),
    ("E15b", "W:W29:B22,25,26", set(), []),
    ("E16", "B:W14,15,23:B11", {"11x20x27"}, None),
]


def move_set(fen):
    return {m.notation() for m in legal_moves(parse_fen(fen))}


def succ_fens(fen):
    return sorted(to_fen(p) for p in successors(parse_fen(fen)))


class TestExamples(unittest.TestCase):

    def test_examples(self):
        for name, fen, moves, succ in EXAMPLES:
            with self.subTest(example=name):
                self.assertEqual(move_set(fen), moves)
                if succ is not None:
                    self.assertEqual(succ_fens(fen), sorted(succ))

    def test_e3_complete_sequences(self):
        from rules import all_complete_captures
        seqs = {s.notation() for s in all_complete_captures(parse_fen("W:W29:B10,18,19,26"))}
        self.assertEqual(seqs, {"29x22x13x6", "29x22x15"})

    def test_e5_complete_sequences(self):
        from rules import all_complete_captures
        seqs = {s.notation() for s in all_complete_captures(parse_fen("W:WK23,31:B19,26,27"))}
        self.assertEqual(seqs, {"31x22x15", "23x30x21", "23x14"})

    def test_e7_e8_e9_keys(self):
        from rules import all_complete_captures

        def keys(fen):
            return {s.notation(): s.key() for s in all_complete_captures(parse_fen(fen))}
        k7 = keys("W:WK30:B10,12,18,K20,K26,27")
        self.assertEqual(k7, {"30x21x14x5": (3, 1, 1, (1, 0, 0)),
                              "30x23x16x7": (3, 1, 1, (0, 1, 0))})
        k8 = keys("W:WK30:B10,K12,K18,20,K26,K27")
        self.assertEqual(k8, {"30x21x14x5": (3, 1, 2, (1, 1, 0)),
                              "30x23x16x7": (3, 1, 2, (1, 0, 1))})
        k9 = keys("W:WK30:BK10,12,K18,20,26,K27")
        self.assertEqual(k9, {"30x21x14x5": (3, 1, 2, (0, 1, 1)),
                              "30x23x16x7": (3, 1, 1, (1, 0, 0))})

    def test_e10_keys(self):
        for m in legal_moves(parse_fen("W:WK31:B18,20,K27,K28")):
            self.assertEqual(m.key(), (2, 1, 1, (1, 0)))

    def test_e13_both_directions_found(self):
        from rules import all_complete_captures
        seqs = {s.notation(): s.key()
                for s in all_complete_captures(parse_fen("W:WK27:B1,14,15,22,K23"))
                if len(s.captured) == 4}
        self.assertEqual(seqs, {"27x20x11x18x27": (4, 1, 1, (1, 0, 0, 0)),
                                "27x18x11x20x27": (4, 1, 1, (0, 0, 0, 1))})

    def test_e14_complete_sequences(self):
        from rules import all_complete_captures
        seqs = {s.notation() for s in all_complete_captures(parse_fen("W:WK22:B4,10,11,18,19,26"))}
        self.assertEqual(seqs, {"22x29", "22x13x6x15x22x29", "22x15x6x13x22x29"})

    def test_e16_complete_sequences(self):
        from rules import all_complete_captures
        seqs = {s.notation() for s in all_complete_captures(parse_fen("B:W14,15,23:B11"))}
        self.assertEqual(seqs, {"11x18", "11x20x27"})


# ---------------------------------------------------------------------------
# FEN
# ---------------------------------------------------------------------------
class TestFen(unittest.TestCase):

    VALID = [
        ("W:W7,K14,28:B1", "W:W7,K14,28:B1"),
        ("W:W28,K14,7:B1", "W:W7,K14,28:B1"),
        ("  W:W7,K14,28:B1  ", "W:W7,K14,28:B1"),
        ("W:W7,K14,28:B1.", "W:W7,K14,28:B1"),
        ('[FEN "W:WK12:BK4,K3"]', "W:WK12:BK3,K4"),
        ('[FEN "B:WK32:BK1."]', "B:WK32:BK1"),
        (' [FEN "B:WK32:BK1."] ', "B:WK32:BK1"),
        ("W:W:B1", "W:W:B1"),
        ("B:W5:B", "B:W5:B"),
        ("W:W:B", "W:W:B"),
        # white men may stand on 29-32 and black men on 1-4; kings anywhere
        ("W:W32,31,30,29,K5:BK28,4,3,2,1", "W:WK5,29,30,31,32:B1,2,3,4,K28"),
        ("B:WK1,K2:BK31,K32", "B:WK1,K2:BK31,K32"),
        (INITIAL_FEN, INITIAL_FEN),
    ]

    INVALID = [
        "", "   ", "W", "W:W5", "W:W5:B9:", "X:W5:B9", "w:W5:B9", "W:w5:b9",
        "W:B9:W5",               # lists in the wrong order
        "W:W0:B9", "W:W33:B9", "W:W100:B9", "W:WK33:B9", "W:W-1:B9",
        "W:W5,5:B9", "W:W5,K5:B9", "W:W5:B5", "W:WK5:BK5",
        "W:W1:B9", "W:W4:B9", "B:W9:B29", "B:W9:B32",
        "W:W5,:B9", "W:W,5:B9", "W:W5,,6:B9", "W:W 5:B9", "W:W5 ,6:B9",
        "W:Wk5:B9", "W:WKK5:B9", "W:W5K:B9", "W:W05:B9", "W:Wx:B9",
        "W:W5;B9", "W:W5:B9..", "[FEN W:W5:B9]", '[FEN "W:W5:B9"', "W :W5:B9",
        "W:W5:B9\nW", "W:W5\n:B9",
        # spaces inside the FEN, leading zeros
        "W: W5:B9", "W:W5 :B9", "W:W5: B9", "W:WK 5:B9", "W:W5:B9 .", "W:WK05:B9", "W:W5:B09",
        # the wrapper is exactly [FEN "..."]; the final dot goes inside it
        '[FEN "W:W5:B9"].', '[FEN  "W:W5:B9"]', '[FEN"W:W5:B9"]', '[FEN " W:W5:B9"]',
        '[FEN "W:W5:B9 "]', '[FEN "W:W5:B9" ]', '[ FEN "W:W5:B9"]', '[fen "W:W5:B9"]', '[FEN ""]',
    ]

    def test_valid(self):
        for text, canonical in self.VALID:
            with self.subTest(text=text):
                p = parse_fen(text)
                self.assertEqual(to_fen(p), canonical)
                self.assertEqual(parse_fen(canonical), p)

    def test_invalid(self):
        for text in self.INVALID:
            with self.subTest(text=text):
                with self.assertRaises(FenError):
                    parse_fen(text)

    def test_round_trip_random(self):
        rng = random.Random(4242)
        for _ in range(500):
            p = random_position(rng)
            f = to_fen(p)
            self.assertEqual(parse_fen(f), p)
            self.assertEqual(to_fen(parse_fen(f)), f)
            self.assertEqual(to_fen(parse_fen('[FEN "%s."]' % f)), f)


# ---------------------------------------------------------------------------
# Colour-swap symmetry
# ---------------------------------------------------------------------------
def random_position(rng):
    """Pseudo-random valid position (any number of pieces from 0 to 24)."""
    count = rng.choice([0, 1, 2, 3, 4, 6, 8, 10, 12, 14, 16, 20, 24])
    king_prob = rng.choice([0.0, 0.2, 0.5, 0.9])
    board = {}
    for rc in rng.sample(ALL_SQUARES, count):
        colour = rng.choice((WHITE, BLACK))
        is_king = rng.random() < king_prob
        if not is_king and ((colour == WHITE and rc[0] == 0) or
                            (colour == BLACK and rc[0] == 7)):
            is_king = True       # men cannot stand on their promotion row
        board[rc] = (colour, is_king)
    return Position(rng.choice((WHITE, BLACK)), board)


def mirror(position):
    """Swap colours, rotate the board 180 degrees, swap the side to move."""
    board = {(7 - r, 7 - c): (opponent(colour), is_king)
             for (r, c), (colour, is_king) in position.pieces()}
    return Position(opponent(position.side), board)


class TestSymmetry(unittest.TestCase):

    def test_mirror_is_involution_and_square_map(self):
        for n in range(1, 33):
            r, c = square_to_rc(n)
            self.assertEqual(rc_to_square((7 - r, 7 - c)), 33 - n)
        self.assertEqual(mirror(parse_fen(INITIAL_FEN)),
                         parse_fen("B:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"))

    def test_colour_swap_symmetry(self):
        rng = random.Random(20261112)
        with_captures = 0
        for i in range(400):
            p = random_position(rng)
            with self.subTest(i=i, fen=to_fen(p)):
                self.assertEqual(mirror(mirror(p)), p)
                self.assertEqual(successors(mirror(p)), {mirror(s) for s in successors(p)})
                moves = legal_moves(p)
                if moves and moves[0].is_capture():
                    with_captures += 1
                    keys = {m.key() for m in moves}
                    self.assertEqual(len(keys), 1)
                    # same keys on the mirrored side
                    self.assertEqual(keys, {m.key() for m in legal_moves(mirror(p))})
        self.assertGreater(with_captures, 50)

    def test_symmetry_along_games(self):
        # Random games from the initial position: every visited position is checked.
        rng = random.Random(7)
        for _game in range(20):
            p = parse_fen(INITIAL_FEN)
            for _ply in range(80):
                succ = successors(p)
                self.assertEqual(successors(mirror(p)), {mirror(s) for s in succ})
                if not succ:
                    break
                p = rng.choice(sorted(succ, key=to_fen))


# ---------------------------------------------------------------------------
# Further rule properties
# ---------------------------------------------------------------------------
class TestRuleProperties(unittest.TestCase):

    def test_man_never_captures_more_than_three(self):
        rng = random.Random(99)
        for _ in range(300):
            p = random_position(rng)
            for m in legal_moves(p):
                if not m.piece[1]:
                    self.assertLessEqual(len(m.captured), 3)
                    self.assertNotIn(1, m.key()[3])   # a man never takes a king

    def test_piece_counts(self):
        rng = random.Random(5)
        for _ in range(300):
            p = random_position(rng)
            n = len(p.pieces())
            for m in legal_moves(p):
                from rules import apply_move
                q = apply_move(p, m)
                self.assertEqual(len(q.pieces()), n - len(m.captured))
                self.assertEqual(q.side, opponent(p.side))

    def test_perft_basics(self):
        self.assertEqual(perft(parse_fen(INITIAL_FEN), 0), 1)
        self.assertEqual(perft(parse_fen("W:W30:BK26,K27"), 0), 1)
        self.assertEqual(perft(parse_fen("W:W30:BK26,K27"), 1), 0)
        self.assertEqual(perft(parse_fen("W:W30:BK26,K27"), 3), 0)
        self.assertEqual(perft(parse_fen("W:W:B1"), 1), 0)
        self.assertEqual(perft(parse_fen(INITIAL_FEN), 1), 7)
        self.assertEqual(perft(parse_fen(INITIAL_FEN), 2), 49)

    def test_side_without_pieces_has_no_moves(self):
        self.assertEqual(successors(parse_fen("W:W:BK1,5")), set())
        self.assertEqual(successors(parse_fen("B:W30:B")), set())


# ---------------------------------------------------------------------------
# Command-line interface
# ---------------------------------------------------------------------------
class TestCli(unittest.TestCase):

    def run_batch(self, text):
        out = io.StringIO()
        dama_ref.batch(io.StringIO(text), out)
        return out.getvalue()

    def test_succ_lines_sorted_unique(self):
        lines = dama_ref.succ_lines("W:WK22:B4,10,11,18,19,26")
        self.assertEqual(lines, ["B:WK29:B4"])
        lines = dama_ref.succ_lines(INITIAL_FEN)
        self.assertEqual(lines, sorted(set(lines)))
        self.assertEqual(len(lines), 7)
        self.assertEqual(lines, sorted(lines, key=lambda s: s.encode("ascii")))

    def test_batch(self):
        text = ("succ W:W10:B6,7\n"
                "perft %s 2\n"
                "succ W:W30:BK26,K27\n"
                "succ W:W1:B9\n"
                "perft W:W5:B9 x\n"
                "frobnicate\n"
                "\n"
                'succ [FEN "W:W10:B6,7."]\n'
                'perft [FEN "W:W10:B6,7"] 0\n') % INITIAL_FEN
        out = self.run_batch(text).split("\n")
        self.assertEqual(out[0:2], ["B:WK3:B7", "."])
        self.assertEqual(out[2:4], ["49", "."])
        self.assertEqual(out[4], ".")
        for i in (5, 7, 9, 11):
            self.assertTrue(out[i].startswith("ERRORE "), out[i])
            self.assertEqual(out[i + 1], ".")
        self.assertEqual(out[13:17], ["B:WK3:B7", ".", "1", "."])
        self.assertEqual(out[17:], [""])

    def test_batch_keeps_the_fen_as_written(self):
        # the batch line is not re-tokenised: inner spaces are still rejected
        text = ('succ [FEN  "W:W10:B6,7"]\n'
                "succ W:W10, 6:B7\n"
                "perft W:W10:B6,7 1001\n"
                "perft W:W10:B6,7   01\n"
                "succ\tW:W10:B6,7\t\n")
        out = self.run_batch(text).split("\n")
        for i in (0, 2, 4):
            self.assertTrue(out[i].startswith("ERRORE "), out[i])
            self.assertEqual(out[i + 1], ".")
        self.assertEqual(out[6:], ["1", ".", "B:WK3:B7", ".", ""])

    def test_main_exit_codes(self):
        old_out, old_err = sys.stdout, sys.stderr
        try:
            sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
            self.assertEqual(dama_ref.main(["succ", "W:W10:B6,7"]), 0)
            self.assertEqual(sys.stdout.getvalue(), "B:WK3:B7\n")
            sys.stdout = io.StringIO()
            self.assertEqual(dama_ref.main(["perft", "W:W10:B6,7", "1"]), 0)
            self.assertEqual(sys.stdout.getvalue(), "1\n")
            self.assertEqual(dama_ref.main(["succ", "W:W33:B1"]), 2)
            self.assertEqual(dama_ref.main(["perft", "W:W5:B9", "-1"]), 2)
            self.assertEqual(dama_ref.main(["perft", "W:W5:B9"]), 2)
            self.assertEqual(dama_ref.main(["succ"]), 2)
            self.assertEqual(dama_ref.main([]), 2)
            self.assertEqual(dama_ref.main(["nonsense"]), 2)
        finally:
            sys.stdout, sys.stderr = old_out, old_err


# ---------------------------------------------------------------------------
# Regression against ref/PERFT.txt (small depths only, to keep selftest fast).
# These numbers were produced by this implementation itself: the test only
# protects against accidental changes, it is not an independent check.
# ---------------------------------------------------------------------------
class TestPerftRegression(unittest.TestCase):

    def test_perft_file(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PERFT.txt")
        if not os.path.exists(path):
            self.skipTest("PERFT.txt not generated yet")
        checked = 0
        with open(path, encoding="ascii") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                fen, depth, count = line.split()
                if int(count) <= 20000:
                    self.assertEqual(perft(parse_fen(fen), int(depth)), int(count), line)
                    checked += 1
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
