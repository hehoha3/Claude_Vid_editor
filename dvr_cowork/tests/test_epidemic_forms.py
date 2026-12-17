import unittest
from dvr_cowork.videokey import epidemic_blocked

class T(unittest.TestCase):
    def test_epidemic_never(self):  # user 2026-12-17: Epidemic Sound on no channel
        self.assertTrue(epidemic_blocked(r"D:\Audio_lib\intro\Song [es-1a2b3c4d] tense.mp3"))
        self.assertTrue(epidemic_blocked(r"D:\x\ES_Water Flow - Epidemic Sound.mp3"))
        self.assertFalse(epidemic_blocked(r"D:\Audio_lib\intro\Song - teamtrung [suno-1a2b3c4d] tense.mp3"))


if __name__ == "__main__": unittest.main()
