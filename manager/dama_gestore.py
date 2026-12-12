#!/usr/bin/env python3
"""Entry point of the minimal manager: python3 -I -B manager/dama_gestore.py <crea|esegui|stato> ..."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gestore.principale import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
