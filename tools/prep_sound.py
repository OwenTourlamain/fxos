"""
Makes a WAV small enough for a board: 16-bit mono at 11,025 Hz (the Tiny FX's player takes
16- or 32-bit PCM at any rate; its little speaker can't play much above 5 kHz anyway), and
keeps a seamless loop seamless by resampling it wrapped around.

    python tools/prep_sound.py in.wav boards/<board>/sounds/out.wav [--rate 11025]

Needs ffmpeg on PATH.
"""

import argparse
import subprocess
import wave


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dest")
    ap.add_argument("--rate", type=int, default=11025)
    args = ap.parse_args()

    with wave.open(args.src) as w:
        seconds = w.getnframes() / w.getframerate()
    frames = round(seconds * args.rate)
    # Play it three times round, resample, keep the middle: both ends then see the loop's
    # other end, as they will on the board
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "2", "-i", args.src,
                    "-af", "aresample={}:filter_size=64,atrim=start_sample={}:end_sample={}".format(
                        args.rate, frames, 2 * frames),
                    "-ac", "1", "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact",
                    args.dest], check=True)
    with wave.open(args.dest) as w:
        print("{}: {:.2f} s, {} Hz, {} bytes".format(args.dest, w.getnframes() / w.getframerate(),
                                                     w.getframerate(), w.getnframes() * 2 + 44))


if __name__ == "__main__":
    main()
