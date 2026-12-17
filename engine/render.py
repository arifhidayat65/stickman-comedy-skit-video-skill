#!/usr/bin/env python3
"""Stickman comedy skit renderer: skit JSON -> vertical 1080x1920 MP4, drawn 100% with code.

  python engine/render.py examples/tunnel-wifi.json                 # uses "voice" from the file
  python engine/render.py my-skit.json --voice free --out out/skit.mp4
  python engine/render.py my-skit.json --still 3.2 --out frame.png  # one frame, to check a look
  python engine/render.py my-skit.json --fast                       # quick draft (15 fps)

Needs: Python 3.9+, Pillow, numpy, ffmpeg. Free voice also needs `pip install edge-tts`.
"""
import argparse
import json
import math
import os
import random
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import draw  # noqa: E402
import sfx  # noqa: E402
import voice  # noqa: E402
import contract  # noqa: E402

W, H, FLOOR = draw.W, draw.H, draw.FLOOR
RATE = voice.RATE
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, '..', 'fonts', 'Inter-Black.otf')
HILITE = ['#ff3b6b', '#27e0c4', '#ffd43b']


import functools


@functools.lru_cache(maxsize=64)
def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size)


# ------------------------------------------------------------------ skit loading

def load(path, voice_override=None):
    with open(path, encoding='utf-8-sig') as file:
        sk = json.load(file)
    if voice_override and isinstance(sk, dict):
        sk['voice'] = voice_override
    errors, warnings = contract.validate(sk)
    if errors:
        raise SystemExit('Invalid skit contract:\n' + '\n'.join(errors))
    for warning in warnings:
        print('  Warning:', warning, file=sys.stderr)
    sk['_dir'] = os.path.dirname(os.path.abspath(path))
    sk['voice'] = voice_override or sk.get('voice', 'free')
    cast = sk['cast']
    names = list(cast)
    xs = {1: [540], 2: [300, 780], 3: [210, 540, 870]}.get(len(names), [200 + i * 680 / max(1, len(names) - 1) for i in range(len(names))])
    for i, n in enumerate(names):
        c = cast[n]
        c.setdefault('x', xs[i])
        c.setdefault('scale', 1.3)
        c.setdefault('facing', 1 if c['x'] < 540 else -1)
        c['slot'] = i
        c['face'], c['pose'] = c.get('face', 'normal'), c.get('pose', 'idle')
    for ln in sk['lines']:
        if ln['who'] not in cast:
            raise SystemExit(f"Line speaker '{ln['who']}' is not in cast {names}")
        words = ln['say'].split()
        active = False
        ln['_words'] = []
        for word in words:
            clean = word.replace('*', '')
            highlighted = active or '*' in word
            active = active != bool(word.count('*') % 2)
            if clean:
                ln['_words'].append((clean, highlighted))
        ln['_tts'] = re.sub(r'\*', '', ln['say'])
    return sk


# ------------------------------------------------------------------ audio

