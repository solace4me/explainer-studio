"""Where MuseTalk 1.5 lives and which model files it needs."""
import math
from pathlib import Path

from .media import RenderError

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models/musetalk"
SOURCE_REVISION = "69963839c0cdb66f63a6530c98a329dc3015138b"
MODEL_FILES = (
    ("TMElyralab/MuseTalk", "b32b9e5e6dcb70f4c9206ca35d094a6e9eec5975", "weights",
     ("musetalkV15/musetalk.json", "musetalkV15/unet.pth", "LICENSE.txt", "NOTICE")),
    ("stabilityai/sd-vae-ft-mse", "31f26fdeee1355a5c34592e401dd41e45d25a493", "vae",
     ("config.json", "diffusion_pytorch_model.safetensors")),
    ("openai/whisper-tiny", "169d4a4341b33bc18d8881c4b69c2e104e1cc0af", "whisper",
     ("config.json", "preprocessor_config.json", "model.safetensors")),
)


def frame_count(samples, sample_rate, fps=25):
    if samples <= 0 or sample_rate <= 0 or fps <= 0:
        raise RenderError("Audio must contain samples at a valid sample rate.")
    return math.ceil(samples * fps / sample_rate)


def missing_models():
    return [MODEL_DIR / folder / name for _, _, folder, names in MODEL_FILES
            for name in names if not (MODEL_DIR / folder / name).is_file()]
