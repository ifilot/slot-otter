"""Check the recursive copy verifier without a DOS installation."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from xcopy import check_tree, hdd_fixture


class CopyManifestTests(unittest.TestCase):
    def test_reject_incomplete_extra_or_corrupt_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            image, files = hdd_fixture(work)
            disk = str(image) + '@@32256'
            check_tree(image, 32256, 'TREE', files)
            extra = '::TREE/NEST/EXTRA.DAT'
            missing = '::TREE/NEST/F53.DAT'
            source = work / 'extra.dat'
            source.write_bytes(b'')
            subprocess.run(['mcopy', '-i', disk, source, extra], check=True)
            with self.assertRaisesRegex(AssertionError, 'EXTRA.DAT'):
                check_tree(image, 32256, 'TREE', files)
            subprocess.run(['mdel', '-i', disk, extra, missing], check=True)
            with self.assertRaisesRegex(AssertionError, 'F53.DAT'):
                check_tree(image, 32256, 'TREE', files)
            data = files['TREE/NEST/F53.DAT']
            source.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            subprocess.run(['mcopy', '-i', disk, source, missing], check=True)
            with self.assertRaisesRegex(AssertionError, 'F53.DAT'):
                check_tree(image, 32256, 'TREE', files)
            subprocess.run(['mrd', '-i', disk, '::TREE/NEST/EMPTY'], check=True)
            with self.assertRaisesRegex(AssertionError, 'NEST/EMPTY/'):
                check_tree(image, 32256, 'TREE', files)
