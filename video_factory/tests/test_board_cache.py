"""The home page's machine board is served from what the keeper read last (owner, 2026-12-09: no waiting on opening)."""
import time
import unittest
from unittest import mock

from tests import isolate

isolate.data("vf_boardcache_")

from app import peers  # noqa: E402


class BoardCacheTest(unittest.TestCase):
    def setUp(self):
        peers._board.update(at=0.0, rows=[])

    def test_served_from_the_last_read_while_it_is_fresh(self):
        with mock.patch.object(peers, "board", return_value=[{"name": "a"}]) as read:
            self.assertEqual(peers.board_cached(), [{"name": "a"}])   # nothing read yet: read now
            self.assertEqual(peers.board_cached(), [{"name": "a"}])
            self.assertEqual(read.call_count, 1)
            peers._board["at"] = time.time() - 60   # the keeper stopped: read again rather than serve old numbers
            peers.board_cached()
            self.assertEqual(read.call_count, 2)


if __name__ == "__main__":
    unittest.main()
