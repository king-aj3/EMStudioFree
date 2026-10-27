# openems_lumped_guard — frozen grids

`grids.json`: three openEMS grids (mesh lines in mm, 9 significant figures)
and the time step openEMS v0.37.0-rc1 itself printed for each
("FDTD timestep is: …"), measured 2026-10-20 on the home Linux box:

| grid | lines (x, y, z) | openEMS step | where it came from |
|---|---|---|---|
| `dipole` | 47 x 37 x 85 | 2.01965e-12 s | the product's own strip dipole with a lumped port in the load gap (`lumped_load_openems`, `zmat_line`), read back from openEMS's XML |
| `ragged` | 26 x 15 x 23 | 8.16263e-13 s | CSXCAD-smoothed random lines with a 0.3 mm sliver (`build-logs/openems-lumped-element-2026-10-20/build/scripts/dt_replica_probe.py`, case `ragged`) |
| `bar` | 47 x 47 x 93 | 9.21069e-13 s | the product's 2 x 2 mm bar dipole with 2 mm gaps (a `lumped_load_openems` development run) |

They pin the deck's copy of openEMS's time-step formula
(`emstudio/solvers/openems/lumped.py`, `_ld_dt0`) to openEMS's own number:
the stability guard rests on it. Regenerate only from a real openEMS run,
never from the copy itself.
