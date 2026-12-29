"""Recreate the original Jul-Transcripts waveform + transcript app icon."""
from pathlib import Path
from PIL import Image, ImageDraw

target = Path(__file__).resolve().parents[1] / "jul_transcripts" / "assets"
target.mkdir(parents=True, exist_ok=True)
size = 1024
im = Image.new("RGBA", (size, size))
draw = ImageDraw.Draw(im)
draw.rounded_rectangle((32, 32, 992, 992), radius=224, fill="#202833", outline="#485669", width=20)
# An audio waveform flowing into two transcript lines.
for x, height in [(203, 190), (310, 390), (417, 580), (524, 340)]:
    draw.rounded_rectangle((x-30, 512-height//2, x+30, 512+height//2), radius=30, fill="#BAF27D")
for top, width in [(398, 230), (486, 174), (574, 230)]:
    draw.rounded_rectangle((622, top, 622+width, top+48), radius=24, fill="#EEF2F7")
base = im.resize((256, 256), Image.Resampling.LANCZOS)
base.save(target / "jul-transcripts.png")
im.resize((44, 44), Image.Resampling.LANCZOS).save(target / "brand.png")
base.save(target / "jul-transcripts.ico", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
