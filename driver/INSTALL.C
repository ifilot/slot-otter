/* Installation-only far C. Generated INITTAIL/INITDATA segments are released
 * after the retained call gates restore CRT vectors and keep the resident core.
 * Near pointers still use original DGROUP; every code call crosses far gates.
 * No runtime/library near calls are permitted in the generated installer ASM.
 */
#define RW_DRIVER
#define INSTALL_BUILD
/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "OTTER.H"

#include "RWFS.H"
#include "INSTALL.H"



static U16 far i_strlen(const char *p) { U16 n=0; while (*p++) ++n; return n; }
static int far i_strcmp(const char *a,const char *b) {
    while (*a && *a==*b) { ++a; ++b; }
    return (U8)*a-(U8)*b;
}
static int far i_strncmp(const char *a,const char *b,U16 n) {
    while (n && *a && *a==*b) { ++a; ++b; --n; }
    return n?(U8)*a-(U8)*b:0;
}
static void far i_fill(void *p,U8 value,U16 n) {
    U8 *out=p; while (n--) *out++=value;
}
static void far i_zero(void *p,U16 n) { i_fill(p,0,n); }

#define PORT_SCOPE static
#define PORT_CALL far
#define PORT_PARSE i_parse_port
#define PORT_UPPER i_option_upper
#include "PORTBODY.H"

extern unsigned _psp;
extern U8 resident_end;

/* Installer/control output only. Avoid pulling stdio formatting, streams and
 * buffering into the TSR. DOS handle 1 preserves command-line redirection. */
typedef void interrupt far (*Vector)(void);
/* DOS get/set interrupt vector through the discarded interrupt helper. */
static Vector far vector_get(U8 n) {
    union REGS r;
    struct SREGS s;
    segread(&s); r.h.ah=0x35; r.h.al=n; int86x(0x21,&r,&r,&s);
    return (Vector)MK_FP(s.es,r.x.bx);
}
static void far vector_set(U8 n,Vector handler) {
    union REGS r;
    struct SREGS s;
    segread(&s); r.h.ah=0x25; r.h.al=n;
    r.x.dx=FP_OFF(handler); s.ds=FP_SEG(handler); int86x(0x21,&r,&r,&s);
}
/* Initialized installer data moves to discarded INITDATA; uninitialized
 * statics would land in resident _BSS (installer_segments.py rejects them). */
static U16 control_error=0;
/* Whitespace-separated words of the PSP command tail; slot 0 is unused. */
#define MAX_ARGUMENTS 24
static char command_tail[128]={0};
static char *arguments[MAX_ARGUMENTS]={0};
static int far command_line(void) {
    U8 far *psp=(U8 far *)MK_FP(_psp,0);
    U16 i, length=psp[0x80];
    int count=1;
    /* EXEC can use the full PSP tail through byte FFh. Do not silently
     * drop the last byte of a switch or accept an oversized prefix. */
    if (length>=sizeof(command_tail)) return -1;
    for (i=0;i<length;++i) command_tail[i]=psp[0x81+i];
    command_tail[length]=0;
    for (i=0;;) {
        while (command_tail[i]==' ' || command_tail[i]=='\t') command_tail[i++]=0;
        if (!command_tail[i]) return count;
        if (count==MAX_ARGUMENTS) return -1;
        /* Accept quoted whole switches, as the former CRT parser did.
         * Reject malformed or joined tokens before installing anything. */
        if (command_tail[i]=='"') {
            arguments[count++]=command_tail+(++i);
            while (command_tail[i] && command_tail[i]!='"') ++i;
            if (!command_tail[i]) return -1;
            command_tail[i++]=0;
            if (command_tail[i] && command_tail[i]!=' ' && command_tail[i]!='\t') return -1;
        } else {
            arguments[count++]=command_tail+i;
            while (command_tail[i] && command_tail[i]!=' ' && command_tail[i]!='\t') ++i;
        }
    }
}
static void far text(const char *value) {
    union REGS r;
    r.x.ax=0x4000; r.x.bx=1; r.x.cx=i_strlen(value); r.x.dx=(U16)value;
    int86(0x21,&r,&r);
}
static void far line(const char *value) { text(value); text("\r\n"); }
static void far number(U16 value, U16 base, U16 width) {
    char buffer[12], *p=buffer+11;
    U16 digit;
    *p=0;
    do {
        digit=(U16)(value%base); value/=base;
        *--p=(char)(digit<10?'0'+digit:'A'+digit-10);
        if (width) --width;
    } while (value);
    while (width--) *--p='0';
    text(p);
}
static void far letter(U16 drive) { char value[2]; value[0]='A'+drive; value[1]=0; text(value); }
static void far mount_error(U16 code) {
    text("Cannot mount card (DOS error "); number(code,10,0);
    line("); drive is offline.");
}
/* Installation/control-only diagnostics. These strings and formatting leave
 * memory with INITTAIL/INITDATA; the resident 40-byte snapshot is unchanged. */
