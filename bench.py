"""Замер: python bench.py C:\\"""
import sys, time
from backend.scanner import Scanner

for workers in (4, 8, 16, 32):
    s = Scanner(sys.argv[1])
    t = time.perf_counter()
    s.run(workers)
    print(f"потоков {workers}: {time.perf_counter() - t:.1f} с, файлов {s.files}")
