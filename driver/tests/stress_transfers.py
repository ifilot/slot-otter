#!/usr/bin/env python3
"""Replay transfers and media interruptions on disposable FAT16 and FAT32 cards.

Each round writes and reads back random spans in the fragmented BIG.BIN,
retries a transient failure and remounts after a clean close or injected fault.
No user images are accepted. Run with --cycles 4 for one of each scenario.
"""
import argparse
import ctypes as C
import random

from fixture import BIG, TEXT
from test_fat16_redirector import Fat16RedirectorTests
from test_rw_redirector import WritableRedirectorTests

# emulation/slot_model.h
REJECT_WRITE, DROP_WRITE, BAD_READ_LBA = 2, 7, 10
SCENARIOS = ('clean', 'read-crc', 'reject', 'remove')
PATH = r'S:\BIG.BIN'


def compare(test, actual, expected):
    # Keep a mismatch small even if most of the file differs.
    if actual != expected:
        first = next((i for i, pair in enumerate(zip(actual, expected))
                      if pair[0] != pair[1]), min(len(actual), len(expected)))
        test.fail(f'byte {first}, lengths {len(actual)}/{len(expected)}, '
                  f'got {actual[first:first+16]!r}, expected {expected[first:first+16]!r}')


def interrupt_read(test, handle, expected, rng):
    # Commit first to exercise a clean remount. Both fixtures start BIG.BIN
    # at cluster 100 and allocate every second cluster.
    test.call(7, di=handle)
    sector = rng.randrange(1, len(expected)//512)
    cluster, within = divmod(sector, test.layout['spc'])
    lba = test.layout['data'] + (100 + 2*cluster - 2)*test.layout['spc'] + within
    start = sector*512 - rng.randrange(1, 513)
    count = sector*512 - start
    test.seek(handle, start)
    test.pointer()
    test.data[:1024] = b'\xa5'*1024
    test.lib.rw_host_config(BAD_READ_LBA, lba)
    response = test.call(8, di=handle, cx=count+512, error=30)
    test.assertEqual(response.cx, count)
    test.assertEqual(test.get(test.sfts, handle+21, 4), start+count)
    compare(test, bytes(test.data[:count]), expected[start:start+count])
    compare(test, bytes(test.data[count:count+512]), b'\xa5'*512)
    test.lib.rw_host_config(BAD_READ_LBA, 0)


def interrupt_write(test, handle, expected, rng, writes, scenario):
    start = rng.randrange(len(expected)//512-3)*512
    data = rng.randbytes(1536)
    test.seek(handle, start)
    before = writes.value
    if scenario == 'reject':
        test.lib.rw_host_repeat(REJECT_WRITE, 1)
        test.assertEqual(test.write(handle, data, error=29).cx, 0)
        test.lib.rw_host_repeat(0, 0)
        test.assertEqual(writes.value-before, 3)
    else:
        # The model programs sector two but disappears before acknowledging
        # it. Sector three must never be attempted. This is an overwrite,
        # so the interrupted transfer cannot strand new allocation metadata.
        test.lib.rw_host_config(DROP_WRITE, 2)
        test.write(handle, data, error=21)
        test.assertEqual(writes.value-before, 2)
        expected[start:start+1024] = data[:1024]


def control(test, command, error=None):
    test.call(0, ax=0xd74f, bx=0x4f54, dx=0x524f, si=command, error=error)


def remount(test, handle, scenario, writes):
    if scenario == 'clean':
        test.call(6, di=handle)
        control(test, 1)
        control(test, 2)
        return
    test.assertEqual(C.c_ubyte.in_dll(test.lib, 'media_online').value, 0)
    before = writes.value
    test.assertEqual(test.write(handle, b'stale handle', error=21).cx, 0)
    control(test, 2, error=5)
    test.call(6, di=handle)
    if scenario == 'remove':
        test.assertEqual(test.lib.rw_host_replace(str(test.image).encode()), 0)
    if scenario == 'read-crc':
        control(test, 2)
        test.assertEqual(writes.value, before)
    else:
        # On these disposable cards we know exactly what was interrupted.
        # Plain mount must refuse a dirty card without modifying it.
        control(test, 2, error=13)
        test.assertEqual(writes.value, before)
        control(test, 3)
        test.assertEqual(C.c_ubyte.in_dll(test.lib, 'rw_recover').value, 2)
        test.assertEqual(writes.value-before, 2)


def exercise(test, args):
    C.c_int.in_dll(test.lib, 'sd_verify_writes').value = int(not args.noverify)
    rng = random.Random(args.seed)
    expected = bytearray(BIG)
    writes = C.c_uint.in_dll(test.lib, 'rw_host_writes')
    for cycle in range(args.cycles):
        scenario = SCENARIOS[cycle % len(SCENARIOS)]
        i = -1
        try:
            handle = test.opened(name=PATH, mode=2)
            for i in range(args.pairs):
                size = rng.choice((1, 31, 511, 512, 513, 1024, 4097))
                start = rng.randrange(len(expected)-size+1)
                data = rng.randbytes(size)
                test.seek(handle, start)
                test.assertEqual(test.write(handle, data).cx, size)
                expected[start:start+size] = data
                test.seek(handle, start)
                test.assertEqual(test.call(8, di=handle, cx=size).cx, size)
                compare(test, bytes(test.data[:size]), data)
            # One rejected data sector must be retried exactly once.
            start = rng.randrange(len(expected)//512)*512
            test.seek(handle, start)
            data = rng.randbytes(512)
            before = writes.value
            test.lib.rw_host_config(REJECT_WRITE, 1)
            test.assertEqual(test.write(handle, data).cx, 512)
            test.assertEqual(writes.value-before, 2)
            expected[start:start+512] = data
            if scenario == 'read-crc':
                interrupt_read(test, handle, expected, rng)
            elif scenario != 'clean':
                interrupt_write(test, handle, expected, rng, writes, scenario)
            remount(test, handle, scenario, writes)
            # Read the complete file independently, bypassing driver caches.
            compare(test, test.content('BIG.BIN'), expected)
            compare(test, test.content('README.TXT'), TEXT)
        except Exception as error:
            raise RuntimeError(f'seed={args.seed} cycle={cycle+1} {scenario} pair={i+1}') from error
    test.clean()
    control(test, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=20270101)
    parser.add_argument('--cycles', type=int, default=40, help='rounds per filesystem')
    parser.add_argument('--pairs', type=int, default=64, help='write/read pairs per round')
    parser.add_argument('--noverify', action='store_true', help='use /RW /NOVERIFY')
    args = parser.parse_args()
    if args.cycles < 4 or args.pairs < 1:
        parser.error('require at least four cycles and one pair per cycle')
    for bits, cls in ((16, Fat16RedirectorTests), (32, WritableRedirectorTests)):
        print(f'FAT{bits} seed={args.seed} cycles={args.cycles} pairs={args.pairs} '
              f'verify={not args.noverify}', flush=True)
        cls.setUpClass()
        try:
            test = cls()
            test.setUp()
            try:
                exercise(test, args)
            finally:
                test.tearDown()
        finally:
            cls.tearDownClass()
        print(f'PASS FAT{bits} {args.cycles*args.pairs*2} random transfers, '
              f'{args.cycles} retries and remounts, verified contents and fsck', flush=True)


if __name__ == '__main__':
    main()
