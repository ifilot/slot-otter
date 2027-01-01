/* SPDX-License-Identifier: GPL-3.0-or-later
 * DOS 3.1-6.x INT 2F/11xx redirector. No INT 21 calls in resident code.
 * SDA/CDS/SFT offsets follow RBIL tables 01687,01690,01643,01641,01642.
 */
#include "OTTER.H"
#ifdef RW_DRIVER
#include "RWFS.H"
#endif
#include <string.h>

Registers regs;
U8 resident_stack[2048];
U8 FAR *dos_sda;
U16 dos_name_offset, dos_attr_offset;
U16 dos_search_offset, dos_found_offset;
U8 drive_number, dos_major;
U8 FAR *drive_cds;
U8 media_online;
#ifdef RW_DRIVER
static U16 rw_error_function,rw_error_code;
U16 resident_bytes, mount_sd_ticks, mount_fs_ticks;
U16 unload_state[5];
U8 saved_cds[0x58];
static U8 unload_blocked;
#endif
static U32 media_epoch=1;
#define MAX_OPEN 16
typedef struct {
    U8 FAR *sft;
#ifdef RW_DRIVER
    /* Installed access mode cannot change on remount. RO cursors and RW
     * directory state therefore never coexist in one open-file slot. */
    union { FileCursor cursor; RwFile disk; } state;
    U16 owner;
    U8 created_ro;
    /* Shared writes invalidate by serial, independently of DOS positions. */
    FileCursor read_cursor;
    U32 read_serial;
#else
    FileCursor cursor;
#endif
} OpenFile;
#ifdef RW_DRIVER
#define FILE_CURSOR(f) ((f)->state.cursor)
#define FILE_DISK(f) ((f)->state.disk)
#else
#define FILE_CURSOR(f) ((f)->cursor)
#endif
static OpenFile files[MAX_OPEN];
/* Keep the current directory at each depth during a recursive walk.
 * A child cannot displace an ancestor, even after enough removals to
 * exhaust the history. Each component needs at least a byte and a
 * separator. Slot zero is for resumed searches with no cached path. */
typedef struct { U32 parent,cluster; U16 hops,stamp; } SearchHint;
#define HINTS (PATH_MAX/2+1)
static SearchHint hints[HINTS];
#ifdef RW_DRIVER
/* DOS gives no FindClose. Record successful directory removals, not opens,
 * so a stale search cannot follow a freed cluster into a replacement. */
#define REMOVALS 256
static U32 removed[REMOVALS];
static U16 removal_count,small_removals;
static void CALLEE retire_directory(U32 parent);
#endif
/* Lookup consumes the path before writing its result; traversal uses its own
 * local entry. ENTRY's busy guard prevents another dispatch using this scratch. */
static union { char path[PATH_MAX]; U8 entry[32]; } scratch;
#define path (scratch.path)
#define entry (scratch.entry)

static U8 FAR *CALLEE far_at(U16 seg, U16 off) {
    /* Construct only; streaming transfers normalize before offset rollover. */
#ifdef HOST_TEST
    return test_far_at(seg,off);
#else
    return (U8 far *)MK_FP(seg,off);
#endif
}

