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

## Moving drawings

If a scene's `image:` is an `.svg` file, its lines draw themselves on screen. A `.png` stays still. Add `data-move="shake"`, `pulse`, `bob` or `march` to a group or shape in the SVG to keep it moving afterwards. `projects/video-03/assets/svg/` has examples.

## The presenter

Write `presenter: face_1_office` in a scene, instead of `image:`, to show the presenter speaking. The name is a picture in `private/person/faces/`. Then drag the project folder onto `her_video.bat`. It makes her voice, her head movement and blinks, her lips, and the finished videos. Finished steps are kept, so it can be run again after a stop.

Set up once, in this order: `voice_test.bat`, `avatar_test.bat`, `musetalk_setup.bat`. They need an NVIDIA card with 4 GB, and MuseTalk downloads about 4 GB. `person.bat` creates a fictional face and `her_voice.bat` designs a voice.

Only use a real person's face or voice with their clear permission. Label videos with the presenter as AI generated when you publish them.

The head movement comes from Ampixa talkinghead and the lips from [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk). Model versions are pinned in `studio/musetalk.py`. Models keep their own licences, which are saved beside them in `models/`.

## Current limits

- Caption timing is estimated from the pauses in the recording, so single words can be slightly early or late.
- The presenter suits a front facing portrait and small head movements. Her lips stay slightly open in pauses.
- Thumbnails, rights records, music and the web screens are planned in the PRD.
- Voice recordings, videos, models and keys are kept out of git by `.gitignore`.

## Run the tests

```
python -m unittest discover -s tests
```
