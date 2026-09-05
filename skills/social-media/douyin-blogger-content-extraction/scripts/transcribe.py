#!/usr/bin/env python3
"""抖音视频中文转写脚本 — 用 faster-whisper 转写16kHz单声道WAV.
用法: python3 /path/transcribe.py <audio.wav> <output.txt>
用 python3.11 跑: /root/.local/bin/python3.11 transcribe.py audio.wav out.txt
"""
import sys
from faster_whisper import WhisperModel

wav, out = sys.argv[1], sys.argv[2]
model = WhisperModel('base', device='cpu', compute_type='int8')
segments, info = model.transcribe(wav, language='zh', beam_size=5)
with open(out, 'w') as f:
    for seg in segments:
        f.write(f"[{seg.start:.0f}-{seg.end:.0f}] {seg.text}\n")
print(f"saved {out}")
