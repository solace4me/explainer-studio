"""Speak text in a saved voice with Qwen3-TTS. Loads the model only when needed."""
import os

from .media import RenderError
from .voices import ROOT, spoken

MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
TOKENS_PER_SECOND = 12.5


class Cloner:
    def __init__(self):
        self.model = None
        self.prompts = {}

    def load(self):
        if self.model:
            return
        os.environ.setdefault("HF_HOME", str(ROOT / "models" / "huggingface"))
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        try:
            import torch
            from qwen_tts import Qwen3TTSModel
        except ImportError:
            raise RenderError("The voice tool is not installed. Run voice_test.bat once, then start voice.bat.")
        gpu = torch.cuda.is_available()
        print("Loading the voice model..." if gpu else "Loading the voice model. No NVIDIA card found, so expect it to be slow.")
        self.model = Qwen3TTSModel.from_pretrained(
            MODEL, device_map="cuda:0" if gpu else "cpu",
            dtype=torch.bfloat16 if gpu else torch.float32, attn_implementation="sdpa")

    def speak(self, voice, text, path):
        import soundfile
        import torch
        self.load()
        text = spoken(text)
        count = len(text.split())
        longest = count / 1.3 + 3  # seconds. Anything longer means the model rambled.
        try:
            if voice["id"] not in self.prompts:
                self.prompts[voice["id"]] = self.model.create_voice_clone_prompt(
                    ref_audio=str(voice["sample"]), ref_text=voice["words"])
            for attempt in range(2):
                wavs, rate = self.model.generate_voice_clone(
                    text=text, language="English", voice_clone_prompt=self.prompts[voice["id"]],
                    max_new_tokens=int(longest * TOKENS_PER_SECOND))
                seconds = len(wavs[0]) / rate
                if count / 6 <= seconds < longest - 0.5:
                    break
                print("  That version sounded wrong in length." + (" Trying once more." if attempt == 0 else
                      " Please listen to this line."))
        except torch.cuda.OutOfMemoryError:
            raise RenderError("The graphics card ran out of memory. Close other apps and try again. "
                              "Finished lines are saved.")
        soundfile.write(str(path), wavs[0], rate, subtype="PCM_16")
        return seconds
