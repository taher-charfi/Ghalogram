"""Converts the PNG screenshots in ../shots/ into the compressed JPEGs used by report.html (../img/)."""
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
for f in sorted((HERE.parent / "shots").glob("*.png")):
    im = Image.open(f).convert("RGB")
    w = 1600 if im.width > 1500 else (1100 if f.name.startswith("pdf-") else 700)
    if im.width > w:
        im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    im.save(HERE.parent / "img" / (f.stem + ".jpg"), quality=86, optimize=True, progressive=True)
    print(f.stem)
