# stlsplit

Splits an STL into **two halves that lie flat on the print bed** and automatically places
**square pegs (separate parts) and sockets (in the cut faces)** so the halves can be glued
together. Built for round / ball-like models, but works on any closed shape.

## Install

```bash
pip install -e ".[dev]"
```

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

## CLI Usage

```bash
stlsplit model.stl
stlsplit ball.stl --fit-mm 120 --tol 0.15
stlsplit model.stl --axis x --offset 5 -o out_dir
```

Outputs (defaulting to `<name>_split/` next to the input file):
- `<name>_half1.stl`, `<name>_half2.stl` — cut face down, independently centered on the bed (`z = 0`)
- `<name>_pegs.stl` — all chamfered pegs laid flat in rows
- `<name>_report.json` — summary of cut axis, face area, pegs, and extents

### Coordinate frame in `<name>_report.json`

Peg `x`, `y`, and `angle_deg` values are in the **cut-face frame of `half1`** (after rotating the selected cut axis to `+Z` and shifting the cut plane to `z = 0`, *before* each half is independently re-centered on the print bed). In `half2`'s un-centered local frame, sockets are mirrored across the X-axis (`y -> -y`, `angle_deg -> -angle_deg`) because `half2` is flipped 180° about X to lie cut-face down.

### Scaling

`--scale` and `--fit-mm` are mutually exclusive; pass one or the other.

### Cavity repair note

When repairing a broken multi-shell mesh, `stlsplit` preserves nested hollow cavities using even-odd containment (depth 0 added, depth 1 subtracted, depth 2 added, etc.). Coincident duplicate shells are deduplicated first, and overlapping non-nested shells are unioned.

## Python API

```python
from pathlib import Path
from stlsplit import SplitConfig, SplitPipeline

config = SplitConfig(input_path=Path("model.stl"), fit_mm=120.0, tolerance=0.15)
result = SplitPipeline(config).run()
# result.top_half and result.bottom_half already have peg sockets carved.
```

## Tests

```bash
pytest
```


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
