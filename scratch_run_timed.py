#!/usr/bin/env python3
import subprocess
import sys
import time

BIN = r"C:\Users\Joaquin ERE\Desktop\goldentokens\bin\img.py"

args = sys.argv[1:]
t0 = time.perf_counter()
r = subprocess.run([sys.executable, BIN] + args, capture_output=True, text=True)
t1 = time.perf_counter()
print(f"--- ms={round((t1-t0)*1000,1)} ---")
print("stdout:", r.stdout.strip())
if r.stderr.strip():
    print("stderr:", r.stderr.strip())
print("rc:", r.returncode)
