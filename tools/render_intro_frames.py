#!/usr/bin/env python3
"""Render the AIO Team startup signal. Pillow is required only for generation."""
from pathlib import Path
from math import sin, pi
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1] / 'assets' / 'modern' / 'intro'
ROOT.mkdir(parents=True, exist_ok=True)
W, H, N = 520, 132, 12
X, Y = W // 2, H // 2

for i in range(N):
    bg = Image.new("RGB", (W, H), '#081521')
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle((1, 1, W-2, H-2), 14, fill='#081521', outline='#235572', width=2)
    for x in range(24, W-15, 20):
        for y in range(19, H-8, 17):
            draw.point((x, y), fill='#1C4158')
    glow = Image.new('RGBA', bg.size)
    lights = ImageDraw.Draw(glow)
    lights.ellipse((X-35, Y-26, X+35, Y+26), fill=(0, 144, 226, 130))
    bg = Image.alpha_composite(bg.convert('RGBA'), glow.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(bg)
    for k in range(6):
        radius, ry = 27 + 23*k, 13 + 7*k
        pulse = (i - 2*k) % N
        intensity = max(0, 4-min(pulse, N-pulse))
        color = (25 + intensity*48, 65 + intensity*44, 99 + intensity*39)
        for start, end in ((140, 220), (320, 400)):
            d.arc((X-radius, Y-ry, X+radius, Y+ry), start, end, fill=color, width=2+intensity//2)
    for j in range(25):
        x = X-120+j*10
        dist = abs(x-X)/120.0
        amp = (1-dist)*(7+19*abs(sin((i/N)*2*pi+j*0.52)))
        d.line((x, Y-amp, x, Y+amp), fill='#149EC8' if abs(x-X)>33 else '#8BF3FF', width=3)
    d.ellipse((X-6, Y-6, X+6, Y+6), fill='#ECFCFF', outline='#9FF3FF', width=2)
    d.rounded_rectangle((27,H-14,W-27,H-9),2,fill='#15394E')
    dot=31+int((W-62)*i/(N-1))
    d.rounded_rectangle((max(29,dot-16),H-14,min(W-29,dot+16),H-9),2,fill='#4BE2FF')
    bg.convert('RGB').save(ROOT / ('signal_%02d.png' % i), optimize=True)