static void far sd_report(const SdDiagnostic *d) {
    const U16 *lba=(const U16 *)&d->lba;
    text("SD: error="); number(d->error,10,0);
    text(" stage="); number(d->stage,10,0);
    text(" LBA_hex="); number(lba[1],16,4); number(lba[0],16,4);
    text(" R1="); number(d->r1,16,2);
    text(" token="); number(d->token,16,2);
    text(" status="); number(d->status,16,2);
    text(" poison="); number(d->poisoned,10,0);
    text(" attempts="); number(d->attempts,10,0); line("");
}
static void far mount_report(const MountDiagnostic *d) {
    const U16 *lba=(const U16 *)&d->lba, *value=(const U16 *)&d->value;
    if (!d->check) return;
    text("Writable mount refused: ");
    switch (d->check) {
    case MOUNT_GEOMETRY: line("unsupported or invalid filesystem geometry."); break;
    case MOUNT_CAPACITY: line("volume exceeds card capacity or FAT address is inconsistent."); break;
    case MOUNT_RESERVED: line("invalid reserved metadata location."); break;
    case MOUNT_BACKUP_BOOT: line("backup boot sector differs or is invalid."); break;
    case MOUNT_MIRRORS: line("FAT copies disagree."); break;
    case MOUNT_FLAGS:
        if (!(d->value&(d->fat_bits==16?0x8000UL:0x08000000UL))) {
            line("volume was not cleanly unmounted.");
            line("If it was switched off after all writes finished, run OTTERSD /MOUNT /RECOVER.");
        } else line("FAT reports a previous I/O error. Check the card with CHKDSK on another computer.");
        break;
    case MOUNT_FSINFO: line("invalid primary FAT32 FSInfo signatures."); break;
    case MOUNT_BACKUP_INFO: line("invalid backup FAT32 FSInfo signatures."); break;
    default: line("filesystem validation failed."); break;
    }
    text("FS: check="); number(d->check,10,0);
    text(" FAT="); number(d->fat_bits,10,0);
    text(" LBA_hex="); number(lba[1],16,4); number(lba[0],16,4);
    text(" value_hex="); number(value[1],16,4); number(value[0],16,4); line("");
}
static void far resident_sd_report(void) {
    SdDiagnostic d;
    MountDiagnostic m;
    union REGS r;
    struct SREGS s;
    i_zero(&r,sizeof(r)); i_zero(&d,sizeof(d)); segread(&s); s.es=s.ds;
    r.x.ax=0xd74f; r.x.bx=0x4f54; r.x.dx=0x524f; r.x.si=4;
    r.x.cx=sizeof(d); r.x.di=(U16)&d; int86x(0x2f,&r,&r,&s);
    if (!r.x.cflag && r.x.cx==sizeof(d)) sd_report(&d);
    else line("SD diagnostic query unavailable.");
    i_zero(&r,sizeof(r)); i_zero(&m,sizeof(m));
    r.x.ax=0xd74f; r.x.bx=0x4f54; r.x.dx=0x524f; r.x.si=13;
    r.x.cx=sizeof(m); r.x.di=(U16)&m; int86x(0x2f,&r,&r,&s);
    /* Older resident versions have no filesystem query. Keep their SD report. */
    if (!r.x.cflag && r.x.cx==sizeof(m)) mount_report(&m);
}
/* Detect the console once, before entering resident code. Files, pipes, NUL
 * and other devices receive plain phase/completion lines, never animation. */
