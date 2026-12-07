"""Astral Age Sprint — entrypoint.

Copies the pre-made stills sheet (keyframes.jpg) to the output directory
as entry.png and prints its path. The video itself was generated before
entry by generate_video.py (see README.md); this program only hands in
the sheet, as the competition requires.
"""

import os
import shutil

out = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
shutil.copyfile(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyframes.jpg"),
    out,
)
print(out)
