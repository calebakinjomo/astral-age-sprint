# Astral Age — One Minute of Star Magic

[![Astral Age Sprint](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/c/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/calebakinjomo/astral-age-sprint/rank.svg)](https://make.fun/c/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![Reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/calebakinjomo/astral-age-sprint/reward.svg)](https://make.fun/c/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 60-second vertical pilot for an 80s New Age space magic fantasy series,
entered in [Astral Age Sprint: One Minute of Star Magic](https://make.fun/c/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
on make.fun.

## The pilot

A hooded traveller crosses a chrome ridge under a nebula sky, walks a
crystal forest, raises a glowing sigil in their palm, opens a chrome
monolith gate, falls through a tunnel of stars, crosses a floating crystal
city, is crowned in starlight — and returns to the ridge holding the
crystal, remembered by the sky. Eight shots, one traveller, first frame to
last.

## How it was made

Everything in the video is original and generated procedurally by the
program in this repository — no stock footage, art, music, or borrowed
characters.

- `generate_video.py` — the generator. It draws every frame from scratch
  with numpy + PIL (nebula fields, starfields, the hooded traveller,
  sigils, crystals, chrome geometry), synthesises an original synth-pad
  soundtrack (chord pads, shimmer notes, wind), and assembles the 60 s
  1080x1920 H.264 + AAC video with ffmpeg. Run it with
  `python3 generate_video.py` (use `--test` to render just the 8
  sampling-time stills).
- `video.mp4` — the finished pilot (60 s, 1080x1920, H.264 + AAC).
- `keyframes.jpg` — the sheet of 8 stills, made from `video.mp4` with the
  exact commands in the competition kit.
- `main.py` — the entrypoint make.fun runs: it copies `keyframes.jpg` to
  `/output/entry.png` and prints that path (standard library only).
