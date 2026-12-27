import importlib.util
import pathlib
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import sys
import numpy as np
from mic import AudioProcessor, CHUNK, SAMPLE_RATE, run

spec = importlib.util.spec_from_file_location("mic_volume", pathlib.Path(__file__).with_name("test-mic.py"))
volume = importlib.util.module_from_spec(spec)
spec.loader.exec_module(volume)


class DspTests(unittest.TestCase):
    def test_silence(self):
        p = AudioProcessor()
        energy, fft = p.process(np.zeros(CHUNK))
        self.assertEqual(energy, 0)
        self.assertEqual(fft.shape, (CHUNK // 2 + 1,))
        self.assertTrue(np.all(fft == 0))

    def test_mono_tone(self):
        p = AudioProcessor()
        t = np.arange(CHUNK) / SAMPLE_RATE
        energy, fft = p.process(0.1 * np.sin(2 * np.pi * 1000 * t))
        self.assertGreater(energy, 0.0005)
        self.assertEqual(int(np.argmax(fft)), 64)
        self.assertTrue(np.all(np.isfinite(p.history)))

    def test_partial_block(self):
        p = AudioProcessor()
        _, fft = p.process(np.zeros(500))
        self.assertEqual(fft.shape, (513,))

    def test_history_updates(self):
        p = AudioProcessor()
        _, first = p.process(np.ones(CHUNK) * 0.1)
        p.process(np.zeros(CHUNK))
        np.testing.assert_allclose(p.history[-2], first)

    def test_integer_rms_does_not_overflow(self):
        self.assertAlmostEqual(volume.rms_int32(np.array([-2147483648, 2147483647], dtype=np.int32).tobytes()), 1.0, places=7)

    def test_no_samples(self):
        self.assertEqual(volume.rms_int32(b""), 0)
        with self.assertRaises(ValueError):
            AudioProcessor().process(np.array([]))

    def test_nonfinite_samples(self):
        with self.assertRaises(ValueError):
            AudioProcessor().process(np.array([float("nan")]))

    def test_simulated_monitor_capture_and_playback(self):
        fake = Mock()
        recording = np.zeros((SAMPLE_RATE * 5, 1), dtype=np.int16)
        fake.rec.return_value = recording
        class Stream:
            def __init__(self, **kwargs):
                self.callback = kwargs["callback"]
            def __enter__(self):
                self.callback(np.zeros((CHUNK, 1)), CHUNK, None, None)
                return self
            def __exit__(self, *args):
                return False
        fake.InputStream.side_effect = Stream
        args = SimpleNamespace(headless=True, device="1", duration=0.05, skip_playback=False)
        with patch.dict(sys.modules, {"sounddevice": fake}):
            run(args)
        fake.rec.assert_called_once_with(SAMPLE_RATE * 5, samplerate=SAMPLE_RATE,
                                         channels=1, dtype="int16", device=1)
        fake.play.assert_called_once()
        fake.stop.assert_called_once()

    def test_simulated_no_playback(self):
        fake = Mock()
        fake.InputStream.return_value.__enter__ = Mock()
        fake.InputStream.return_value.__exit__ = Mock(return_value=False)
        args = SimpleNamespace(headless=True, device=None, duration=0.005, skip_playback=True)
        with patch.dict(sys.modules, {"sounddevice": fake}):
            run(args)
        fake.rec.assert_not_called()
        fake.play.assert_not_called()



if __name__ == "__main__":
    unittest.main()