static U16 far console_output(void) {
    union REGS r;
    r.x.ax=0x4400; r.x.bx=1; int86(0x21,&r,&r);
    return !r.x.cflag && (r.x.dx&0x82)==0x82;
}
static void far version(U16 value) {
    number(value>>8,10,0); text(".");
    number((value>>4)&15,10,0); text("."); number(value&15,10,0);
}
static void far control_call(U16 command,U16 console) {
    union REGS r;
    U16 feedback;
    i_zero(&r,sizeof(r)); r.x.ax=0xd74f; r.x.bx=0x4f54;
    r.x.dx=0x524f; r.x.si=12; int86(0x2f,&r,&r);
    feedback=!r.x.cflag && r.x.cx==1;
    i_zero(&r,sizeof(r)); r.x.ax=0xd74f; r.x.bx=0x4f54; r.x.dx=0x524f;
    r.x.si=feedback?11:command; r.x.cx=command; r.x.di=console;
    int86(0x2f,&r,&r);
    /* Keep the result in transient storage, outside resident driver state. */
    control_error=r.x.cflag?r.x.ax:0;
}
/* Query 8 flags of the resident driver, or 0 when unavailable. */
static U16 far driver_flags(U16 *version) {
    DriverInfo info;
    union REGS r;
    struct SREGS s;
    i_zero(&r,sizeof(r)); r.x.ax=0xd74f; r.x.bx=0x4f54;
    r.x.dx=0x524f; r.x.si=8; r.x.cx=sizeof(info); r.x.di=(U16)&info;
    segread(&s); s.es=s.ds; int86x(0x2f,&r,&r,&s);
    if (r.x.cflag || r.x.cx!=sizeof(info) || info.abi!=1) return *version=0;
    *version=info.version; return info.flags;
}
static void far recover_report(int recovered) {
    if (!recovered) { line("Volume was already clean; /RECOVER changed nothing."); return; }
    line("Recovered: volume was not cleanly unmounted; all FAT copies match; marked clean.");
    line("Not checked: lost clusters or a file being written at power-off. If unsure, use CHKDSK on another computer.");
}
static int far usage(void) {
    line("OTTERSD " OTTER_VERSION_TEXT " - Slot-otter verified FAT16/FAT32 drive");
    line("Usage: OTTERSD /DRIVE:S [/PORT:330] [/RW | /RO] [/NOVERIFY] [/SKIPFATCHECK] [/RECOVER] [/FAT16 | /FAT32]");
    line("Writing is disabled unless /RW is supplied at installation.");
    line("       OTTERSD /MOUNT [/RECOVER] | /UNMOUNT | /STATUS | /UNLOAD");
    line("/RECOVER (with /RW): accept a card not cleanly unmounted if its FAT copies match.");
    line("Requires DOS 3.1-6.x, 8088+, SDHC/SDXC, and LASTDRIVE >= letter.");
    return 1;
}
/* The caller is a separate DOS process. Return from the resident bridge,
 * detach INT 2F, then release its PSP block using DOS. No resident instruction
 * or pointer may be used after AH=49. Refuse a later TSR in the vector chain:
 * DOS cannot safely splice an arbitrary third-party interrupt handler. */
