#!/usr/bin/env python3
"""Reference move generator for Italian draughts (docs/INTERFACCIA_CLI.md).

    python3 ref/dama_ref.py succ <fen>
    python3 ref/dama_ref.py perft <fen> <depth>
    python3 ref/dama_ref.py batch            (commands on standard input)
    python3 ref/dama_ref.py selftest

Certificates (docs/CERTIFICATI.md, see ref/cli_certificati.py):

    python3 ref/dama_ref.py oracolo <grafo> [--certificato <tipo> <W|B> <radice>]
    python3 ref/dama_ref.py cert --richiesta <tipo> <W|B> <radice> [--grafo <file>]
                                 [--db finta <file>] [--pacchetto <dir|file>]... <cert>
    python3 ref/dama_ref.py corpus [<corpus folder>]
    python3 ref/dama_ref.py genera <folder> [--seme <n>] [--grafi <n>]

Exit codes: 0 success; 2 invalid input (message on standard error);
selftest: 0 if all tests pass, 1 otherwise; cert: 0 valid, 1 not valid, 2 usage.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fen import FenError, parse_fen, to_fen  # noqa: E402
from rules import perft, successors  # noqa: E402


class InputError(ValueError):
    pass


def succ_lines(fen_text):
    position = parse_fen(fen_text)
    # Canonical FENs are ASCII, so str ordering equals byte ordering.
    return sorted(to_fen(p) for p in successors(position))


MAX_DEPTH = 1000


def parse_depth(text):
    """Decimal digits only, value 0..1000 (INTERFACCIA_CLI.md 2)."""
    if not re.fullmatch(r"[0-9]+", text):
        raise InputError("depth must be a non-negative integer: %r" % text)
    depth = int(text)
    if depth > MAX_DEPTH:
        raise InputError("depth above %d: %r" % (MAX_DEPTH, text))
    return depth


def perft_lines(fen_text, depth_text):
    depth = parse_depth(depth_text)
    position = parse_fen(fen_text)
    return [str(perft(position, depth))]


def run_command(words):
    """Run 'succ <fen>' or 'perft <fen> <depth>' given as a list of words.

    The FEN may contain a space (wrapper [FEN "..."]), so for succ the FEN is
    everything after the command and for perft everything between the command
    and the last word.
    """
    if not words:
        raise InputError("empty command")
    cmd = words[0]
    if cmd == "succ":
        if len(words) < 2:
            raise InputError("usage: succ <fen>")
        return succ_lines(" ".join(words[1:]))
    if cmd == "perft":
        if len(words) < 3:
            raise InputError("usage: perft <fen> <depth>")
        return perft_lines(" ".join(words[1:-1]), words[-1])
    raise InputError("unknown command %r" % cmd)


_SPACE = " \t\r\n"


def run_line(line):
    """Run one batch line.  The line is not re-tokenised: the FEN is passed on
    exactly as written (so spaces inside it are still seen and rejected)."""
    line = line.strip(_SPACE)
    if not line:
        raise InputError("empty line")
    cut = len(line)
    for ch in " \t":
        i = line.find(ch)
        if i != -1:
            cut = min(cut, i)
    cmd, rest = line[:cut], line[cut:].strip(_SPACE)
    if cmd == "succ":
        if not rest:
            raise InputError("usage: succ <fen>")
        return succ_lines(rest)
    if cmd == "perft":
        cut = max(rest.rfind(" "), rest.rfind("\t"))
        if cut == -1:
            raise InputError("usage: perft <fen> <depth>")
        return perft_lines(rest[:cut], rest[cut + 1:])
    raise InputError("unknown command %r" % cmd)


def batch(stdin, stdout):
    for line in stdin:
        try:
            out = run_line(line)
        except (InputError, FenError) as e:
            out = ["ERRORE " + " ".join(str(e).split())]
        for o in out:
            stdout.write(o + "\n")
        stdout.write(".\n")
        stdout.flush()
    return 0


def selftest():
    import unittest
    here = os.path.dirname(os.path.abspath(__file__))
    suite = unittest.defaultTestLoader.discover(here, pattern="test_*.py", top_level_dir=here)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


def main(argv):
    # Always write "\n" line ends, also with the Windows Python.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    if len(argv) < 1:
        sys.stderr.write(__doc__)
        return 2
    cmd = argv[0]
    if cmd == "batch":
        if len(argv) != 1:
            sys.stderr.write("usage: batch (no arguments)\n")
            return 2
        return batch(sys.stdin, sys.stdout)
    if cmd == "selftest":
        return selftest()
    if cmd in ("oracolo", "cert", "corpus", "genera"):
        import cli_certificati
        return cli_certificati.main(cmd, argv[1:])
    if cmd in ("succ", "perft"):
        try:
            out = run_command(argv)
        except (InputError, FenError) as e:
            sys.stderr.write("errore: %s\n" % e)
            return 2
        for o in out:
            sys.stdout.write(o + "\n")
        return 0
    sys.stderr.write("unknown subcommand %r\n%s" % (cmd, __doc__))
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