static void disk_space(U32 free) {
    U32 total=volume.clusters;
    U16 unit=volume.spc;
    /* INT 2F/110Ch has WORD counts and a BYTE sector/unit field. Present
     * larger logical units until both counts fit; FAT addressing must keep
     * the physical BPB geometry. Round down so free bytes are never invented.
     * Keep synthesized units at most 32 KiB for older DOS applications.
     * Larger volumes saturate at the legacy limit, without WORD overflow. */
    if (free>total) free=total;
    while (total>65535UL && unit<64U) {
        total>>=1; free>>=1; unit<<=1;
    }
    regs.ax=0xf800|unit; regs.cx=512;
    regs.bx=total>65535UL?65535U:(U16)total;
    regs.dx=free>regs.bx?regs.bx:(U16)free;
}
static U8 FAR *CALLEE pointer_at(U8 FAR *p) { return far_at(get16(p+2), get16(p)); }
static int success(void) { regs.ax=0; regs.flags &= ~1; return 1; }
static int CALLEE error(U16 code) {
#ifdef RW_DRIVER
    if ((regs.ax&0xff00)==0x1100) { rw_error_function=regs.ax; rw_error_code=code; }
#endif
    regs.ax=code; regs.flags |= 1; return 1;
}
static U16 open_count(void) {
    U16 count=0;
    OpenFile *o;
    for (o=files;o<files+MAX_OPEN;++o) if (o->sft) ++count;
    return count;
}
static void offline(void) {
    media_online=0; ++media_epoch;
    memset(hints,0,sizeof(hints));
#ifdef RW_DRIVER
    removal_count=small_removals=0;
    /* Remember a lost dirty session before invalidating it. Discovery may
     * notice a removed card before /UNLOAD reaches the commit phase. */
    if (rw_dirty_session()) unload_blocked=1;
    rw_invalidate();
#endif
    fs_invalidate(); memset(&volume,0,sizeof(volume)); sd_release();
    if (drive_cds) {
        drive_cds[0]='A'+drive_number; drive_cds[1]=':';
        drive_cds[2]='\\'; drive_cds[3]=0;
    }
}
U16 media_unmount(void) {
    if (open_count()) return E_ACCESS;
#ifdef RW_DRIVER
    if (sd_write_enabled && media_online && rw_flush()) {
        U16 code=fs_error;
        offline(); return code;
    }
#endif
    offline(); return 0;
}
U16 media_mount(void) {
    U16 result;
#ifdef RW_DRIVER
    U16 start;
#endif
    if (open_count()) return E_ACCESS;
#ifdef RW_DRIVER
    /* A live remount must commit the old session before offline() discards its
     * dirty state. Failure takes it offline with the original evidence intact. */
    if (sd_write_enabled && media_online && rw_flush()) {
        result=fs_error; offline(); return result;
    }
#endif
    offline();
#ifdef RW_DRIVER
    /* A new RO mount or an SD initialization failure must not report an old
     * writable-mount rejection. offline()/queries preserve the last evidence. */
    memset(&mount_diag,0,sizeof(mount_diag));
    start=sd_ticks();
    result=(U16)sd_init();
    mount_sd_ticks=(U16)(sd_ticks()-start); mount_fs_ticks=0;
    if (result) { sd_release(); return E_NOTREADY; }
    start=sd_ticks();
    result=(U16)(sd_write_enabled ? rw_mount() : fs_mount());
    mount_fs_ticks=(U16)(sd_ticks()-start);
    if (result) {
#else
    if (sd_init()) { sd_release(); return E_NOTREADY; }
    if (fs_mount()) {
#endif
        result=fs_error; offline(); return result;
    }
    media_online=1; return 0;
}
static int ready(void) {
    if (!media_online) return 0;
    if (sd_check_media()) { offline(); return 0; }
    return 1;
}
static int filesystem_error(void) {
    U16 code=fs_error;
#ifdef RW_DRIVER
    if (sd_diag.poisoned || code==E_WRITE) offline();
    if (code>=SD_TIMEOUT) code=E_WRITE;
#endif
    if (code==E_READ || code==E_NOTREADY) offline();
    return error(code);
}
static int get_path(void) {
    U8 FAR *p;
    U16 i;
    p=dos_sda+dos_name_offset;
    if (p[0] != 'A'+drive_number || p[1]!=':') return 0;
    for (i=0; i<PATH_MAX; ++i) {
        path[i]=p[i]; if (!p[i]) return 1;
    }
    path[0]=0; return -1;
}
static int our_sft(U8 FAR *sft) {
    return (get16(sft+5)&0x803f)==(0x8000|drive_number);
}
static int our_cds(U8 FAR *cds) {
    return cds[0]=='A'+drive_number && cds[1]==':' && (get16(cds+0x43)&0x8000);
}
/* A null SFT finds a free slot. */
static OpenFile *CALLEE find_file(U8 FAR *sft) {
    OpenFile *o;
    for (o=files;o<files+MAX_OPEN;++o) if (o->sft==sft) return o;
    return 0;
}
/* Fill redirector-owned SFT fields only. DOS owns the reference count at +0
 * and sharing/PSP fields from +43; final close handles the count. */
static void CALLEE fill_sft(U8 FAR *sft,U16 mode,U8 attr,U16 time,U16 date,U32 size,
                            const U8 *name) {
    U16 i;
    put16(sft+2,mode); sft[4]=attr;
    put16(sft+5,0xc000|drive_number|((mode&0x80)?0x1000:0));
    for (i=7;i<13;++i) sft[i]=0;
    put16(sft+13,time); put16(sft+15,date); put32(sft+17,size);
    for (i=21;i<32;++i) sft[i]=0;
    for (i=0;i<11;++i) sft[32+i]=name[i];
}
#ifdef RW_DRIVER
#include "RWOPS.C"
#endif
static int CALLEE open_file(U8 FAR *sft, U16 mode, int extended) {
    U16 action;
    U32 cluster;
    OpenFile *file;
#ifdef RW_DRIVER
    if (sd_write_enabled)
        return rw_open_file(sft,mode,extended?(get16(dos_sda+0x2dd)&255):1,
                            extended?(U8)get16(dos_sda+0x2df):0);
#endif
    if ((mode&3)!=0) return error(E_ACCESS);
    if (extended) {
        action=dos_sda[0x2dd]; /* DOS also keeps internal flags in the next byte. */
        /* DOS COPY uses open-or-create (11h), even for a read-only source.
         * Permit its existing-file branch; lookup below never creates. */
        if (action!=1 && action!=0x11) return error(E_ACCESS);
    }
    if (fs_lookup(path, entry)) return filesystem_error();
    if (entry[11]&24) return error(E_ACCESS);
    cluster=fs_entry_cluster(entry);
    file=find_file(0);
    if (!file) return error(E_HANDLES);
    file->sft=sft; FILE_CURSOR(file).first=cluster;
    FILE_CURSOR(file).cluster=cluster; FILE_CURSOR(file).index=0;
    fill_sft(sft,mode,(U8)(entry[11]|1),get16(entry+22),get16(entry+24),
             get32(entry+28),entry);
    if (extended) regs.cx=1;
    return success();
}
static int read_file(U8 FAR *sft) {
    OpenFile *file;
    U32 position, size;
    U16 count, done;
    int result;
    /* dispatch checks ready(); mounting refuses all open references, so an
     * old file cannot coexist with newly mounted media. */
    file=find_file(sft);
    if (!file) { regs.cx=0; return error(6); }
#ifdef RW_DRIVER
    if (sd_write_enabled) {
        if ((get16(sft+2)&3)==1) { regs.cx=0; return error(E_ACCESS); }
        if (refresh_file(file)) { regs.cx=0; return filesystem_error(); }
    }
#endif
    position=get32(sft+21); size=get32(sft+17); count=regs.cx;
    if (position>=size || !count) { regs.cx=0; return success(); }
    if (size-position<count) count=(U16)(size-position);
#ifdef RW_DRIVER
    if (sd_write_enabled) {
        if (locked(file,position,count)) { regs.cx=0; return error(E_LOCK); }
        if (!rw_read_serial || file->read_serial!=rw_read_serial ||
            file->read_cursor.first!=FILE_DISK(file).first) {
            file->read_cursor.first=FILE_DISK(file).first;
            file->read_cursor.cluster=FILE_DISK(file).first;
            file->read_cursor.index=0;
            file->read_serial=rw_read_serial;
        }
        result=fs_read(&file->read_cursor,position,pointer_at(dos_sda+12),count,&done);
    } else
#endif
    result=fs_read(&FILE_CURSOR(file), position, pointer_at(dos_sda+12), count, &done);
    put32(sft+21, position+done); regs.cx=done;
    return result ? filesystem_error() : success();
}

/* DTA bytes 13..20: cluster, check nibble, position and a 15-bit
 * generation. For the first 65536 slots store the parent and ordinal.
 * Beyond that use the actual cluster and slot. The high bit selects
 * the format, so cluster size never takes bits from the generation. */
#define DIRECT_CURSOR 1UL  /* reserved cluster, never a directory */
static U16 CALLEE search_check(U32 parent,U16 index,U16 stamp) {
    U16 v=(U16)parent ^ (U16)(parent>>16) ^ index ^ stamp;
    v^=v>>8; v^=v>>4;
    /* The all-zero record means an exact lookup. At generation zero,
     * FAT16 root slot zero must still carry a continuation. */
    return (v ^ 1) & 15;
}
static SearchHint *CALLEE search_hint(U32 parent) {
    U16 i;
    for (i=0;i<HINTS;++i)
        if (hints[i].parent==parent) return &hints[i];
    return 0;
}
static void CALLEE save_search(U8 FAR *dta,U32 parent,DirCursor *cursor,U16 depth) {
    SearchHint *hint=search_hint(parent);
    U32 pos,base=parent==ROOT16 ? 0 : parent;
    U16 stamp=(U16)media_epoch & 0x7fff;
    if (parent!=DIRECT_CURSOR) {
        if (depth) {
            /* A rename can move the same directory to a different depth. */
            if (hint) hint->parent=0;
            hint=&hints[depth];
        } else if (!hint) hint=&hints[0];
        hint->parent=parent; hint->cluster=cursor->cluster;
        hint->hops=cursor->hops; hint->stamp=stamp;
    }
    pos=((U32)cursor->hops<<(fs_spc_shift+4)) + (cursor->slot-1);
    if (parent==DIRECT_CURSOR || pos>>16) {
        base=cursor->cluster; pos=cursor->slot-1;
        stamp|=0x8000;
    }
    put32(dta+13,base | ((U32)search_check(base,(U16)pos,stamp)<<28));
    put16(dta+17,(U16)pos); put16(dta+19,stamp);
}
#ifdef RW_DRIVER
static void CALLEE retire_directory(U32 parent) {
    SearchHint *hint=search_hint(parent);
    if (hint) hint->parent=0;
    ++media_epoch;
    removed[(U16)media_epoch % REMOVALS]=parent;
    if (removal_count<REMOVALS) ++removal_count;
}
#endif
static int CALLEE find_match(U8 FAR *dta, DirCursor *cursor, U32 parent, U16 depth) {
    U16 i;
    U8 attr;
    int result, match;
    while ((result=fs_next(cursor, entry))==0) {
        attr=entry[11];
        if (attr&8) {
            if (!(dta[12]&8)) continue;
        } else {
            if (dta[12]==8 || (attr & 0x16 & ~dta[12])) continue;
        }
        match=1;
        for (i=0; i<11; ++i)
            if (dta[i+1]!='?' && dta[i+1]!=entry[i]) { match=0; break; }
        if (!match) continue;
        if (parent) save_search(dta,parent,cursor,depth);
        /* DOS expects a raw FAT directory entry at +21, not a public DTA. */
        for (i=0; i<32; ++i) dta[21+i]=entry[i];
#ifdef RW_DRIVER
        if (!sd_write_enabled)
#endif
        dta[32]|=1;               /* report files as read-only */
        for (i=0; i<21; ++i) dos_sda[dos_search_offset+i]=dta[i];
        for (i=0; i<32; ++i) dos_sda[dos_found_offset+i]=dta[21+i];
        return success();
    }
    if (result<0) return filesystem_error();
    return error(E_NOMORE);
}
static int CALLEE find_next(U8 FAR *dta) {
    U32 token=get32(dta+13),parent=token&0x0fffffffUL;
    U16 index=get16(dta+17),stamp=get16(dta+19);
    U32 pos=index;
    U16 hops=0,age;
    SearchHint *hint;
    DirCursor cursor;
    if (!token && !index && !stamp) return error(E_NOMORE);
    if ((token>>28)!=search_check(parent,index,stamp)) return error(E_INVALID);
    if (stamp & 0x8000) {
        U16 i;
        /* The first wildcard read already walked this chain to its end.
         * Resume directly even if a different search displaced the hint.
         * Direct records always point beyond slot 65535. A small directory
         * cannot own such a record, and directory chains never shrink. */
        if (!fs_valid(parent) || index>=((U16)volume.spc<<4)) return error(E_INVALID);
        stamp&=0x7fff;
        cursor.cluster=parent; cursor.slot=index+1; cursor.hops=0;
        for (i=0;i<HINTS;++i) {
            hint=&hints[i];
            if (hint->parent && hint->cluster==parent && hint->stamp==stamp) {
                cursor.hops=hint->hops;
                return find_match(dta,&cursor,hint->parent,0);
            }
        }
        if (((U16)media_epoch&0x7fff)!=stamp) {
#ifdef RW_DRIVER
            if (!removal_count) return error(E_NOMORE);
            age=((U16)media_epoch-stamp)&0x7fff;
            if (age>small_removals) return error(E_INVALID);
#else
            return error(E_NOMORE);
#endif
        }
        return find_match(dta,&cursor,DIRECT_CURSOR,0);
    }
    if (!parent && volume.fat_bits==16) parent=ROOT16;
    hint=search_hint(parent);
    age=((U16)media_epoch-stamp)&0x7fff;
    if (age && (!hint || hint->stamp!=stamp)) {
#ifdef RW_DRIVER
        /* The journal is cleared on media change. Fail closed if too old
         * to prove that the directory has stayed allocated. */
        if (age>removal_count)
            return error(removal_count==REMOVALS ? E_INVALID : E_NOMORE);
        while (age) {
            --age;
            if (removed[((U16)media_epoch-age)%REMOVALS]==parent)
                return error(E_NOMORE);
        }
#else
        return error(E_NOMORE);
#endif
    }
    /* The saved first cluster is caller data. On a cold resume check
     * the directory's self-reference before following any cached position. */
    if (!hint && parent!=volume.root) {
        int result;
        if (!fs_valid(parent)) return error(E_INVALID);
        cursor.cluster=parent; cursor.hops=cursor.slot=0;
        result=fs_next(&cursor,entry);
        if (result<0) return filesystem_error();
        if (result || entry[11]!=16 || memcmp(entry,".          ",11) ||
            fs_entry_cluster(entry)!=parent) return error(E_INVALID);
    }
    cursor.cluster=parent;
    if (parent==ROOT16) {
        if (pos>=volume.root_entries) return error(E_INVALID);
        cursor.slot=index+1; cursor.hops=0;
    } else {
        cursor.slot=((U16)pos & (((U16)volume.spc<<4)-1))+1;
        cursor.hops=(U16)(pos>>(fs_spc_shift+4));
    }
    if (hint && hint->hops<=cursor.hops) {
        cursor.cluster=hint->cluster;
        hops=hint->hops;
    }
    while (hops<cursor.hops) {
        fs_error=0;
        cursor.cluster=fs_fat_entry(cursor.cluster);
        if (fs_error) return filesystem_error();
        if (!fs_valid(cursor.cluster)) return error(E_INVALID);
        ++hops;
    }
    return find_match(dta, &cursor, parent, 0);
}
static int find_first(U8 FAR *dta) {
    U32 parent;
    U8 pattern[11];
    U16 i, wild=0, depth=0;
    char leaf[13];
    DirCursor cursor;
    if (fs_parent(path, &parent, leaf)) return filesystem_error();
    if (!leaf[0] || fs_pattern(leaf, pattern, 1)) return error(E_PATH);
    dta[0]=0x80|drive_number;
    /* fs_pattern expands '*' to question marks. An exact 8.3 lookup is
     * complete after one match and must never evict a directory walk. */
    for (i=0; i<11; ++i) {
        dta[i+1]=pattern[i];
        if (pattern[i]=='?') wild=1;
    }
    dta[12]=dos_sda[dos_attr_offset];
    cursor.cluster=parent; cursor.slot=cursor.hops=0;
    if (wild) {
        DirCursor check=cursor;
        /* MS-DOS 5 masks a failed FindNext as normal exhaustion. Detect
         * persistent media faults before publishing any wildcard result.
         * Exact name lookups never need a second result. */
        if (fs_next(&check,0)<0) return filesystem_error();
        for (i=0;path[i];++i)
            if (path[i]=='\\' && path[i+1]!='\\') ++depth;
    } else for (i=13; i<21; ++i) dta[i]=0;
    return find_match(dta, &cursor, wild ? parent : 0, depth);
}

#ifdef RW_DRIVER
/* Private query records go to ES:DI only when CX and the offset fit. */
static int query_fits(U16 size) {
    return regs.cx>=size && regs.di<=65535U-size;
}
static int CALLEE query_out(const void *record,U16 size) {
    U16 i;
    U8 FAR *out=far_at(regs.es,regs.di);
    if (!query_fits(size)) return error(1);
    for (i=0;i<size;++i) out[i]=((const U8 *)record)[i];
    success(); regs.cx=size; return 1;
}
/* Share validation and commit paths between legacy and feedback controls. */
static U16 control_media(U16 command) {
    U16 i;
    U8 FAR *vector;
    if (command==1) return media_unmount();
    /* 3 mounts with one-shot dirty-volume recovery; see rw_recover. */
    if (command==2 || command==3) {
        rw_recover=(U8)(command==3 && sd_write_enabled); return media_mount();
    }
    vector=far_at(0,0x2f*4);
    if (get16(vector)!=unload_state[1] ||
        get16(vector+2)!=unload_state[2]) return E_ACCESS;
    if (open_count()) return E_ACCESS;
    /* A failed commit must leave the driver and CDS installed.
     * Do not turn a poisoned session into an apparent success. */
    if (unload_blocked || (sd_write_enabled && sd_diag.poisoned))
        return E_NOTREADY;
    if (sd_write_enabled && media_online && rw_flush())
        return fs_error;
    offline();
    for (i=0;i<(dos_major==3?0x51:0x58);++i)
        drive_cds[i]=saved_cds[i];
    return 0;
}
#endif

int dispatch(void) {
    U8 fn;
    U8 FAR *sft, FAR *dta;
    U32 size, offset, position;
    int owned;
    OpenFile *file;
    if (regs.ax==0xd74f) {
        if (regs.bx==0x4f54 && regs.dx==0x524f) {
#ifdef RW_DRIVER
            /* ABI 1 foreground feedback. Never enabled by DOS file callbacks.
             * Caller checks stdout before asking for BIOS console updates. */
            if (regs.si==12) { success(); regs.cx=1; return 1; }
            if ((regs.si>=1 && regs.si<=3) || regs.si==10 || regs.si==11) {
                U16 command=regs.si, code, feedback=0;
                if (command==11) {
                    command=regs.cx; feedback=regs.di;
                    if (!command || (command>3 && command!=10) || feedback>1)
                        return error(1);
                }
                rw_feedback(feedback);
                code=control_media(command);
                rw_feedback(0);
                return code ? error(code) : success();
            }
#else
            if (regs.si==1 || regs.si==2) {
                U16 code=regs.si==1 ? media_unmount() : media_mount();
                return code ? error(code) : success();
            }
#endif
#ifdef RW_DRIVER
            /* Query first; the transient caller validates DOS ownership and
             * the topmost vector before requesting the destructive phase.
             * Never free the TSR from its own code or private stack. */
            if (regs.si==9) {
                success(); regs.ax=unload_state[0]; regs.bx=unload_state[1];
                regs.cx=unload_state[2]; regs.dx=unload_state[3];
                regs.di=unload_state[4]; regs.si=OTTER_VERSION; return 1;
            }
            if (regs.si==8) {
                DriverInfo info;
                if (!query_fits(sizeof(info))) return error(1);
                info.flags=(U16)sd_card_info(info.cid,&info.last_lba);
                if (sd_write_enabled) info.flags|=2;
                if (media_online) {
                    info.flags|=4;
                    if (volume.fat_bits==16) info.flags|=32;
                }
                if (fs_required==16) info.flags|=64;
                if (fs_required==32) info.flags|=128;
                if (!sd_verify_writes) info.flags|=8;
                if (rw_skip_fat_check) info.flags|=16;
                if (rw_recover==2) info.flags|=256;
                info.version=OTTER_VERSION; info.resident=resident_bytes;
                info.sd_ticks=mount_sd_ticks; info.fs_ticks=mount_fs_ticks; info.abi=1;
                return query_out(&info,sizeof(info));
            }
            if (regs.si==13) return query_out(&mount_diag,sizeof(mount_diag));
            if (regs.si==4) return query_out(&sd_diag,sizeof(sd_diag));
            if (regs.si==7) {
                /* Pattern scanning measures this run, not a proof of worst-
                 * case stack space. See DOSREF.md for the private query ABI. */
                U16 unused=0;
                while (unused<sizeof(resident_stack) && resident_stack[unused]==0xa5) ++unused;
                success(); regs.ax=sizeof(resident_stack)-unused;
                regs.bx=unused; regs.cx=sizeof(resident_stack); return 1;
            }
            if (regs.si==6) {
                success(); regs.ax=rw_error_function; regs.bx=rw_error_code; return 1;
            }
            if (regs.si==5) {
                success(); regs.bx=sd_write_enabled; regs.dx=media_online;
                regs.cx=3; regs.di=sd_verify_writes; return 1; /* policy */
            }
#endif
            return error(1);
        }
        (void)ready();
        regs.ax=0x4f54; regs.bx=0x524f; regs.cx=drive_number;
        regs.dx=media_online; regs.si=open_count(); regs.di=sd_port; regs.bp=2;
#ifdef RW_DRIVER
        regs.bp=3;
#endif
        regs.flags &= ~1;
        return 1;
    }
    if ((regs.ax&0xff00)!=0x1100) return 0;
    fn=(U8)regs.ax;
    sft=far_at(regs.es, regs.di); dta=pointer_at(dos_sda+12);
    if (fn==0) { regs.ax=0x11ff; regs.flags &= ~1; return 1; }
    if (fn==0x1c || fn==0x1a) {
        if (dta[0]!=(0x80|drive_number)) return 0;
        if (!ready()) return error(E_NOTREADY);
        return find_next(dta);
    }
    if ((fn>=6 && fn<=0x0b) || fn==0x21 || fn==0x2d) {
        if (!our_sft(sft)) return 0;
        if (fn!=6 && fn!=7 && !ready()) {
            if (fn==8 || fn==9) regs.cx=0;
            return error(E_NOTREADY);
        }
        switch (fn) {
        case 6:
#ifdef RW_DRIVER
            if (sd_write_enabled) return rw_commit_file(sft,1);
#endif
            if (get16(sft)) put16(sft, get16(sft)-1);
            if (!get16(sft)) { file=find_file(sft); if (file) file->sft=0; }
            return success();
        case 7:
#ifdef RW_DRIVER
            if (sd_write_enabled) return rw_commit_file(sft,0);
#endif
            return success(); /* read-only commit: no pending writes */
        case 8: return read_file(sft);
        case 9:
#ifdef RW_DRIVER
            if (sd_write_enabled) return rw_write_file(sft);
#endif
            regs.cx=0; return error(E_ACCESS);
        case 0x0a:
#ifdef RW_DRIVER
            if (sd_write_enabled) return rw_lock_file(sft,fn);
#endif
            return success(); /* immutable files: locks are harmless */
#ifdef RW_DRIVER
        case 0x0b:
            if (sd_write_enabled) return rw_lock_file(sft,fn);
            return error(E_ACCESS);
#endif
        case 0x21:
#ifdef RW_DRIVER
            if (sd_write_enabled) {
                file=find_file(sft);
                if (!file) return error(6);
                if (refresh_file(file)) return filesystem_error();
            }
#endif
            size=get32(sft+17); offset=((U32)regs.cx<<16)|regs.dx;
            if (offset&0x80000000UL) {
                U32 magnitude;
                magnitude=~offset+1;
                if (magnitude>size) return error(1);
                position=size-magnitude;
            } else {
                if (offset>0xffffffffUL-size) return error(1);
                position=size+offset;
            }
            put32(sft+21, position); success();
            regs.ax=(U16)position; regs.dx=(U16)(position>>16); return 1;
        default: return error(E_ACCESS);
        }
    }
    if (fn==0x0c) {
        U32 free=0;
        if (!our_cds(sft)) return 0;
        if (!ready()) return error(E_NOTREADY);
#ifdef RW_DRIVER
        if (sd_write_enabled) {
            if (rw_free_space(&free)) return filesystem_error();
        }
#endif
        success(); disk_space(free);
        return 1;
    }
#ifdef RW_DRIVER
    if (fn==0x20 && sd_write_enabled && media_online) {
        /* Flush our volume, then chain with original registers so other
         * redirectors can flush too. ENTRY discards changed regs on chaining. */
        if (!ready()) return error(E_NOTREADY);
        if (rw_flush()) return filesystem_error();
        return 0;
    }
#endif
    /* 1Dh-26h are not associated with a filename or SFT; 21h returned above. */
    if (fn>=0x1d && fn<=0x26) return 0;
    /* Path calls: 01h-05h, 0Eh, 0Fh, 11h, 13h, 16h-19h, 1Bh and 2Eh. fn is nonzero. */
    if (!strchr("\1\2\3\4\5\16\17\21\23\26\27\30\31\33\56",fn)) return 0;
    owned=get_path();
    if (!owned) return 0;
    if (owned<0) return error(E_PATH);
    if (!ready()) return error(E_NOTREADY);
    switch (fn) {
    case 5:
        if (fs_lookup(path, entry)) {
            if (fs_error==E_NOTFOUND) fs_error=E_PATH;
            return filesystem_error();
        }
        return (entry[11]&16) ? success() : error(E_PATH);
    case 0x0f:
        if (fs_lookup(path, entry)) return filesystem_error();
        success(); regs.ax=entry[11]|1;
#ifdef RW_DRIVER
        if (sd_write_enabled) regs.ax=entry[11];
#endif
        size=get32(entry+28); regs.bx=(U16)(size>>16); regs.di=(U16)size;
        regs.cx=get16(entry+22); regs.dx=get16(entry+24); return 1;
    case 0x16: return open_file(sft, regs.param, 0);
    case 0x19:
    case 0x1b: return find_first(dta);
    case 0x2e:
        if (dos_major<4) return error(1);
        return open_file(sft, get16(dos_sda+0x2e1), 1);
    default:
#ifdef RW_DRIVER
        if (sd_write_enabled) return rw_path_operation(fn,sft);
#endif
        return error(E_ACCESS);

    }
}