def decode(path):
    out = subprocess.run([voice.ffmpeg_bin(), '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', str(RATE), '-'],
                         check=True, capture_output=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def build_audio(sk):
    prov = sk['voice']
    cache = os.path.join(sk['_dir'], '.voice-cache')
    for i, ln in enumerate(sk['lines']):
        if prov == 'none':
            ln['_pcm'] = None
            ln['_dur'] = 0.3 + 0.3 * len(ln['_words'])
            continue
        mem = sk['cast'][ln['who']]
        v = voice.voice_for(prov, mem, mem['slot'])
        src = voice.recording_path(sk['_dir'], i + 1) if prov == 'files' else None
        print(f'  voice {i + 1}/{len(sk["lines"])}: {ln["_tts"][:50]}')
        ln['_pcm'] = decode(voice.make_line(prov, ln['_tts'], v, cache, src))
        ln['_dur'] = len(ln['_pcm']) / RATE
        if not len(ln['_pcm']) or not np.isfinite(ln['_pcm']).all() or np.max(np.abs(ln['_pcm'])) < 1e-5:
            raise SystemExit(f'Voice line {i + 1} is empty or inaudible; replace the recording or regenerate it.')
    t = float(sk.get('lead', 0.25))
    for ln in sk['lines']:
        ln['_t0'] = t
        ln['_t1'] = t + ln['_dur']
        t = ln['_t1'] + float(ln.get('pause', 0.2))
    sk['_end_lines'] = sk['lines'][-1]['_t1'] + float(sk.get('tail', 1.1))
    sk['_card'] = 1.4 if contract.use_endcard(sk) else 0
    sk['_total'] = sk['_end_lines'] + sk['_card']


def mix_audio(sk, music=None):
    n = int(sk['_total'] * RATE) + RATE // 2
    mix = np.zeros(n, dtype=np.float32)

    def put(sig, t, vol=1.0):
        if sig is None:
            return
        i = int(t * RATE)
        j = min(n, i + len(sig))
        mix[i:j] += sig[:j - i] * vol

    prev = None
    for ln in sk['lines']:
        put(ln['_pcm'], ln['_t0'])
        shot = ln.get('shot', 'wide')
        if prev is not None and shot != prev and shot in ('close', 'medium'):
            put(sfx.get('whoosh'), max(0, ln['_t0'] - 0.18), 0.22)
        prev = shot
        names = ln.get('sfx', [])
        for s in ([names] if isinstance(names, str) else names):
            put(sfx.get(s), ln['_t0'], 0.55)
        if ln.get('after_sfx'):
            put(sfx.get(ln['after_sfx']), ln['_t1'] + 0.05, 0.6)
    if sk['_card']:
        put(sfx.get('pop'), sk['_end_lines'], 0.6)
    if music and os.path.exists(music):
        bed = decode(music)
        if len(bed):
            reps = int(math.ceil(n / len(bed)))
            mix += np.tile(bed, reps)[:n] * 0.12
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.95 if peak > 0.95 else mix
    return mix


def envelope(ln, fps):
    """0..1 mouth opening per frame for a line."""
    frames = int(math.ceil(ln['_dur'] * fps)) + 1
    if ln['_pcm'] is None:
        return np.array([0.55 + 0.45 * math.sin(i * 2.1) if i % 5 else 0.15 for i in range(frames)])
    hop = RATE // fps
    pcm = ln['_pcm']
    rms = np.array([float(np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2) + 1e-9)) if len(pcm[i * hop:(i + 1) * hop])
                    else 0.0 for i in range(frames)])
    ref = np.percentile(rms, 90) or 1
    return np.clip(rms / ref, 0, 1)


# ------------------------------------------------------------------ camera

def shot_cam(sk, ln):
    shot = ln.get('shot', 'wide')
    who = sk['cast'][ln.get('focus', ln['who'])]
    s = who['scale']
    if shot == 'close':
        cx, cy, z = who['x'] + who['facing'] * 25 * s, FLOOR - 560 * s, 2.35
    elif shot == 'medium':
        cx, cy, z = who['x'] + who['facing'] * 60 * s, FLOOR - 430 * s, 1.55
    else:
        cx, cy, z = 540, 960, 1.0
    hw, hh = W / 2 / z, H / 2 / z
    cx = min(max(cx, -560 + hw), W + 560 - hw)
    cy = min(max(cy, -380 + hh), H + 760 - hh)
    return cx, cy, z


# ------------------------------------------------------------------ captions

def chunks(ln):
    words = ln['_words']
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= 3 or len(' '.join(x[0] for x in cur + [w])) > 15):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    total = sum(len(w[0]) + 2 for w in words)
    t, res = 0.0, []
    for c in out:
        share = sum(len(w[0]) + 2 for w in c) / total
        res.append((t * ln['_dur'], c))
        t += share
    return res


