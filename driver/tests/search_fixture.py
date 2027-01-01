"""Small reproduction of the Nightwatch copy after another DOS program exits."""
import subprocess


def install_tree(work, disk, directories=30):
    """Put the subtrees before the 54 ordinary files in FAT directory order."""
    io = ['-i', disk]
    subprocess.run(['mmd', *io, '::SRC', '::SRC/BATCH',
                    *[f'::D{i:03}' for i in range(directories)]], check=True)
    files = {}
    for folder in ('A', 'B', 'B/X'):
        dest = '::SRC/BATCH/' + folder
        subprocess.run(['mmd', *io, dest], check=True)
        files[folder + '/ONE.DAT'] = folder.encode()
        source = work / 'ONE.DAT'
        source.write_bytes(folder.encode())
        subprocess.run(['mcopy', *io, source, dest], check=True)
    names = [f'N{i:02}.DAT' for i in range(1, 55)]
    for i, name in enumerate(names):
        files[name] = bytes([i]) * (i*19+1)
        (work/name).write_bytes(files[name])
    subprocess.run(['mcopy', *io, *[work/name for name in names], '::SRC/BATCH'], check=True)
    return files