static int far unload_driver(U16 drive,U16 console) {
    union REGS r;
    struct SREGS s;
    U16 psp, own_off, own_seg, old_off, old_seg, released;
    U8 far *mcb;
    void interrupt far (*handler)(void);
    r.h.ah=0x19; int86(0x21,&r,&r);
    if (r.h.al==drive) {
        line("Change to a local drive (for example C:) before /UNLOAD."); return 1;
    }
    i_zero(&r,sizeof(r)); r.x.ax=0xd74f; r.x.bx=0x4f54;
    r.x.dx=0x524f; r.x.si=9; int86(0x2f,&r,&r);
    if (r.x.cflag || r.x.si!=OTTER_VERSION || !r.x.ax) {
        line("Unload requires the matching OTTERSD version; reboot to replace an older driver."); return 1;
    }
    psp=r.x.ax; own_off=r.x.bx; own_seg=r.x.cx; old_off=r.x.dx; old_seg=r.x.di;
    handler=getvect(0x2f);
    if (FP_OFF(handler)!=own_off || FP_SEG(handler)!=own_seg) {
        line("Cannot unload: a later TSR hooks INT 2F. Remove it first, or reboot."); return 1;
    }
    mcb=(U8 far *)MK_FP(psp-1,0);
    if ((mcb[0]!='M' && mcb[0]!='Z') || get16(mcb+1)!=psp ||
        own_seg<psp || own_seg-psp>=get16(mcb+3) ||
        get16((U8 far *)MK_FP(psp,0))!=0x20cd) {
        line("Cannot unload: resident DOS memory ownership is invalid."); return 1;
    }
    released=get16(mcb+3)*16;
    line("Unloading OTTERSD; checking pending changes. Please wait...");
    control_call(10,console);
    if (control_error) {
        if (control_error==E_ACCESS) line("Cannot unload: close all SD files; remove any later INT 2F TSR.");
        else { line("Cannot unload: card commit failed. Driver remains resident; save diagnostics before reboot.");
               resident_sd_report(); }
        return 1;
    }
    setvect(0x2f,(void interrupt far (*)(void))MK_FP(old_seg,old_off));
    segread(&s); s.es=psp; r.h.ah=0x49; int86x(0x21,&r,&r,&s);
    if (r.x.cflag) {
        line("Driver detached, but DOS could not free its memory. Reboot to reclaim it."); return 1;
    }
    text("OTTERSD unloaded; resident memory released: "); number(released,10,0);
    line(" bytes. SD drive is no longer available.");
    return 0;
}

