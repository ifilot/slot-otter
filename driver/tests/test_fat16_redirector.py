"""FAT16 through actual redirector callbacks, including fixed-root deletion."""
import ctypes as C
import unittest
from search_workflows import SearchWorkflows
import test_rw_redirector as common
from fat16_fixture import prepare
from fixture import entry


class Fat16RedirectorTests(SearchWorkflows, unittest.TestCase):
    library_name="fat16-rwredir"
    memory=common.WritableRedirectorTests.memory
    put=common.WritableRedirectorTests.put
    get=common.WritableRedirectorTests.get
    pointer=common.WritableRedirectorTests.pointer
    path=common.WritableRedirectorTests.path
    call=common.WritableRedirectorTests.call
    opened=common.WritableRedirectorTests.opened
    first=common.WritableRedirectorTests.first
    created=common.WritableRedirectorTests.created
    write=common.WritableRedirectorTests.write
    seek=common.WritableRedirectorTests.seek
    clean=common.WritableRedirectorTests.clean
    test_set_directory_attributes_preserves_type_and_metadata = common.WritableRedirectorTests.test_set_directory_attributes_preserves_type_and_metadata
    test_set_file_attributes_preserves_file_type = common.WritableRedirectorTests.test_set_file_attributes_preserves_file_type
    test_nightwatch_directory_copy_enumerates_all_54_files = (
        common.WritableRedirectorTests.test_nightwatch_directory_copy_enumerates_all_54_files)

    @classmethod
    def setUpClass(cls):
        common.WritableRedirectorTests.setUpClass.__func__(cls)
    @classmethod
    def tearDownClass(cls):
        common.WritableRedirectorTests.tearDownClass.__func__(cls)
    def setUp(self):
        self.image=self.work/'fat16.img';self.layout=prepare(self.image)
        self.lib.test_reset()
        C.c_ubyte.in_dll(self.lib,'fs_required').value=0
        C.c_int.in_dll(self.lib,'sd_write_enabled').value=1
        C.c_int.in_dll(self.lib,'sd_verify_writes').value=1
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(),3),0)
        self.sda,self.cds,self.sfts,self.data=[self.memory(n) for n in range(1,5)]
        self.put(self.sda,0x10,0x1234)
        self.assertEqual(self.lib.media_mount(),0)
    def tearDown(self):
        self.lib.rw_host_close()
        C.c_ubyte.in_dll(self.lib,'fs_required').value=0
    def content(self,path):
        self.call(0x20,handled=False)
        return common.WritableRedirectorTests.content(self,path)
    def test_first_root_slot_at_generation_rollover(self):
        # FAT16 root ID, first slot and generation can legitimately all
        # be zero. Only exact lookups may use an empty continuation.
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        with self.image.open('r+b') as disk:
            offset = self.layout['root_lba']*512
            disk.seek(offset)
            label, readme = disk.read(32), disk.read(32)
            disk.seek(offset)
            disk.write(readme+label)
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        # Test reset starts at 1. Setup, unmount and mount add three.
        for _ in range(32768-4):
            self.assertEqual(self.lib.media_unmount(), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        self.assertEqual(self.first(4096, r'S:\README.TXT'), b'README  TXT')
        self.call(0x1c, error=18)
        self.assertEqual(self.first(4096, r'S:\*.TXT'), b'README  TXT')
        self.assertEqual(self.next_name(4096), b'HIGH    TXT')
        self.call(0x1c, error=18)
        self.clean()

    def test_full_fixed_root_ends_at_last_slot(self):
        self.assertEqual(self.lib.media_unmount(), 0)
        self.lib.rw_host_close()
        with self.image.open('r+b') as disk:
            disk.seek(self.layout['root_lba']*512)
            for i in range(512):
                disk.write(entry(f'F{i:07}.TXT', 32))
            # A sentinel immediately past the fixed root must never match.
            disk.write(entry('OUTSIDE.TXT', 32))
        self.assertEqual(self.lib.rw_host_open(str(self.image).encode(), 3), 0)
        self.assertEqual(self.lib.media_mount(), 0)
        for i in range(512):
            name = self.next_name(4096) if i else self.first(4096)
            self.assertEqual(name, f'F{i:07}TXT'.encode())
            if i == 510:
                self.data[8192:8213] = self.data[4096:4117]
        self.call(0x1c, error=18)
        self.assertEqual(self.next_name(8192), b'F0000511TXT')
        self.call(0x1c, error=18)

    def test_fixed_root_create_read_rename_delete(self):
        off=self.created();self.write(off,b'FAT16 DOS callbacks')
        self.call(6,di=off)
        self.assertEqual(self.content('NEW.BIN'),b'FAT16 DOS callbacks')
        self.path('S:\\NEW.BIN');self.call(0x13)
        self.path('S:\\NEW.BIN');self.call(0x16,param=0,error=2)
        self.clean()
    def test_card_info_format_policy_and_offline_reporting(self):
        for restriction in (0,16):
            C.c_ubyte.in_dll(self.lib,'fs_required').value=restriction
            self.assertEqual(self.lib.media_mount(),0)
            self.call(0,ax=0xd74f,bx=0x4f54,dx=0x524f,si=8,cx=32,es=4,di=4096)
            self.assertEqual(self.get(self.data,4096+28),39+(64 if restriction else 0))
        self.assertEqual(self.lib.media_unmount(),0)
        self.call(0,ax=0xd74f,bx=0x4f54,dx=0x524f,si=8,cx=32,es=4,di=4096)
        self.assertEqual(self.get(self.data,4096+28),66)
        C.c_ubyte.in_dll(self.lib,'fs_required').value=32
        self.assertEqual(self.lib.media_mount(),13)
        self.call(0,ax=0xd74f,bx=0x4f54,dx=0x524f,si=8,cx=32,es=4,di=4096)
        self.assertFalse(self.get(self.data,4096+28)&36)
