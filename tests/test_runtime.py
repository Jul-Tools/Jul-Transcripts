import unittest
import wave
from jul_transcripts.runtime import _verify_decoder


class DecoderCheckTests(unittest.TestCase):
    def test_probe_is_valid_wav(self):
        def fake_decode(stream, sampling_rate):
            with wave.open(stream, "rb") as audio:
                self.assertEqual(audio.getframerate(), sampling_rate)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getsampwidth(), 2)
                return [0] * audio.getnframes()
        _verify_decoder(fake_decode)

    def test_wrong_sample_count_is_rejected(self):
        with self.assertRaises(RuntimeError):
            _verify_decoder(lambda stream, sampling_rate: [])

    def test_decoder_keyword_error_is_not_hidden(self):
        def fake_decode(*args, **kwargs):
            raise TypeError("open() got an unexpected keyword argument 'metadata_errors'")
        with self.assertRaisesRegex(TypeError, "metadata_errors"):
            _verify_decoder(fake_decode)


if __name__ == "__main__":
    unittest.main()
