#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility alias -> goldentoken.py --uninstall."""
import sys
import goldentoken

if __name__ == "__main__":
    sys.exit(goldentoken.main(["--uninstall", *sys.argv[1:]]))
