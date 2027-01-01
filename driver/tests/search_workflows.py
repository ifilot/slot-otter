"""Shared FAT16/FAT32 regressions against the production DOS redirector."""
import subprocess

from fixture import BIG, RESERVED, TEXT
from search_fixture import install_tree


class SearchWorkflows:
    def next_name(self, offset):
        self.pointer(offset)
        self.call(0x1c)
        return bytes(self.data[offset+21:offset+32])

    def test_wildcard_existence_checks_do_not_truncate_listing(self):
        # Stop each inner wildcard after its first hit, as a file manager
        # checking whether a directory has any contents would do.
        self.path(r'S:\BATCH'); self.call(3)
        for i in range(1, 55):
            off = self.created(f'S:\\BATCH\\N{i:02}.DAT')
            self.call(6, di=off)
        outer, inner = 4096, 8192
        name = self.first(outer, r'S:\BATCH\*.DAT')
        for i in range(1, 55):
            if i > 1:
                name = self.next_name(outer)
            self.assertEqual(name, f'N{i:02}     DAT'.encode())
            self.assertEqual(self.first(inner, r'S:\SUBDIR\*.TXT'), b'INNER   TXT')
        self.pointer(outer); self.call(0x1c, error=18)

    def test_restoring_saved_search_position(self):
        # MS-DOS 5 hard disk control returns the second entry twice.
        self.first(4096, r'S:\*.TXT')
        self.data[8192:8213] = self.data[4096:4117]
        second = self.next_name(4096)
        self.assertEqual(self.next_name(8192), second)

    def test_saved_position_survives_other_completed_walks(self):
        self.first(4096, r'S:\*.BIN')
        self.first(8192, r'S:\*.COM')
        self.call(0x1c, error=18)
        self.first(8192, r'S:\SUBDIR\*.TXT')
        self.assertEqual(self.next_name(4096), b'BIG     BIN')

    def test_completed_sibling_walks_preserve_parent(self):
        for i in range(40):
            self.path(f'S:\\D{i}'); self.call(3)
        self.first(4096, r'S:\*.BIN')
        for i in range(40):
            self.first(8192, f'S:\\D{i}\\*.*', 0x37)
            self.assertEqual(self.next_name(8192), b'..         ')
            self.call(0x1c, error=18)
        self.assertEqual(self.next_name(4096), b'BIG     BIN')

    def install_search_tree(self, count):
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        files = install_tree(self.work, str(self.image)+'@@1048576', count)
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        return files

    def test_distinct_directory_searches_resume_independently(self):
        self.install_search_tree(256)
        for i in range(256):
            spec = f'S:\\D{i:03}\\*.*'
            self.assertEqual(self.first(4096+i*64, spec, 0x37), b'.          ')
        # Resume in a permutation, independently of creation order.
        for j in range(256):
            offset = 4096 + (j*73 % 256)*64
            self.assertEqual(self.next_name(offset), b'..         ')
            self.call(0x1c, error=18)

    def test_parent_survives_abandoned_directory_searches(self):
        self.install_search_tree(256)
        for count in (31, 32, 33, 64, 256):
            with self.subTest(abandoned=count):
                self.assertEqual(self.lib.media_mount(), 0)
                self.assertEqual(self.first(4096, r'S:\SRC\BATCH\*.DAT'), b'N01     DAT')
                for i in range(count):
                    self.first(8192, f'S:\\D{i:03}\\*.*', 0x37)
                for i in range(2, 55):
                    self.assertEqual(self.next_name(4096), f'N{i:02}     DAT'.encode())
                self.call(0x1c, error=18)

    def test_nightwatch_after_another_process_abandons_searches(self):
        expected = self.install_search_tree(30)
        for folder in ['SRC', r'SRC\BATCH', *[f'D{i:03}' for i in range(30)]]:
            self.first(4096, 'S:\\'+folder+r'\*.*', 0x37)
        self.put(self.sda, 0x10, 0x5678)  # Next program's PSP.

        def walk(folder, offset, copy, recurse=True):
            raw = self.first(offset, folder+r'\*.*', 0x37)
            while True:
                name = raw[:8].rstrip().decode()
                ext = raw[8:].rstrip().decode()
                if name not in ('.', '..'):
                    path = folder+'\\'+name+('.'+ext if ext else '')
                    if self.data[offset+32] & 16:
                        if recurse:
                            yield from walk(path, offset+64, copy)
                        else:
                            yield path
                    elif copy:
                        self.first(8192, path)
                        self.first(8192, path)
                        off = self.opened(name=path)
                        self.pointer()
                        size = self.call(8, di=off, cx=2048).cx
                        self.call(6, di=off)
                        yield path, bytes(self.data[:size])
                    else:
                        yield path
                self.pointer(offset)
                self.regs.ax = 0x111c
                self.assertEqual(self.lib.dispatch(), 1)
                if self.regs.flags & 1:
                    self.assertEqual(self.regs.ax, 18)
                    return
                raw = bytes(self.data[offset+21:offset+32])

        root = r'S:\SRC\BATCH'
        paths = {root+'\\'+p.replace('/', '\\'): data for p, data in expected.items()}
        for run in range(3):
            with self.subTest(run=run):
                self.assertEqual(list(walk(r'S:\SRC', 4096, False, False)), [root])
                self.assertEqual(list(walk(root, 4096, False)), list(paths))
                self.assertEqual(list(walk(root, 4096, True)), list(paths.items()))

    def test_copy_move_and_delete_without_remount(self):
        self.install_search_tree(64)
        self.first(4096, r'S:\*.BIN')
        for i in range(64):
            folder = f'S:\\D{i:03}'
            self.first(8192, folder+r'\*.*', 0x37)
            src = self.opened(name=r'S:\README.TXT')
            dst = self.created(folder+r'\COPY.TXT', slot=1)
            self.pointer()
            size = self.call(8, di=src, cx=512).cx
            self.assertEqual(bytes(self.data[:size]), TEXT)
            self.assertEqual(self.call(9, di=dst, cx=size).cx, size)
            self.call(6, di=src); self.call(6, di=dst)
            self.path(folder+r'\COPY.TXT')
            target = b'S:\\MOVED.TXT\0'
            self.sda[0x11e:0x11e+len(target)] = target
            self.call(0x11)
            self.path(r'S:\MOVED.TXT'); self.call(0x13)
            self.path(folder); self.call(1)
            self.pointer(8192); self.call(0x1c, error=18)
        self.assertEqual(self.next_name(4096), b'BIG     BIN')
        self.clean()

    def test_evicted_searches_across_directory_removal(self):
        self.install_search_tree(64)
        self.first(4096, r'S:\D000\*.*', 0x37)
        self.assertEqual(self.next_name(4096), b'..         ')
        self.first(8192, r'S:\SRC\BATCH\*.DAT')
        for i in range(1, 64):
            self.first(12288, f'S:\\D{i:03}\\*.*', 0x37)
        self.path(r'S:\D000'); self.call(1)
        self.path(r'S:\REUSED'); self.call(3)
        off = self.created(r'S:\REUSED\OTHER.DAT')
        self.call(6, di=off)
        self.pointer(4096); self.call(0x1c, error=18)
        self.assertEqual(self.next_name(8192), b'N02     DAT')

    def test_active_parent_survives_many_child_removals(self):
        self.install_search_tree(300)
        # Another walk at the same depth as D000 loses its cached position.
        self.first(12288, r'S:\SUBDIR\*.*', 0x37)
        self.first(4096, r'S:\SRC\BATCH\*.DAT')
        for i in range(300):
            folder = f'S:\\D{i:03}'
            self.first(8192, folder+r'\*.*', 0x37)
            self.assertEqual(self.next_name(8192), b'..         ')
            self.call(0x1c, error=18)
            self.path(folder); self.call(1)
        self.assertEqual(self.next_name(4096), b'N02     DAT')

        # An unverifiable position must never look like normal exhaustion.
        self.pointer(12288); self.call(0x1c, error=13)

    def test_nested_move_resumes_after_257_removals(self):
        # Nightwatch F6 to a different drive. The first subtree holds 16
        # nested directories and 241 leaves, then a file follows it on disk.
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        io = ['-i', str(self.image)+'@@1048576']
        chain = ['T' + '/A'*i for i in range(17)]
        leaves = [chain[-1]+f'/D{i:03}' for i in range(241)]
        subprocess.run(['mmd', *io, *['::'+d for d in chain+leaves]], check=True)
        tail = self.work/'TAIL.DAT'
        tail.write_bytes(b'last file')
        subprocess.run(['mcopy', *io, tail, '::T/TAIL.DAT'], check=True)
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        self.assertEqual(self.lib.media_mount(), 0)

        def start(folder, offset):
            self.assertEqual(self.first(offset, folder+r'\*.*', 0x37), b'.          ')
            self.assertEqual(self.next_name(offset), b'..         ')

        def remove(folder):
            self.path(folder); self.call(1)

        parents = ['S:\\'+d.replace('/', '\\') for d in chain]
        for depth, folder in enumerate(parents):
            offset = 4096+depth*64
            start(folder, offset)
            if depth < 16:
                self.assertEqual(self.next_name(offset), b'A          ')
        for i in range(len(leaves)):
            self.assertEqual(self.next_name(offset), f'D{i:03}       '.encode())
            folder = parents[-1]+f'\\D{i:03}'
            start(folder, 8192)
            self.call(0x1c, error=18)
            remove(folder)
        for depth in range(16, 0, -1):
            self.pointer(4096+depth*64); self.call(0x1c, error=18)
            remove(parents[depth])
        self.assertEqual(self.next_name(4096), b'TAIL    DAT')
        self.call(0x1c, error=18)

    def test_removal_during_cached_directory_walk(self):
        self.first(4096, r'S:\*.BIN')
        saved = bytes(self.data[4096:4149])
        self.assertEqual(self.lib.rw_host_replace(None), 0)
        self.call(0x1c, error=21)
        self.assertEqual(bytes(self.data[4096:4149]), saved)
        self.assertEqual(self.lib.rw_host_replace(str(self.image).encode()), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        self.call(0x1c, error=18)
        self.first(4096, r'S:\*.BIN')
        self.assertEqual(self.next_name(4096), b'BIG     BIN')

    def test_short_copy_at_disk_full_keeps_source_search_and_prefix(self):
        # Leave one free cluster. Mark other unused clusters bad in both
        # FATs so the fixture's directory and source chains stay intact.
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        fat16 = self.layout.get('fat_bits') == 16
        width = 2 if fat16 else 4
        bad = (0xfff7 if fat16 else 0x0ffffff7).to_bytes(width, 'little')
        start = self.layout['start'] + (1 if fat16 else RESERVED)
        with self.image.open('r+b') as disk:
            disk.seek(start*512)
            fat = bytearray(disk.read(self.layout['fatsz']*512))
            self.assertEqual(fat[1600*width:1601*width], bytes(width))
            for cluster in range(2, self.layout['clusters']+2):
                at = cluster*width
                if cluster != 1600 and not any(fat[at:at+width]):
                    fat[at:at+width] = bad
            for sector in (start, start+self.layout['fatsz']):
                disk.seek(sector*512)
                disk.write(fat)
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        self.first(32768, r'S:\*.BIN')
        src = self.opened(name=r'S:\BIG.BIN')
        dst = self.created(r'S:\PART.DAT', slot=1)
        size = self.layout['spc']*512
        self.pointer()
        self.assertEqual(self.call(8, di=src, cx=size+1).cx, size+1)
        self.assertEqual(self.call(9, di=dst, cx=size+1).cx, size)
        self.assertEqual(self.call(9, di=dst, cx=1).cx, 0)
        self.call(6, di=dst); self.call(6, di=src)
        self.assertEqual(self.next_name(32768), b'BIG     BIN')
        self.call(0x1c, error=18)
        self.assertEqual(self.lib.media_unmount(), 0)
        self.assertEqual(self.content('PART.DAT'), BIG[:size])
        self.assertEqual(self.content('BIG.BIN'), BIG)

    def test_removed_directory_never_returns_replacement_entries(self):
        self.path(r'S:\OLD'); self.call(3)
        self.first(8192, r'S:\*.TXT')
        self.first(4096, r'S:\OLD\*.*', 0x37)
        self.assertEqual(self.next_name(4096), b'..         ')
        self.path(r'S:\OLD'); self.call(1)
        self.path(r'S:\NEW'); self.call(3)
        off = self.created(r'S:\NEW\FRESH.TXT')
        self.call(6, di=off)
        self.pointer(4096); self.call(0x1c, error=18)
        # Rmdir must not invalidate an unrelated listing (recursive delete).
        self.assertTrue(self.next_name(8192).endswith(b'TXT'))

    def test_resume_across_rename_move_and_failed_rmdir(self):
        self.path(r'S:\DIR'); self.call(3)
        for name in ('A', 'B', 'C'):
            off = self.created(f'S:\\DIR\\{name}.DAT')
            self.call(6, di=off)
        self.assertEqual(self.first(4096, r'S:\DIR\*.DAT'), b'A       DAT')
        self.path(r'S:\DIR'); self.call(1, error=5)
        for src, dst, expected in [(r'S:\DIR', r'S:\RENAMED', b'B       DAT'),
                                   (r'S:\RENAMED', r'S:\SUBDIR\MOVED', b'C       DAT')]:
            self.path(src)
            target = dst.encode()+b'\0'
            self.sda[0x11e:0x11e+len(target)] = target
            self.call(0x11)
            self.assertEqual(self.next_name(4096), expected)
        self.call(0x1c, error=18)

    def test_directory_boundaries_and_interleaved_reads(self):
        # Install all fixtures offline in one pass. mcopy preserves argument
        # order, unlike a recursive copy from a host directory.
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        io = ['-i', str(self.image)+'@@1048576']
        files = [self.work/f'N{i:04}.DAT' for i in range(513)]
        for i, file in enumerate(files):
            file.write_bytes(i.to_bytes(2, 'little'))
        sizes = (15, 16, 17, 31, 32, 33, 63, 64, 65, 511, 512, 513)
        for n in sizes:
            dst = f'::D{n}'
            subprocess.run(['mmd', *io, dst], check=True)
            subprocess.run(['mcopy', *io, *files[:n], dst], check=True)
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        for n in sizes:
            with self.subTest(files=n):
                folder = f'S:\\D{n}'
                raw = self.first(4096, folder+r'\*.DAT')
                for i in range(n):
                    if i:
                        raw = self.next_name(4096)
                    self.assertEqual(raw, f'N{i:04}   DAT'.encode())
                    if i == 1:
                        self.data[8192:8213] = self.data[4096:4117]
                    if i % 16 == 0:
                        off = self.opened(name=folder+f'\\N{i:04}.DAT')
                        self.pointer()
                        self.assertEqual(self.call(8, di=off, cx=10).cx, 2)
                        self.assertEqual(bytes(self.data[:2]), i.to_bytes(2, 'little'))
                        self.call(6, di=off)
                        self.first(12288, folder+r'\N????.DAT')
                self.pointer(4096); self.call(0x1c, error=18)
                self.assertEqual(self.next_name(8192), b'N0002   DAT')