int far installer(void) {
    char **argv=arguments;
    int argc=command_line();
    union REGS r;
    struct SREGS s;
    U8 far *lol, far *cds;
    void interrupt far (*previous)(void);
    U16 cds_size, paragraphs, env, mounted, console;
    U16 port;
    int i, have_drive, command, have_port, have_access, have_noverify, have_skipfat, have_format;
    int have_recover;
    have_drive=command=have_port=have_access=have_noverify=have_skipfat=have_format=0;
    have_recover=0;
    if (argc<0) return usage();
    for (i=1; i<argc; ++i) {
        i_option_upper(argv[i]);
        if (!i_strncmp(argv[i], "/DRIVE:", 7) && i_strlen(argv[i])==8 &&
            argv[i][7]>='C' && argv[i][7]<='Z') {
            drive_number=argv[i][7]-'A'; have_drive=1;
        } else if (!i_strncmp(argv[i], "/PORT:", 6)) {
            if (!i_parse_port(argv[i]+6,&port))
                return usage();
            sd_port=(U16)port; have_port=1;
        } else if (!i_strcmp(argv[i],"/RW") && !have_access) {
            sd_write_enabled=1; have_access=1;
        } else if (!i_strcmp(argv[i],"/RO") && !have_access) {
            sd_write_enabled=0; have_access=1;
        } else if (!i_strcmp(argv[i],"/NOVERIFY") && !have_noverify) {
            sd_verify_writes=0; have_noverify=1;
        } else if (!i_strcmp(argv[i],"/FAT16") && !have_format) {
            fs_required=16; have_format=1;
        } else if (!i_strcmp(argv[i],"/FAT32") && !have_format) {
            fs_required=32; have_format=1;
        } else if (!i_strcmp(argv[i],"/SKIPFATCHECK") && !have_skipfat) {
            rw_skip_fat_check=1; have_skipfat=1;
        } else if (!i_strcmp(argv[i],"/RECOVER") && !have_recover) {
            have_recover=1;
        } else if (!i_strcmp(argv[i],"/MOUNT") && !command) command=2;
        else if (!i_strcmp(argv[i],"/UNMOUNT") && !command) command=1;
        else if (!i_strcmp(argv[i],"/STATUS") && !command) command=3;
        else if (!i_strcmp(argv[i],"/UNLOAD") && !command) command=4;
        else return usage();
    }
    if ((!command && !have_drive) || (command && (have_drive || have_port)))
        return usage();
    if (command && (have_access || have_format)) return usage();
    if (have_noverify && (command || !sd_write_enabled)) return usage();
    if (have_skipfat && (command || !sd_write_enabled)) return usage();
    if (have_recover && (command?command!=2:!sd_write_enabled)) return usage();
    line("OTTERSD " OTTER_VERSION_TEXT " - Slot-otter FAT16/FAT32 driver");
    console=console_output();
    i_zero(&r,sizeof(r)); r.x.ax=0xd74f; int86(0x2f,&r,&r);
    if (command) {
        if (r.x.ax!=0x4f54 || r.x.bx!=0x524f) {
            line("OTTERSD is not resident."); return 1;
        }
        if (command==4) return unload_driver(r.x.cx,console);
        if (command==3) {
            DriverInfo info;
            text("OTTERSD "); letter(r.x.cx); text(r.x.dx?": mounted, ":": offline, ");
            number(r.x.si,10,0); text(" open files, port "); number(r.x.di,16,3); line(".");
            i_zero(&r,sizeof(r)); r.x.ax=0xd74f; r.x.bx=0x4f54;
            r.x.dx=0x524f; r.x.si=8; r.x.cx=sizeof(info); r.x.di=(U16)&info;
            segread(&s); s.es=s.ds; int86x(0x2f,&r,&r,&s);
            if (!r.x.cflag && r.x.cx==sizeof(info) && info.abi==1) {
                text("Resident driver version: "); version(info.version); line("");
                line(!(info.flags&4)?"Filesystem: offline":
                    (info.flags&32)?"Filesystem: FAT16":"Filesystem: FAT32");
                line((info.flags&64)?"Format restriction: FAT16":
                    (info.flags&128)?"Format restriction: FAT32":"Format restriction: automatic");
                text("Resident allocation: "); number(info.resident,10,0); line(" bytes.");
                line((info.flags&8)?
                    "Write readback: DISABLED; silent corruption may go undetected.":
                    "Write readback: enabled.");
                line(!(info.flags&2)?"Mount FAT comparison: not applicable (read-only).":(info.flags&16)?
                    "Mount FAT comparison: SKIPPED; sector/commit checks remain.":
                    "Mount FAT comparison: enabled.");
            }
            resident_sd_report();
            return 0;
        }
        if (have_recover) {
            U16 resident_version, flags=driver_flags(&resident_version);
            if (resident_version!=OTTER_VERSION) {
                line("/RECOVER requires resident OTTERSD " OTTER_VERSION_TEXT "."); return 1;
            }
            if (!(flags&2)) { line("/RECOVER requires a driver installed with /RW."); return 1; }
        }
        line(command==1?
            "Unmounting card; checking pending changes. Please wait...":
            "Mounting card; initializing SD and checking filesystem. Please wait...");
        control_call(have_recover?3:(U16)command,console);
        if (control_error) {
            if (control_error==5) line("Close all files on the drive before mounting or unmounting.");
            else mount_error(control_error);
            resident_sd_report();
            return 1;
        }
        line(command==1?"OTTERSD drive is offline; card may be removed.":
                           "OTTERSD card mounted in its installed access mode.");
        if (have_recover) {
            U16 resident_version;
            recover_report((driver_flags(&resident_version)&256)!=0);
        }
        return 0;
    }
    if (r.x.ax==0x4f54 && r.x.bx==0x524f) {
        text("OTTERSD is already resident on "); letter(r.x.cx); line(":."); return 1;
    }
    r.h.ah=0x30; int86(0x21,&r,&r); dos_major=r.h.al;
    if (dos_major<3 || dos_major>6 || (dos_major==3 && r.h.ah<10)) {
        line("Unsupported DOS version; requires MS/PC-DOS 3.1-6.x."); return 1;
    }
    r.x.ax=0x5d06; r.x.dx=0; segread(&s); int86x(0x21,&r,&r,&s);
    if (r.x.cflag) { line("Cannot obtain DOS SDA."); return 1; }
    dos_sda=(U8 far *)MK_FP(s.ds,r.x.si);
    dos_name_offset=dos_major==3?0x92:0x9e;
    dos_attr_offset=dos_major==3?0x23a:0x24d;
    dos_search_offset=dos_major==3?0x192:0x19e;
    dos_found_offset=dos_search_offset+21;
    r.h.ah=0x52; int86x(0x21,&r,&r,&s);
    lol=(U8 far *)MK_FP(s.es,r.x.bx);
    if (drive_number>=lol[0x21]) {
        text("Set LASTDRIVE="); letter(drive_number); line(" or higher in CONFIG.SYS and reboot.");
        return 1;
    }
    cds_size=dos_major==3?0x51:0x58;
    cds=(U8 far *)MK_FP(get16(lol+0x18), get16(lol+0x16)+drive_number*cds_size);
    if (get16(cds+0x43)&0xc000) { line("Drive letter is already in use."); return 1; }
    drive_cds=cds;
    for (i=0;i<cds_size;++i) saved_cds[i]=cds[i];
    line(rw_skip_fat_check?
        "Initializing SD card; full mount FAT comparison is SKIPPED.":
        "Initializing SD card and checking filesystem; FAT comparison may take time.");
    rw_feedback(console);
    rw_recover=(U8)have_recover;
    mounted=media_mount();
    rw_feedback(0);
    text("Mount timing: SD "); number(mount_sd_ticks,10,0);
    text(", filesystem "); number(mount_fs_ticks,10,0);
    line(" BIOS ticks (about 18.2 ticks/second).");
    /* Bound Turbo C's startup allocation with _heaplen/_stklen above.
     * The resident callbacks use their own static stack and no heap. */
    segread(&s);
    /* Keep all linked code/data and the private callback stack; release the
     * startup stack/heap beyond the linker-checked _BSSEND marker. keep()
     * restores CRT interrupt vectors before DOS terminates this process. */
    paragraphs=(U16)(s.ds-_psp+(((U16)&resident_end+15U)>>4));
    resident_bytes=paragraphs*16;
    text("OTTERSD: "); letter(drive_number);
    text(sd_write_enabled?(sd_verify_writes?": verified read/write, port ":
        ": read/write WITHOUT readback, port "):": read-only, port ");
    number(sd_port,16,3); text(", resident "); number(paragraphs*16,10,0); line(" bytes.");
    if (rw_skip_fat_check)
        line("WARNING: /SKIPFATCHECK postpones detection of existing FAT mismatches. Commit checks remain.");
    if (sd_write_enabled && !sd_verify_writes)
        line("WARNING: /NOVERIFY can miss silent corruption. CRC/status checks remain.");
    if (mounted) {
        text("Drive offline (DOS error "); number(mounted,10,0);
        line(mounted==E_INVALID?
            "). Filesystem validation failed; see diagnostics below.":
            "). Insert a card and run OTTERSD /MOUNT.");
        sd_report(&sd_diag);
        mount_report(&mount_diag);
    }
    else {
        text(volume.fat_bits==16?"Card mounted: FAT16, ":"Card mounted: FAT32, ");
        number((U32)volume.spc*512UL,10,0); line(" bytes per physical cluster.");
        line("Run OTTERSD /UNMOUNT before removing it or running OTTERNAV.");
        if (have_recover) recover_report(rw_recover==2);
    }
    /* A TSR must release its inherited standard handles, especially redirected
     * output. Direct writes have no C buffers to flush. */
    for (i=0;i<5;++i) { r.x.ax=0x3e00; r.x.bx=i; int86(0x21,&r,&r); }
    env=get16((U8 far *)MK_FP(_psp,0x2c));
    if (env) { r.h.ah=0x49; s.es=env; int86x(0x21,&r,&r,&s); }
    /* Fill before installing the bridge. The private query scans untouched
     * A5 bytes for observed stack use; IRQ use is included, not predicted. */
    i_fill(resident_stack,0xa5,sizeof(resident_stack));
    previous=getvect(0x2f); bridge_init(previous);
    unload_state[0]=_psp;
    unload_state[1]=FP_OFF(redirect_entry); unload_state[2]=FP_SEG(redirect_entry);
    unload_state[3]=FP_OFF(previous); unload_state[4]=FP_SEG(previous);
    /* DOS updates the CDS path after our change-directory validation. */
    cds[0]='A'+drive_number; cds[1]=':'; cds[2]='\\'; cds[3]=0;
    put16(cds+0x43,0xc080); put32(cds+0x45,0);
    put32(cds+0x49,0xffffffffUL); put16(cds+0x4d,0);
    put16(cds+0x4f,2);
    if (dos_major>=4) { cds[0x51]=4; put32(cds+0x52,0); put16(cds+0x56,0); }
    setvect(0x2f,(void interrupt far (*)(void))redirect_entry);
    keep(0,paragraphs);
    return 0;
}