def caption_img(words, color_i):
    d = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    toks = [(w.upper(), hl) for w, hl in words]
    # Keep captions inside the right-side Shorts overlay margin, including pop animation.
    f = font(88)
    max_word = max((d.textlength(t + ' ', font=f) for t, _ in toks), default=1)
    if max_word > 730:
        f = font(max(4, int(88 * 730 / max_word)))
    widths = [d.textlength(t + ' ', font=f) for t, _ in toks]
    lines, cur, cw = [], [], 0
    for tok, wd in zip(toks, widths):
        if cur and cw + wd > 730:
            lines.append(cur)
            cur, cw = [], 0
        cur.append((tok, wd))
        cw += wd
    lines.append(cur)
    lh = max(42, int(f.size * 1.18))
    img = Image.new('RGBA', (820, lh * len(lines) + 40), (0, 0, 0, 0))
    dd = ImageDraw.Draw(img)
    for li, ln in enumerate(lines):
        x = (820 - sum(w for _, w in ln) + d.textlength(' ', font=f)) / 2
        y = 20 + li * lh
        for (tok, hl), wd in ln:
            col = HILITE[color_i % len(HILITE)] if hl else '#ffffff'
            dd.text((x + 5, y + 7), tok, font=f, fill=(0, 0, 0, 150), stroke_width=10, stroke_fill=(0, 0, 0, 150))
            dd.text((x, y), tok, font=f, fill=col, stroke_width=10, stroke_fill=(15, 15, 20))
            x += wd
    return img


# ------------------------------------------------------------------ frames

