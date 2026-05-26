#!/usr/bin/env python3
"""Merge new rows into accumulated rows and write result to stdout.
Usage: merge_rows.py <accumulated_file> <new_rows_file>
"""
import json, sys

a = json.load(open(sys.argv[1]))
b = json.load(open(sys.argv[2]))
a.extend(b)
json.dump(a, open(sys.argv[1], 'w'), ensure_ascii=False)
print(len(b))
