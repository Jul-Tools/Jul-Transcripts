"""Create the Jul-Tools original monogram and wordmark assets."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "brand-kit"
ASSETS = ROOT / "jul_transcripts" / "assets"
OUT.mkdir(exist_ok=True)
ACCENT = "#BAF27D"
TILE = "#151E28"
WHITE = "#F1F5F8"
DARK = "#192430"

def monogram(size=1024):
    n = 1024
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((28,28,996,996), radius=218, fill=TILE)
    # J: a distinctive squared hook with rounded ends.
    def roundline(points, fill, width):
        d.line(points, fill=fill, width=width, joint="curve")
        r=width//2
        for x,y in [points[0],points[-1]]:
            d.ellipse((x-r,y-r,x+r,y+r),fill=fill)
    roundline([(211,270),(461,270),(461,620),(448,684),(413,733),(361,759),(286,759),(239,744),(205,704),(200,653)], ACCENT, 79)
    roundline([(593,270),(813,270)], WHITE, 79)
    roundline([(703,270),(703,759)], WHITE, 79)
    return im.resize((size,size), Image.Resampling.LANCZOS)

def find_font():
    try:
        path = subprocess.check_output(["fc-match","-f","%{file}","Jost:style=Bold"], text=True).strip()
        if Path(path).is_file(): return path
    except (OSError, subprocess.SubprocessError): pass
    return "DejaVuSans-Bold.ttf"

def wordmark(fg):
    icon=monogram(280)
    im=Image.new("RGBA",(1400,360))
    im.alpha_composite(icon,(30,40))
    draw=ImageDraw.Draw(im)
    f=ImageFont.truetype(find_font(), 162)
    draw.text((345, 180), "JUL-TOOLS", font=f, anchor="lm", fill=fg)
    bbox=im.getbbox()
    return im.crop((0,0,max(bbox[2]+28,1200),360))

main=monogram()
main.save(OUT/"Jul-Tools-icon.png")
main.resize((256,256),Image.Resampling.LANCZOS).save(OUT/"Jul-Tools.ico",sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
main.resize((30,30),Image.Resampling.LANCZOS).save(ASSETS/"jul-tools-mini.png")
main.resize((60,60),Image.Resampling.LANCZOS).save(ASSETS/"jul-tools-logo.png")
wordmark(WHITE).save(OUT/"Jul-Tools-wordmark-for-dark.png")
wordmark(DARK).save(OUT/"Jul-Tools-wordmark-for-light.png")
(OUT/"Jul-Tools-icon.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <rect x="28" y="28" width="968" height="968" rx="218" fill="#151E28"/>
  <path d="M211 270 H461 V620 L448 684 413 733 361 759 H286 L239 744 205 704 200 653" fill="none" stroke="#BAF27D" stroke-width="79" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M593 270 H813 M703 270 V759" fill="none" stroke="#F1F5F8" stroke-width="79" stroke-linecap="round" stroke-linejoin="round"/>
</svg>""", encoding="utf-8")
(OUT/"README.txt").write_text("JUL-TOOLS — reusable parent brand\n\nMonogram: JT. Graphite #151E28, lime #BAF27D, ice #F1F5F8.\nUse the original icon at any size; SVG is the editable vector.\nWordmarks are transparent PNGs for light or dark backgrounds.\nThe application-specific icon can remain separate.\n",encoding="utf-8")
