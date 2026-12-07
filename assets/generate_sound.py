"""
Asset generation script for AlphaNumeric Pattern Series Generator save completion chime.
Generates a crisp, pleasant ascending chime WAV file in assets/save_complete.wav.
"""

import math
import os
import struct
import wave


def generate_save_complete_wav(output_path: str | None = None) -> str:
    if output_path is None:
        assets_dir = os.path.dirname(os.path.abspath(__file__))
        os.makedirs(assets_dir, exist_ok=True)
        output_path = os.path.join(assets_dir, "save_complete.wav")

    sample_rate = 44100
    duration_sec = 0.42
    total_samples = int(sample_rate * duration_sec)
    amplitude = 11000  # Clean, comfortable volume (16-bit max is 32767)

    # Pleasant ascending C-major notification chime: C6 (0.00s) + E6 (0.09s) + G6 shimmer (0.17s)
    notes = [
        (0.00, 1046.50, 0.24),  # C6
        (0.09, 1318.51, 0.28),  # E6
        (0.17, 1567.98, 0.25),  # G6
    ]

    samples = [0.0] * total_samples
    for start_t, freq, note_dur in notes:
        start_idx = int(start_t * sample_rate)
        note_samples = int(note_dur * sample_rate)
        attack = int(0.012 * sample_rate)

        for i in range(note_samples):
            idx = start_idx + i
            if idx >= total_samples:
                break
            t = i / sample_rate
            # Smooth attack + exponential decay to avoid any clicks
            env_attack = min(1.0, i / max(1, attack))
            env_decay = math.exp(-8.5 * (t / note_dur))
            env = env_attack * env_decay
            # Fundamental + gentle 2nd harmonic warmth
            val = math.sin(2.0 * math.pi * freq * t) + 0.18 * math.sin(4.0 * math.pi * freq * t)
            samples[idx] += amplitude * env * val

    # Soft clamp to 16-bit PCM range
    pcm_bytes = bytearray()
    for s in samples:
        clamped = max(-32767, min(32767, int(s)))
        pcm_bytes.extend(struct.pack("<h", clamped))

    with wave.open(output_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(pcm_bytes))

    return output_path


if __name__ == "__main__":
    out = generate_save_complete_wav()
    print(f"Generated sound asset: {out} ({os.path.getsize(out)} bytes)")
