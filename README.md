# stlsplit

Splits an STL into **two halves that lie flat on the print bed** and automatically places
**square pegs (separate parts) and sockets (in the cut faces)** so the halves can be glued
together accurately. Built for round / ball-like models, but works on any closed shape.

## Install

```
pip install -r requirements.txt     # Python 3.9+
```

## Use

```
python stlsplit.py ball.stl
python stlsplit.py ball.stl --fit-mm 120 --tol 0.15      # resize first, tighter fit
python stlsplit.py head.stl --axis y --offset 5          # cut 5 mm off-centre, perpendicular to y
python stlsplit.py ball.stl --peg 8 --max-pegs 6         # fewer, bigger pegs
```

Output goes to `<name>_split/`:

| File | What |
|---|---|
| `<name>_half1.stl`, `<name>_half2.stl` | the halves, cut face down at z=0, centred on the bed |
| `<name>_pegs.stl` | all pegs lying flat in rows, print once (PETG or similar recommended) |
| `<name>_report.json` | axis, cut position, and every peg's position, size, socket size and depth |

## Options

| Option | Default | Meaning |
|---|---|---|
| `--axis auto/x/y/z` | auto | cut plane is perpendicular to this axis (auto = largest cut face) |
| `--offset MM` | 0 | cut position from the bounding-box centre |
| `--scale F`, `--fit-mm MM` | 1 | resize first (the file is assumed to be in mm) |
| `--peg MM` | 6 | largest peg width; 83 %, 67 % and 50 % sizes fill thinner areas (minimum 2 mm) |
| `--tol MM` | 0.15 | clearance per side, socket = peg + 2 x tol |
| `--wall MM` | 1.6 | minimum material around every socket and under its floor |
| `--depth-ratio` | 1.15 | socket depth = ratio x peg width |
| `--max-pegs N` | 10 | total peg limit |
| `--spacing MM` | 3 x peg | minimum distance between big pegs |
| `--no-pegs` | | only split |
| `--bed MM` | 256 | only used for a "half is bigger than your bed" warning |

## How it works

1. **Repair:** a clean closed mesh is used as is (hollow ones too). Otherwise open rims are capped,
   separate shells are welded, and the result is checked to be a valid solid.
2. **Cut** through the middle (or `--offset`), flip one half so both sit cut-face-down.
3. **Place pegs:** the region where a socket with wall fits in *both* halves is computed at each
   peg size. Pegs are then spread out by greedy farthest-point sampling, biggest size first, with
   smaller sizes filling thinner regions.
4. **Verify each peg** with boolean operations in both halves: the socket, the wall around it and the
   floor under it must be solid material, or the peg is not placed.
5. Sockets are cut and the pegs are exported (length = 2 x socket depth - 0.5 mm, so they never
   bottom out, with chamfered ends).

## Limits

- **Thin shells** (hollow balls with a wall under about 6-7 mm) have no room for pegs. The tool says
  so instead of placing bad ones. Try `--wall 0.8` and a smaller `--peg`, or use another joint such
  as a lip or magnets.
- Meshes that can't be turned into a closed solid are rejected with a message; fix them in
  Blender or Meshmixer first.
- Only a single flat cut. No multi-part splits for beds smaller than the half (it warns).
- Pegs are square and axis-aligned with the cut face's main direction. Press-fit tuning is up to you:
  start with `--tol 0.15` and change it for your printer.

## License

MIT, see below.

```
MIT License. Copyright (c) 2026 Lea Zeilinger
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions: the above copyright notice and this
permission notice shall be included in all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```
