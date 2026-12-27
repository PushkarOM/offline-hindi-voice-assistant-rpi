"""Measure normalized microphone RMS without int32 overflow."""
import argparse
import numpy as np

RATE = 16000
CHUNK = 1024


def rms_int32(data):
    samples = np.frombuffer(data, dtype=np.int32).astype(np.float64)
    if not samples.size:
        return 0.0
    return float(np.sqrt(np.mean((samples / 2147483648.0) ** 2)))


def main():
    import pyaudio

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", type=int, help="PyAudio input index")
    args = parser.parse_args()
    audio = pyaudio.PyAudio()
    stream = None
    try:
        stream = audio.open(format=pyaudio.paInt32, channels=1, rate=RATE,
                            input=True, frames_per_buffer=CHUNK,
                            input_device_index=args.device)
        print("Mic test started; press Ctrl+C to stop.")
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            print(f"Volume level: {rms_int32(data):.6f}")
    except KeyboardInterrupt:
        print("Test stopped.")
    finally:
        if stream is not None:
            try:
                stream.stop_stream()
            finally:
                stream.close()
        audio.terminate()


if __name__ == "__main__":
    main()
