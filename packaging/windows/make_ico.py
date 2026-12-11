"""Turn the 256 px application tile into one Windows .ico (16 to 256 pixels).
Usage: python make_ico.py <src/soundsausage/assets/soundsausage.png> <output.ico>"""
import sys

from PIL import Image

source, output = sys.argv[1], sys.argv[2]
image = Image.open(source).convert("RGBA")
image.save(output, format="ICO", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
print(output)