class Renderer:
    def __init__(self, sk, fps):
        self.sk, self.fps = sk, fps
        self.bg_cache, self.cap_cache = {}, {}
        rnd = random.Random(11)
        self.blinks = {n: [rnd.uniform(0.8, 3.2) + k * 3.1 for k in range(60)] for n in sk['cast']}
        for ln in sk['lines']:
            ln['_env'] = envelope(ln, fps)
            ln['_caps'] = chunks(ln)

    def bg(self, cam):
        key = tuple(round(v, 2) for v in cam)
        if key not in self.bg_cache:
            im = draw.new_canvas(2)
            pen = draw.Pen(im, (*cam, 0, 0))
            draw.SCENES.get(self.sk.get('scene', 'jail'), draw.bg_plain)(pen, self.sk.get('props', []))
            if self.sk.get('sign'):
                draw.draw_sign(pen, self.sk['sign'], font(int(84 * pen.k)))
            self.bg_cache[key] = im.reduce(2)
        return self.bg_cache[key]

    def state_at(self, t):
        lines = self.sk['lines']
        idx = 0
        for i, ln in enumerate(lines):
            if t >= ln['_t0'] - 0.05:
                idx = i
        return idx, lines[idx]

    def frame(self, t):
        sk = self.sk
        if sk['_card'] and t >= sk['_end_lines']:
            return self.card(t - sk['_end_lines'])
        idx, ln = self.state_at(t)
        cx, cy, z0 = shot_cam(sk, ln)
        if sk.get('end_shot') and idx == len(sk['lines']) - 1 and t > ln['_t1'] + 0.3:
            cx, cy, z0 = shot_cam(sk, dict(ln, shot=sk['end_shot']))   # payoff: cut out to see everyone react
        span = max(0.4, (sk['lines'][idx + 1]['_t0'] if idx + 1 < len(sk['lines']) else sk['_end_lines']) - ln['_t0'])
        prog = min(1, max(0, (t - ln['_t0']) / span))
        m = 1 + 0.045 * prog                      # slow push-in
        ox = oy = 0.0
        if ln.get('shake') and 0 <= t - ln['_t0'] < 0.5:
            a = 22 * (1 - (t - ln['_t0']) / 0.5)
            ox, oy = a * math.sin(t * 93), a * math.cos(t * 71)
            m += 0.06                             # zoom in a bit so the shake never shows an edge
        base = self.bg((cx, cy, z0))
        cw, ch = W / m, H / m
        x0 = min(max(0.0, (W - cw) / 2 - ox / m), W - cw)
        y0 = min(max(0.0, (H - ch) / 2 - oy / m), H - ch)
        frame = base.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch)).convert('RGBA')
        layer = Image.new('RGBA', (W * 2, H * 2), (0, 0, 0, 0))
        pen = draw.Pen(layer, (cx, cy, z0 * m, ox, oy))
        self.people(pen, t, idx, ln)
        frame.alpha_composite(layer.reduce(2))
        if ln.get('flash') and 0 <= t - ln['_t0'] < 0.09:
            frame.alpha_composite(Image.new('RGBA', (W, H), (255, 255, 255, 170)))
        self.caption(frame, t, idx, ln)
        if sk.get('handle'):
            ImageDraw.Draw(frame).text((44, H * 0.115), sk['handle'], font=font(32), fill=(255, 255, 255, 190),
                                       anchor='lm', stroke_width=3, stroke_fill=(0, 0, 0, 140))
        return frame.convert('RGB')

    def people(self, pen, t, idx, ln):
        sk = self.sk
        # faces/poses persist: walk all earlier lines so listeners keep their last reaction
        cur = {n: {'face': c['face'], 'pose': c['pose'], 'mark': None} for n, c in sk['cast'].items()}
        for j in range(idx + 1):
            L = sk['lines'][j]
            if j == idx and t < L['_t0']:
                break
            cur[L['who']].update(face=L.get('face', cur[L['who']]['face']), pose=L.get('pose', 'idle'),
                                 mark=L.get('mark') if j == idx else None)
            r = L.get('react', {})
            for n in sk['cast']:
                if n == L['who']:
                    continue
                rv = r if isinstance(r, str) else r.get(n)
                if isinstance(rv, str):
                    cur[n]['face'] = rv
                elif isinstance(rv, dict):
                    cur[n].update({k: v for k, v in rv.items() if k in ('face', 'pose')})
                    if j == idx:
                        cur[n]['mark'] = rv.get('mark')
                if j == idx and n != L['who'] and not isinstance(rv, dict):
                    cur[n]['mark'] = None
        spk = sk['cast'][ln['who']]
        for n, c in sk['cast'].items():
            talking = n == ln['who'] and ln['_t0'] <= t <= ln['_t1']
            amp = 0.0
            if talking:
                i = int((t - ln['_t0']) * self.fps)
                amp = float(ln['_env'][min(i, len(ln['_env']) - 1)])
            target = spk if n != ln['who'] else min((o for k, o in sk['cast'].items() if k != n),
                                                    key=lambda o: abs(o['x'] - c['x']), default=c)
            look = 1 if target['x'] > c['x'] else -1
            blink = any(b <= t < b + 0.12 for b in self.blinks[n])
            bob = math.sin(t * 2.4 + c['slot']) * 4
            st = dict(x=c['x'], y=FLOOR + bob * 0.3, facing=c['facing'], outfit=c.get('outfit', 'casual'),
                      head=c.get('head', '#ffffff'), shirt=c.get('shirt'), pants=c.get('pants'),
                      face=cur[n]['face'], pose=cur[n]['pose'], talk=amp, blink=blink, scale=c['scale'],
                      look=look, t=t)
            draw.stickman(pen, st)
            if cur[n]['mark']:
                R = 92 * c['scale']
                draw.mark(pen, cur[n]['mark'], c['x'], FLOOR - 540 * c['scale'] - R * 1.5, R, font)

    def caption(self, frame, t, idx, ln):
        if not (ln['_t0'] <= t <= ln['_t1'] + 0.25):
            return
        caps = ln['_caps']
        k = 0
        for i, (ct, _) in enumerate(caps):
            if t - ln['_t0'] >= ct:
                k = i
        key = (idx, k)
        if key not in self.cap_cache:
            self.cap_cache[key] = caption_img(caps[k][1], idx)
        img = self.cap_cache[key]
        age = t - ln['_t0'] - caps[k][0]
        s = 1 + 0.08 * max(0, 1 - age / 0.12)
        if s > 1.001:
            img = img.resize((int(img.width * s), int(img.height * s)), Image.BILINEAR)
        y = int(H * float(self.sk.get('caption_y', 0.64)))
        y = max(150 + img.height // 2, min(y, 1400 - img.height // 2))
        frame.alpha_composite(img, (int(490 - img.width / 2), int(y - img.height / 2)))

    def card(self, t):
        im = Image.new('RGBA', (W, H), (14, 15, 24, 255))
        d = ImageDraw.Draw(im)
        s = min(1, t / 0.25)
        d.text((W / 2, H * 0.43), 'SUBSCRIBE FOR MORE', font=font(int(66 * (0.8 + 0.2 * s))), fill='#ffffff',
               anchor='mm')
        d.rounded_rectangle([W / 2 - 330, H * 0.5, W / 2 + 330, H * 0.5 + 110], 55, fill='#ff3b6b')
        handle = self.sk['handle']
        handle_font = font(58)
        width = d.textlength(handle, font=handle_font)
        if width > 605:
            handle_font = font(max(10, int(58 * 605 / width)))
        d.text((W / 2, H * 0.5 + 55), handle, font=handle_font, fill='#ffffff', anchor='mm')
        return im.convert('RGB')


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('skit')
    ap.add_argument('--voice', choices=['free', 'elevenlabs', 'openrouter', 'files', 'none'])
    ap.add_argument('--out')
    ap.add_argument('--fast', action='store_true', help='15 fps draft')
    ap.add_argument('--still', type=float, help='save one PNG frame at this second')
    ap.add_argument('--music', help='optional royalty-free music file, mixed quietly')
    ap.add_argument('--package', action='store_true', help='export YouTube draft metadata, SRT, cover and QA sidecars (automatic for V2)')
    a = ap.parse_args()
    sk = load(a.skit, a.voice)
    fps = 15 if a.fast else 30
    base = os.path.splitext(os.path.basename(a.skit))[0]
    print(f'Skit: {sk.get("title", base)} | voice: {sk["voice"]}')
    build_audio(sk)
    n = math.ceil(sk['_total'] * fps - 1e-9)
    duration = n / fps
    issue = contract.duration_issue(sk, duration)
    if issue:
        if sk.get('schema_version') == 2 and a.still is None:
            raise SystemExit(issue)
        print('  Warning:', issue, file=sys.stderr)
    if a.music and not os.path.isfile(a.music):
        raise SystemExit(f'Music file not found: {a.music}')
    r = Renderer(sk, fps)
    if a.still is not None:
        if not (0 <= a.still < sk['_total']):
            raise SystemExit(f'Still timestamp must be within 0 to {sk["_total"]:.2f}s')
        out = a.out or f'{base}-{a.still:.1f}s.png'
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        r.frame(a.still).save(out)
        print('Saved', out)
        return
    out = a.out or os.path.join('out', base + '.mp4')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    wav = out + '.wav'
    mixed = mix_audio(sk, a.music)[:int(duration * RATE)]
    pcm = (np.clip(mixed, -1, 1) * 32767).astype(np.int16)
    import wave
    with wave.open(wav, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm.tobytes())
    print(f'Rendering {n} frames ({sk["_total"]:.1f}s at {fps} fps)...')
    ff = subprocess.Popen([voice.ffmpeg_bin(), '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-i', wav, '-c:v', 'libx264',
                           '-preset', 'veryfast' if a.fast else 'medium', '-crf', '20', '-pix_fmt', 'yuv420p',
                           '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out],
                          stdin=subprocess.PIPE)
    try:
        for i in range(n):
            ff.stdin.write(r.frame(i / fps).tobytes())
            if i % fps == 0:
                print(f'  {i / fps:4.1f}s', end='\r', flush=True)
        ff.stdin.close()
        ff.wait()
    finally:
        if ff.poll() is None:
            ff.kill()
            ff.wait()
        if os.path.exists(wav):
            os.remove(wav)
    if ff.returncode:
        raise SystemExit('ffmpeg failed')
    if not os.path.isfile(out) or not os.path.getsize(out):
        raise SystemExit('ffmpeg did not produce a non-empty video')
    if a.package or sk.get('schema_version') == 2:
        peak = float(np.max(np.abs(mixed))) if len(mixed) else 0.0
        rms = float(np.sqrt(np.mean(mixed ** 2))) if len(mixed) else 0.0
        report = {'status': 'draft', 'encoder_exit_code': ff.returncode,
                  'rendered_frames': n, 'render_timeline_seconds': duration,
                  'profile': sk.get('duration_profile', 'micro'), 'duration_issue': issue,
                  'requested_width': W, 'requested_height': H, 'requested_fps': fps,
                  'output_bytes': os.path.getsize(out), 'pre_encode_audio_peak': peak,
                  'pre_encode_audio_rms': rms, 'voice_provider': sk['voice'],
                  'draft_fps': bool(a.fast), 'caption_timing': 'estimated chunks; SRT uses line boundaries',
                  'media_probe_verified': False, 'human_approval_required': True,
                  'checks_pending': ['ffprobe streams and duration', 'watch full video with audio', 'Shorts UI safe area', 'licenses, audience and disclosure', 'originality and policy review']}
        contract.export_package(out, sk, report, r, a.music)
    print(f'\nDone: {out}')


if __name__ == '__main__':
    main()
