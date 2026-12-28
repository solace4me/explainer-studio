# Explainer Studio

Turns a script, a voice recording and doodle images into captioned 9:16 and 16:9 videos at 1080p.
The full plan is in `docs/Content_Creation_Software_PRD_V2.pdf`.

## What you need

- Python 3.10 or newer
- FFmpeg (the `ffmpeg` and `ffprobe` commands)

No Python packages are needed to make videos from a recording. Double click `check_laptop.bat` to see what you already have. It installs nothing and saves its results in `reports/laptop.txt`.

## Make a video

1. Edit `projects/video-01/script.md`.
2. Record yourself reading the script, in order. Save it in `projects/video-01/assets/` as `voice.m4a`, `voice.wav` or `voice.mp3`.
3. Open a terminal in this folder and run:

```
python make.py check projects/video-01
python make.py render projects/video-01
```

The videos and `.srt` captions appear in `projects/video-01/exports/`. Add `--format 9x16` to make only the vertical one.

## Use your cloned voice

Double click `voice.bat` for a menu. The usual steps are:

1. Write `script.md` for the video.
2. Choose **1** to create the voice. Only new or changed lines are made.
3. Listen to the lines. Choose **2** to make another version of one line, or **3** to go back.
4. Choose **4** to make the videos. Their names end in `_cloned`, so they never replace videos made from your own recording.

To save a better voice later, record yourself reading `brand/sample_paragraph.txt`, then choose **5** and give it a new name. Older videos keep the voice they were made with.

If a word is said wrongly, add it to `brand/pronunciation.json`, for example `{"VPN": "V P N"}`. Captions keep the normal spelling.

The voice tool needs `voice_test.bat` to have been run once. Voices are kept in `private/`, which git ignores. Only clone your own voice, or one you have permission to use.

## Script format

Each scene starts with `## hook`, `## story`, `## solution` or `## takeaway`. Below it you can set `headline:`, `image:` (a PNG or JPG in `assets/`) and `motion:` (`in`, `out` or `none`). Everything after that is spoken, one sentence per line.

## Look and style

Colours, font, caption size and layout live in `brand/brand.json` and apply to every project. The starter doodles were drawn for this project. Their editable SVG files are in `projects/video-01/assets/svg/`.

## Current limits

- Caption timing is estimated from the pauses in your recording, so single words can be slightly early or late. Whisper timing is the next step.
- Not built yet: avatar, background removal, thumbnails, rights records, music and the web screens. All remain required or planned in the PRD.
- Voice recordings, videos, models and keys are kept out of git by `.gitignore`.

## Run the tests

```
python -m unittest discover -s tests
```
