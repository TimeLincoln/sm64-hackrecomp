#!/usr/bin/env python3
"""6. texture edit: invert the extracted coin face texture (done on the user's machine, so no Nintendo art is stored)."""
import sys; from PIL import Image, ImageOps
p = sys.argv[1]; im = Image.open(p); a = im.getchannel('A') if 'A' in im.getbands() else None
g = ImageOps.invert(im.convert('L'))
(Image.merge('LA', (g, a)) if a else g).save(p)
