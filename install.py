#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alias de compatibilidad. El instalador real es goldentoken.py (por nivel de riesgo).
   `python install.py` = nivel MEDIO (equilibrado). Para elegir nivel:
     python goldentoken.py --safe | --medium | --dangerous | --uninstall
"""
import sys
import goldentoken

if __name__ == "__main__":
    print("[install.py] delega en goldentoken.py --medium (usa goldentoken.py para elegir nivel)\n")
    sys.exit(goldentoken.do_install("medium"))
