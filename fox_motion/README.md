# روباه حیله گر — The Cunning Fox

یک موشن گرافیک سه‌بعدی ۳۰ ثانیه‌ای، کاملاً متحرک و بدون هیچ تصویر ثابت.
روباه پشت بوته کمین می‌کند، خودش را به مردن می‌زند، پرندگان را فریب می‌دهد و در پایان با یک پَر پیروز می‌شود.

A 30-second, fully animated 3D motion graphic. Every frame is path-traced 3D geometry (Blender Cycles).
No image textures, stock footage or still images are used. The soundtrack is synthesized in code.

**Output:** [`roobah-heele-gar.mp4`](roobah-heele-gar.mp4) — 1280×720, 24 fps, H.264 + AAC stereo, 30 s.

## Story (8 shots)

| Time | Shot |
|------|------|
| 0–4 s | Drone fly-over of a sunset forest. The gold 3D title «روباه حیله گر» assembles letter by letter. A flock crosses the sky. |
| 4–8.5 s | Five colorful birds chirp on a branch. |
| 8.5–12.5 s | The fox rises behind a bush. Its ears twitch and its eyes narrow. |
| 12.5–17.5 s | The fox walks into the clearing and plays dead. |
| 17.5–22.5 s | The birds fly down one by one and hop closer. |
| 22.5–25 s | Close-up: one eye secretly opens. |
| 25–27.5 s | Slow-motion pounce. Birds explode into flight and feathers fly. |
| 27.5–30 s | The fox sits with a feather in its mouth. The title returns. |

## Rebuild

```bash
pip install bpy==4.2.0 arabic-reshaper python-bidi scipy imageio-ffmpeg
# Font: Vazirmatn Black (OFL), expected at /tmp/fonts/vz/fonts/ttf/Vazirmatn-Black.ttf
python3 fox_scene.py build /tmp/fox.blend            # scene + baked animation (~1 min)
python3 fox_scene.py render /tmp/fox.blend /tmp/frames   # 720 frames (~17 s/frame on 4 CPU cores)
python3 soundtrack.py /tmp/fox_audio.wav
./encode.sh /tmp/frames /tmp/fox_audio.wav roobah-heele-gar.mp4
```

Preview a single frame: `python3 fox_scene.py still /tmp/fox.blend 300 /tmp/f300.png 16 50`.
