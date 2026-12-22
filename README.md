# Corgi Astronaut Slurping Ramen in Zero Gravity

[![make.fun competition](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![make.fun rank](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/lerrboyy/corgi-ramen-20261223/rank.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/leaderboard)
[![make.fun reward](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/lerrboyy/corgi-ramen-20261223/reward.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/leaderboard)

A cheerful corgi in a tiny astronaut suit floats beside a porthole window
overlooking Earth, wrestling a drifting cup of instant ramen with chopsticks:
noodles escape, toppings spiral away, steam curls into a heart.

Pure Python stdlib: a hand-written scanline rasterizer renders the scene at
2x supersampling, box-downsamples to 1024x1024, and encodes the PNG itself
(zlib/struct). No PIL, no fonts, deterministic output.

Run: `python3 main.py` — writes `entry.png` to `$MAKEFUN_OUTPUT_DIR`,
else `$OUTPUT_DIR`, else `/output`.
