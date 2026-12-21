#!/usr/bin/env bash
# Rebuilds everything in stl/ from original/. Run from anywhere.
set -e
cd "$(dirname "$0")"
python3 weld.py             # repair + weld the original shells into closed solids (work/)
python3 final.py            # scale x25, cut in half, sockets, pegs (stl/, work/pegs.json)
python3 pegs_tolerance.py   # tighter peg sets
