# Explainer Studio

Turns a script, a voice recording and doodle images into captioned 9:16 and 16:9 videos at 1080p.
The full plan is in `docs/Content_Creation_Software_PRD_V2.pdf`.

## What you need

- Python 3.10 or newer
- FFmpeg (the `ffmpeg` and `ffprobe` commands)

No Python packages are needed to make videos from a recording. Double click `check_laptop.bat` to see what you already have. It installs nothing and saves its results in `reports/laptop.txt`.

## The studio window

Double click `studio.bat`. The studio opens in its own window and shows seven steps for each video: script, voice, presenter, video, thumbnails, description and export. Every step explains what it does, shows its progress and lets you check the result. **Make everything** runs them all. Keep the black window open while you work.

**Writing helper.** It writes headlines, thumbnail ideas, titles and descriptions from your script, on this computer. It uses the Qwen3 4B model that `person.bat` downloads, and a small engine ([llama.cpp](https://github.com/ggml-org/llama.cpp), 32 MB) that the window offers to download. Always read what it writes.

**New drawings.** In step 1, every scene gets suggestions made from the hand made icons in `studio/icons.py`, such as a QR sticker leading to a payment page with a warning sign. You can also build your own from two icons and a sign. For anything else, the picture AI can try, and its picture is traced into lines.

**Diagrams with words.** The writing helper suggests diagrams by itself: steps with arrows, lists of things to do or avoid, or two sides such as before and after. A new video gets up to two of them without being asked. In step 1 you can use a suggestion, ask for **Another idea**, say in your own words what it should show, or change its words. Suggestions that turn a warning into advice are refused. To choose an icon yourself, start a line with its name, such as `[phone] Fake call`. A diagram needs the whole screen, so it cannot be shown beside the presenter.

**Backgrounds.** Step 4 offers plain, glow, dots, grid and waves. To use your own picture, save it as `background.png` or `background.jpg` in the video's `assets` folder. It is made soft and dark so that words stay readable.

**Cartoon presenter.** Besides the realistic presenters there is `cartoon_ada`, a character drawn by the studio itself. Choose her under **Presenter for this video** in step 1, or for one scene at a time. Her mouth follows the sounds of each word, she blinks and moves her head, and she can share the screen with a drawing. She needs no clips, no graphics card and no AI face model, so step 3 is skipped.

**Camera movement.** When a realistic presenter has the screen to herself, the camera moves slowly closer and back again. Write `motion: none` in a scene to keep it still.

**Presenter with a drawing.** A scene can show both: she sits below the drawing in tall videos and beside it in wide ones. This works for looks that also have a `_navy` picture in `private/person/faces/`.

**Music and sound effects.** Step 4 offers three moods. The studio composes the music itself, to the exact length of the video, and lowers it while the voice speaks. No music file or sample is used.

**Export.** Collects the finished files in `Videos\Explainer Studio` with clear names. Files from an earlier export that no longer belong are moved to `Older files`.

**Rights record.** The studio knows its own pictures by their exact content, kept in `brand/made.json`, not by their file names. Pictures used only in thumbnails are included. Step 7 lists every voice, face, drawing, model, font and sound in the video, its licence, and whether it is cleared for commercial use. Anything the studio cannot be sure about stays "Check first" until you decide and write why. Your decisions are kept in `brand/rights.json`, and the record is exported with the video. It is a record, not legal advice.

**Search past videos.** Searches every script, opening, description and note. After posting, save the date, views, average watched and your notes in step 7, then sort by what worked.

The page is served only to your own computer. The other `.bat` files still work on their own.

## Make a video without the window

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

## Thumbnails

Double click `thumbnails.bat`, or drag a project folder onto it. The pictures appear in the project's `exports` folder, in wide and tall sizes. To choose the words, write `thumbnail.txt` in the project folder. Each block of lines is one version, and a word inside `*stars*` is highlighted:

```
text: Fake *bank* text?
presenter: face_1_office
image: svg/phone_alert.svg
```

## The presenter

Write `presenter: face_1_office` in a scene, instead of `image:`, to show the presenter speaking. The name is a picture in `private/person/faces/`. Then drag the project folder onto `her_video.bat`. It makes her voice, her head movement and blinks, her lips, and the finished videos. Finished steps are kept, so it can be run again after a stop.

Set up once, in this order: `voice_test.bat`, `avatar_test.bat`, `musetalk_setup.bat`. They need an NVIDIA card with 4 GB, and MuseTalk downloads about 4 GB. `person.bat` creates a fictional face and `her_voice.bat` designs a voice.

Only use a real person's face or voice with their clear permission. Label videos with a realistic presenter as AI generated when you publish them.

The head movement comes from Ampixa talkinghead and the lips from [MuseTalk 1.5](https://github.com/TMElyralab/MuseTalk). Model versions are pinned in `studio/musetalk.py`. Models keep their own licences, which are saved beside them in `models/`.

## Current limits

- Captions follow the exact time of each word when the studio creates the voice. With your own recording, the times are estimated from its pauses.
- The presenter suits a front facing portrait and small head movements. Her lips stay slightly open in pauses.
- Her presenter clips need about 4 GB of free memory. Close other programs first.
- Voice recordings, videos, models and keys are kept out of git by `.gitignore`.

## Run the tests

```
python -m unittest discover -s tests
```
