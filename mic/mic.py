"""Standalone 16 kHz microphone monitor; no recording leaves this device."""
import argparse
import queue
import time

import numpy as np
from scipy import signal

SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK = 1024
TEST_DURATION = 5
VAD_THRESHOLD = 0.0005


class LMSFilter:
    def __init__(self, mu=0.00001, taps=32):
        self.mu = mu
        self.w = np.zeros(taps)
        self.x = np.zeros(taps)

    def adapt(self, d):
        y = np.dot(self.w, self.x)
        e = d - y
        self.w += 2 * self.mu * e * self.x
        self.x[1:] = self.x[:-1].copy()
        self.x[0] = d
        return e


class AudioProcessor:
    def __init__(self, fs=SAMPLE_RATE, chunk=CHUNK):
        self.fs = fs
        self.chunk = chunk
        self.b, self.a = signal.iirnotch(50.0, 30, fs)
        self.zi = np.zeros(max(len(self.a), len(self.b)) - 1)
        self.lms = LMSFilter()
        self.history = np.zeros((100, chunk // 2 + 1))

    def process(self, samples):
        audio = np.asarray(samples, dtype=np.float64)
        if audio.ndim != 1 or not audio.size or not np.all(np.isfinite(audio)):
            raise ValueError("Expected finite, nonempty mono audio")
        filtered, self.zi = signal.lfilter(self.b, self.a, audio, zi=self.zi)
        cleaned = np.array([self.lms.adapt(sample) for sample in filtered])
        energy = float(np.mean(cleaned ** 2))
        fft = np.abs(np.fft.rfft(cleaned, n=self.chunk))
        peak = fft.max()
        if peak:
            fft /= peak
        self.history[:-1] = self.history[1:].copy()
        self.history[-1] = fft
        return energy, fft


class Monitor:
    def __init__(self, root):
        import tkinter as tk

        self.root = root
        root.title("INMP441 microphone monitor")
        self.canvas = tk.Canvas(root, width=640, height=320, bg="#101827")
        self.canvas.pack(fill="both", expand=True)
        self.label = tk.Label(root, text="Listening…")
        self.label.pack()
        self.closed = False
        root.protocol("WM_DELETE_WINDOW", self.close)

    def close(self):
        self.closed = True
        self.root.destroy()

    def draw(self, energy, history):
        if self.closed:
            return
        self.label.configure(text=f"Energy: {energy:.6f}")
        self.canvas.delete("graph")
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        # Downsample solely for rendering; preserve all FFT bins in processing.
        rows = history[::4, ::16]
        for yi, row in enumerate(rows):
            for xi, value in enumerate(row):
                level = int(255 * np.clip(value, 0, 1))
                x = xi * width / len(row)
                y = yi * height / len(rows)
                color = f"#{level:02x}{level // 2:02x}{255 - level:02x}"
                self.canvas.create_rectangle(
                    x, y, x + width / len(row) + 1, y + height / len(rows) + 1,
                    fill=color, outline="", tags="graph",
                )
        self.root.update_idletasks()
        self.root.update()


def run(args):
    import sounddevice as sd

    audio_queue = queue.Queue(maxsize=8)
    processor = AudioProcessor()
    monitor = None
    if not args.headless:
        import tkinter as tk
        try:
            monitor = Monitor(tk.Tk())
        except tk.TclError as exc:
            raise RuntimeError("No desktop display. Run with --headless.") from exc

    def audio_callback(indata, frames, time_info, status):
        if status:
            print(status)
        try:
            audio_queue.put_nowait(indata[:, 0].copy())
        except queue.Full:
            # Never block the real-time audio callback on plotting or DSP.
            pass

    device = int(args.device) if args.device and args.device.isdigit() else args.device
    try:
        start = time.monotonic()
        with sd.InputStream(callback=audio_callback, channels=CHANNELS,
                            samplerate=SAMPLE_RATE, blocksize=CHUNK, device=device):
            while time.monotonic() - start < args.duration:
                if monitor and monitor.closed:
                    return
                try:
                    audio = audio_queue.get(timeout=0.1)
                except queue.Empty:
                    if monitor:
                        monitor.root.update()
                    continue
                energy, _ = processor.process(audio)
                print(f"Energy: {energy:.6f}" + (" — Voice detected" if energy > VAD_THRESHOLD else ""))
                if monitor:
                    monitor.draw(energy, processor.history)
        print("Monitoring finished.")
        if args.skip_playback:
            return
        print("Recording a short test for local playback…")
        recording = sd.rec(int(TEST_DURATION * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                           channels=CHANNELS, dtype="int16", device=device)
        sd.wait()
        sd.play(recording, SAMPLE_RATE)
        sd.wait()
    finally:
        sd.stop()
        if monitor and not monitor.closed:
            monitor.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", help="Input device index or name")
    parser.add_argument("--duration", type=float, default=15, help="Monitoring seconds")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--skip-playback", action="store_true")
    args = parser.parse_args()
    if not np.isfinite(args.duration) or args.duration <= 0:
        parser.error("--duration must be positive and finite")
    try:
        run(args)
    except KeyboardInterrupt:
        print("Stopped.")
    except (RuntimeError, OSError, ValueError) as exc:
        parser.exit(1, f"Microphone test failed: {exc}\n")


if __name__ == "__main__":
    main()
