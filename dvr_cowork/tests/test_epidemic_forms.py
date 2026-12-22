import unittest
from dvr_cowork.videokey import epidemic_blocked

class T(unittest.TestCase):
    def test_epidemic_channels(self):  # Chann_2 / 4 only (2026-12-17 "never" undone 2026-12-18)
        f = r"D:\Audio_lib\intro\Song [es-1a2b3c4d] tense.mp3"
        self.assertTrue(epidemic_blocked(f, "Chann_1"))
        self.assertTrue(epidemic_blocked(f, None))
        self.assertFalse(epidemic_blocked(f, "Chann_2"))
        self.assertTrue(epidemic_blocked(f, "Chann_3"))
        self.assertFalse(epidemic_blocked(f, "Chann_4"))
        self.assertFalse(epidemic_blocked(r"D:\Audio_lib\intro\Song - teamtrung [suno-1a2b3c4d] tense.mp3", "Chann_1"))


if __name__ == "__main__": unittest.main()
