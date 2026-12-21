# Vriska Horns, split for printing

A remix of **"Vriska Horns R&L"** by **MST3P** (Thingiverse, 26 Sep 2017):
<https://www.thingiverse.com/thing:2551720>

Each horn is cut in half lengthwise so both halves lie **flat on the print bed**
(cut face down, no supports for the horn body). The halves are joined with
**square pegs** that glue into square **sockets** in the cut faces.

> Homestuck and Vriska Serket belong to their respective rights holders.
> This is unofficial fan work, not affiliated with or endorsed by them.

## What is in this archive

```
original/   Vriska_L.stl, Vriska_R.stl            unmodified files by MST3P
stl/        Vriska_{L,R}_half1.stl / _half2.stl   the four printable halves
            Vriska_{L,R}_pegs.stl                 pegs, 0.25 mm clearance per side
            Vriska_{L,R}_pegs_tol015.stl          pegs, 0.15 mm clearance per side
            Vriska_{L,R}_pegs_tol010.stl          pegs, 0.10 mm clearance per side
scripts/    Python scripts that generate everything in stl/ from original/
LICENSE.md  licenses (models: CC BY, scripts: MIT)
```

## Printing

- **Scale:** the files are already scaled **x25** (original base plate 1.8 units -> **45 mm**).
  Each horn is about 197 mm tall. To change the size, scale the *original* and re-run the scripts
  (see below), or scale the finished parts uniformly **including the pegs**.
- **Parts per horn:** 1x `half1`, 1x `half2` (they are mirror images, do not print two of the same),
  1x pegs file. Print left and right horns the same way.
- **Half size:** about 197 x 83 x 22.5 mm (L) and 196 x 78 x 22.5 mm (R), so one half fits on a
  256 mm bed.
- **Sockets** open onto the build plate; they print as plain blind pockets with a short bridge at
  the top. No supports needed.
- **Pegs** print lying down. They are small (3-6 mm): PETG or another tough material is a good idea.
- **Base plate:** it stands on edge as a thin half-disc (~3.7 mm). If it lifts at a corner, use a
  brim (5-8 mm), clean the bed, slow the first layer, and keep drafts away.

### Peg fit

Sockets are always peg width + 0.5 mm (6.5 mm socket for a 6 mm peg). The three peg sets only
change the peg width:

| File suffix | Clearance per side | Peg width at the 6 mm size |
|---|---|---|
| (none)     | 0.25 mm | 6.0 mm |
| `_tol015`  | 0.15 mm | 6.2 mm |
| `_tol010`  | 0.10 mm | 6.3 mm |

The default set (0.25 mm) is a little loose on at least one printer; try `_tol015` first.
The tighter sets are untested.
Pegs are 0.5 mm shorter than both pockets together, leaving room for glue at the socket floors.
Use cyanoacrylate or epoxy.

## Changes made to the original

The files by MST3P were modified as follows (CC BY requires this notice):

1. **Repaired:** the originals are open surface shells (base plate, tube, tip, each with open rims).
   Open rims were capped and the three shells unioned into one watertight solid per horn.
2. **Scaled** x25.
3. **Cut** at the horn's plane of symmetry (x = 0) into two halves and rotated so the cut face
   lies flat at z = 0.
4. **Sockets** (square, depth 3.5-7 mm, sizes 3-6 mm shrinking toward the tip, at least 1.6 mm
   wall around each) were cut into both halves, with 5 positions per horn.
5. **Pegs** were generated as separate parts.

Checks done by the scripts: every socket lies fully inside the material, no peg collides with either
half, and re-joined halves equal the original volume minus the sockets.

## Rebuilding / changing parameters

```
pip install -r scripts/requirements.txt
bash scripts/run_all.sh
```

Useful knobs at the top of `scripts/build.py`: `PEG` (nominal peg width), `TOL` (clearance),
`DEPTH`, `WALL` (minimum wall), and `S` (scale factor, currently 25.0).
`scripts/pegs_tolerance.py` makes the alternative peg sets (`TOLS` list).
Requires Python 3.9+.

## Credits and license

- Original horn design: **MST3P**, <https://www.thingiverse.com/thing:2551720>,
  licensed under **Creative Commons Attribution (CC BY)**.
- Remix (split, sockets, pegs): <your name / link here>, also CC BY 4.0.
- Scripts: MIT.

Details in [LICENSE.md](LICENSE.md).
