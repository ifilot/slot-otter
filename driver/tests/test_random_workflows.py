"""Replay the same seeded filesystem operations on DOS callbacks and a host tree.

For a longer run set OTTER_RANDOM_STEPS=5000 and OTTER_RANDOM_SEED=0x5EED.
Both geometries start with the same seed. Every checkpoint compares the live
DOS listing and the entire unmounted image with the independent reference.
"""
import argparse
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

import test_fat16_redirector as fat16
import test_rw_redirector as fat32


def dos(path):
    return 'S:\\' + str(path).replace('/', '\\') if path.parts else 'S:\\'


def extract(image, target):
    # Include hidden files and empty directories. Keep binary data verbatim.
    subprocess.run(['mcopy', '-s', '-i', str(image)+'@@1048576', '::*', target],
                   check=True, stdin=subprocess.DEVNULL)


def snapshot(root):
    return {p.relative_to(root): None if p.is_dir() else p.read_bytes()
            for p in root.rglob('*')}


class RandomWorkflows(unittest.TestCase):
    def test_fat16(self):
        self.exercise(fat16.Fat16RedirectorTests)

    def test_fat32(self):
        self.exercise(fat32.WritableRedirectorTests)

    def exercise(self, fixture):
        # Reuse the production DOS + SPI harness without inheriting its tests.
        class Card(fixture):
            library_name = 'random-' + getattr(fixture, 'library_name', 'rwredir')

        Card.setUpClass()
        self.addCleanup(Card.tearDownClass)
        self.card = Card()
        self.card.setUp()
        self.addCleanup(self.card.tearDown)
        self.root = self.card.work/'reference'
        self.root.mkdir()
        extract(self.card.image, self.root)
        seed = int(os.environ.get('OTTER_RANDOM_SEED', '0x5EED'), 0)
        steps = int(os.environ.get('OTTER_RANDOM_STEPS', '80'))
        self.assertGreater(steps, 0)
        print(f'{fixture.__name__} seed={seed:#x} steps={steps}', flush=True)
        self.rng = random.Random(seed)
        self.card.path(r'S:\LAB')
        self.card.call(3)
        (self.root/'LAB').mkdir()
        for step in range(1, steps+1):
            # Report a replayable prefix on failure. Stop at the first mismatch.
            self.action = 'choose'
            try:
                self.operation(step)
                if step % 64 == 0 or step == steps:
                    self.action = 'verify and remount'
                    self.checkpoint()
            except Exception as exc:
                raise AssertionError(f'OTTER_RANDOM_SEED={seed:#x} OTTER_RANDOM_STEPS={step} '
                                     f'failed during {self.action}') from exc
        self.card.clean()

    def operation(self, step):
        # Sort before each draw so host directory ordering cannot change a replay.
        c, rng = self.card, self.rng
        lab = Path('LAB')
        paths = sorted(p.relative_to(self.root) for p in (self.root/lab).rglob('*'))
        dirs = [lab] + [p for p in paths if (self.root/p).is_dir()]
        files = [p for p in paths if p not in dirs]
        empty = [p for p in dirs[1:] if not any((self.root/p).iterdir())]
        actions = []
        if len(dirs) < 14:
            actions.append('mkdir')
        if len(dirs) > 1:
            actions.append('move_dir')
        if empty:
            actions.append('rmdir')
        if len(files) < 64:
            actions += ['create'] * 3
        if files:
            actions += ['write', 'append', 'resize', 'replace', 'read', 'move', 'delete', 'delete']
        op = rng.choice(actions)
        self.action = op
        if op == 'mkdir':
            parent = rng.choice([p for p in dirs if len(p.parts) < 5])
            p = parent/f'D{step:07X}'
            c.path(dos(p))
            c.call(3)
            (self.root/p).mkdir()
            return
        if op == 'rmdir':
            p = rng.choice(empty)
            c.path(dos(p))
            c.call(1)
            (self.root/p).rmdir()
            return

        if op == 'move_dir':
            p = rng.choice(dirs[1:])
            # Moving a subtree to its own level or higher preserves the depth bound.
            parents = [d for d in dirs if len(d.parts) < len(p.parts)]
            dest = rng.choice(parents)/f'D{step:07X}'
        else:
            dest = rng.choice(dirs)/f'F{step:07X}.BIN'
            p = dest if op == 'create' else rng.choice(files)
        self.action += ' ' + dos(p)
        local = self.root/p
        if op in ('move', 'move_dir'):
            c.path(dos(p))
            target = dos(dest).encode() + b'\0'
            c.sda[0x11e:0x11e+len(target)] = target
            c.call(0x11)
            local.rename(self.root/dest)
            return
        if op == 'delete':
            c.path(dos(p))
            c.call(0x13)
            local.unlink()
            return

        boundary = rng.choice([0, 1, 511, 512, 513, 16383, 16384, 16385, rng.randrange(2049)])
        if op in ('create', 'replace'):
            off = c.created(dos(p), new=op == 'create')
            data = rng.randbytes(boundary)
            if data:
                self.assertEqual(c.write(off, data).cx, len(data))
            local.write_bytes(data)
        else:
            off = c.opened(name=dos(p), mode=0 if op == 'read' else 2)
            size = local.stat().st_size
            self.assertEqual(c.get(c.sfts, off+17, 4), size)
            pos = size if op == 'append' else boundary
            if op == 'read' and size and rng.randrange(2):
                pos = rng.randrange(size)
            c.seek(off, pos)
            with local.open('r+b') as f:
                f.seek(pos)
                if op == 'read':
                    expected = f.read(2049)
                    c.pointer()
                    self.assertEqual(c.call(8, di=off, cx=2049).cx, len(expected))
                    self.assertEqual(bytes(c.data[:len(expected)]), expected)
                elif op == 'resize':
                    self.assertEqual(c.write(off, b'').cx, 0)
                    f.truncate(pos)
                else:
                    data = rng.randbytes(rng.randrange(1, 1026))
                    self.assertEqual(c.write(off, data).cx, len(data))
                    f.write(data)
        c.call(6, di=off)

    def checkpoint(self):
        c = self.card
        expected = snapshot(self.root)
        for folder in [Path()] + [p for p, data in expected.items() if data is None]:
            names = [p.name for p in expected if p.parent == folder]
            if folder.parts:
                names += ['.', '..']
            raw = c.first(4096, dos(folder/'*.*'), 0x37)
            actual = []
            for n in range(len(names)):
                if n:
                    raw = c.next_name(4096)
                base, ext = raw[:8].rstrip(), raw[8:].rstrip()
                actual.append((base + (b'.'+ext if ext else b'')).decode())
            c.call(0x1c, error=18)
            self.assertCountEqual(actual, names, dos(folder))

        self.assertEqual(c.lib.media_unmount(), 0)
        c.lib.rw_host_close()
        with tempfile.TemporaryDirectory(dir=c.work) as tmp:
            extract(c.image, tmp)
            observed = snapshot(Path(tmp))
            self.assertEqual(observed.keys(), expected.keys())
            for path, data in expected.items():
                self.assertEqual(observed[path], data, dos(path))
        self.assertEqual(c.lib.rw_host_open(str(c.image).encode(), 3), 0)
        self.assertEqual(c.lib.media_mount(), 0)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=lambda value: int(value, 0))
    parser.add_argument('--steps', type=int)
    args, remaining = parser.parse_known_args()
    if args.seed is not None:
        os.environ['OTTER_RANDOM_SEED'] = str(args.seed)
    if args.steps is not None:
        os.environ['OTTER_RANDOM_STEPS'] = str(args.steps)
    unittest.main(argv=[__file__, *remaining])
