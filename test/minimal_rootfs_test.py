"""Checks that the root file system of the minimal image has only /tmp.

The environment gives ROOTFS, the root file system archive of the minimal
image: the only layer of the image.
"""

import os
import tarfile
import unittest

ROOTFS = os.path.join(os.environ["TEST_SRCDIR"], os.environ["TEST_WORKSPACE"], os.environ["ROOTFS"])


class MinimalRootfsTest(unittest.TestCase):

    def test_only_tmp(self):
        with tarfile.open(ROOTFS) as tar:
            entries = [
                (os.path.normpath(m.name), m.type, m.mode, m.uid, m.gid)
                for m in tar.getmembers()
            ]
        self.assertEqual(entries, [("tmp", tarfile.DIRTYPE, 0o1777, 0, 0)])


if __name__ == "__main__":
    unittest.main()
