#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility alias. The real installer is goldentoken.py (by risk level).
   `python install.py` = MEDIUM level (balanced). To choose a level:
     python goldentoken.py --safe | --medium | --dangerous | --uninstall
"""
import sys
import goldentoken

if __name__ == "__main__":
    print("[install.py] delegating to goldentoken.py --medium (use goldentoken.py to choose a level)\n")
    sys.exit(goldentoken.main(["--medium", *sys.argv[1:]]))
