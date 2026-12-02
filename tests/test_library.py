"""用户资料库：车手、手动识别、内容去重、最快圈缓存。"""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from accre.library import Library, clean_driver, norm_key


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.patch = patch("accre.paths.appdata_dir", return_value=self.home)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def make_file(self, name: str, content: bytes = b"x", mtime: float | None = None) -> Path:
        p = self.home / name
        p.write_bytes(content)
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p


class TestDrivers(LibraryCase):
    def test_set_and_get(self):
        lib = Library.load()
        p = self.make_file("a.ld")
        lib.set_driver([p], "TestDriver")
        self.assertEqual(Library.load().get_driver(p), "TestDriver")
        self.assertEqual(Library.load().driver_names(), ["TestDriver"])

    def test_batch_and_clear(self):
        lib = Library.load()
        a = self.make_file("a.ld")
        b = self.make_file("b.ld")
        lib.set_driver([a, b], "小明")
        self.assertEqual(lib.get_driver(a), "小明")
        self.assertEqual(lib.get_driver(b), "小明")
        lib.clear_driver([a])
        self.assertEqual(lib.get_driver(a), "")
        self.assertEqual(lib.get_driver(b), "小明")

    def test_recent_names_dedupe(self):
        lib = Library.load()
        lib.set_driver([self.make_file("a.ld")], "A")
        lib.set_driver([self.make_file("b.ld")], "B")
        lib.set_driver([self.make_file("c.ld")], "A")
        self.assertEqual(lib.driver_names()[:2], ["A", "B"])

    def test_clean_driver(self):
        self.assertEqual(clean_driver("  TestDriver \n"), "TestDriver")
        self.assertEqual(clean_driver("\u0000bad\u0001"), "bad")
        self.assertEqual(len(clean_driver("x" * 80)), 24)


class TestOverrides(LibraryCase):
    def test_set_clear(self):
        lib = Library.load()
        p = self.make_file("a.ld")
        lib.set_override(p, "misano", "ferrari_296_gt3")
        got = Library.load().get_override(p)
        self.assertEqual(got["track"], "misano")
        self.assertEqual(got["car"], "ferrari_296_gt3")
        lib.clear_override(p)
        self.assertIsNone(Library.load().get_override(p))

    def test_keys_are_normalized(self):
        lib = Library.load()
        p = self.make_file("A.ld")
        lib.set_override(str(p).upper(), "imola", "")
        self.assertIsNotNone(lib.get_override(p))
        self.assertEqual(norm_key(p), norm_key(str(p).upper()))


class TestDuplicates(LibraryCase):
    def test_same_content_detected(self):
        lib = Library.load()
        a = self.make_file("a.ld", b"same", mtime=1000)
        b = self.make_file("b.ld", b"same", mtime=2000)
        dup = lib.duplicates([a, b])
        self.assertEqual(len(dup), 1)          # 只标记一个重复
        self.assertEqual(list(dup.values())[0], norm_key(b))

    def test_different_content_same_size(self):
        lib = Library.load()
        a = self.make_file("a.ld", b"aaaa")
        b = self.make_file("b.ld", b"bbbb")
        self.assertEqual(lib.duplicates([a, b]), {})

    def test_three_copies_one_representative(self):
        lib = Library.load()
        paths = [self.make_file(n, b"same", mtime=t) for n, t in
                 (("a.ld", 100), ("b.ld", 200), ("c.ld", 300))]
        dup = lib.duplicates(paths)
        self.assertEqual(len(dup), 2)
        self.assertEqual(set(dup.values()), {norm_key(paths[2])})


class TestBestLapCache(LibraryCase):
    def test_roundtrip_and_invalidate(self):
        lib = Library.load()
        p = self.make_file("a.ld", b"data")
        lib.remember_best_lap(p, 96220)
        self.assertEqual(Library.load().best_lap(p), 96220)
        time.sleep(0.01)
        p.write_bytes(b"data changed")
        self.assertIsNone(Library.load().best_lap(p))


if __name__ == "__main__":
    unittest.main()
