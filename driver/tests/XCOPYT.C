/* Private genuine-DOS XCOPY timing probe. Not part of the hardware kit.
 * No SD port access: the child uses DOS file APIs through the resident driver.
 * Capture before unmount so its complete FAT audit is timed separately. */
#include "RWSD.H"
#include <dos.h>
#include <dir.h>
#include <errno.h>
#include <process.h>
#include <stdio.h>
#include <string.h>
static U32 ticks(void) {
    volatile U16 far *p=(volatile U16 far *)MK_FP(0x40,0x6c);
    U16 lo,hi;
    do { hi=p[1]; lo=p[0]; } while (hi!=p[1]);
    return ((U32)hi<<16)|lo;
}
static int query(U16 number,void *out,U16 size) {
    union REGS r; struct SREGS s;
    memset(&r,0,sizeof(r)); segread(&s); s.es=s.ds;
    r.x.ax=0xd74f; r.x.bx=0x4f54; r.x.dx=0x524f; r.x.si=number;
    r.x.cx=size; r.x.di=(U16)out; int86x(0x2f,&r,&r,&s);
    return r.x.cflag || r.x.cx!=size;
}
/* Compare saved searches against a native hard disk using the same tree.
 * Leave a wildcard search unfinished after every hit in the outer walk. */
static int walk(char drive) {
    char spec[]="C:\\TREE\\NEST\\*.DAT", probe[]="C:\\TREE\\*.BIN";
    struct ffblk outer,inner,saved;
    char expected[13];
    unsigned i;
    spec[0]=probe[0]=drive;
    if (findfirst(spec,&outer,0)) return 1;
    saved=outer;
    for (i=0;i<54;++i) {
        sprintf(expected,"F%02u.DAT",i);
        if (strcmp(outer.ff_name,expected) || findfirst(probe,&inner,0)) return 1;
        if (i<53 && findnext(&outer)) return 1;
    }
    if (!findnext(&outer) || _doserrno!=18) return 1;
    if (findnext(&saved) || strcmp(saved.ff_name,"F01.DAT")) return 1;
    printf("%c: 54 files and saved position verified\n",drive);
    return 0;
}
/* WARM exits with 32 unfinished searches. CHECK runs in a new process.
 * Compare what a DOS program sees, including premature DOS error 18. */
static int pressure(char drive,int warm) {
    char spec[48],expected[13];
    struct ffblk outer,inner;
    unsigned i;
    if (warm) {
        sprintf(spec,"%c:\\SRC\\*.*",drive);
        if (findfirst(spec,&inner,55)) return 1;
    }
    sprintf(spec,"%c:\\SRC\\BATCH\\%s",drive,warm?"*.*":"*.DAT");
    if (findfirst(spec,&outer,55)) return 1;
    if (warm) {
        for (i=0;i<30;++i) {
            sprintf(spec,"%c:\\D%03u\\*.*",drive,i);
            if (findfirst(spec,&inner,55)) return 1;
        }
        printf("%c: 32 unfinished searches\n",drive);
        return 0;
    }
    for (i=1;i<=54;++i) {
        sprintf(expected,"N%02u.DAT",i);
        if (strcmp(outer.ff_name,expected)) return 1;
        sprintf(spec,"%c:\\SRC\\BATCH\\%c\\*.*",drive,(i&1)?'A':'B');
        if (findfirst(spec,&inner,55)) return 1;
        if (i<54 && findnext(&outer)) {
            printf("%c: premature end after %u/54, DOS=%u\n",drive,i,_doserrno);
            return 1;
        }
    }
    if (!findnext(&outer) || _doserrno!=18) return 1;
    printf("%c: 54/54, DOS=18\n",drive);
    return 0;
}
int main(int argc,char **argv) {
    SdDiagnostic before,after;
    DriverInfo info;
    U32 start,end,elapsed;
    int code;
    if (argc==1) return walk('C') || walk('S');
    if (argc==2 && (!strcmp(argv[1],"WARM") || !strcmp(argv[1],"CHECK"))) {
        int warm=!strcmp(argv[1],"WARM");
        return pressure('C',warm) || pressure('S',warm);
    }
    if (argc<3 || query(8,&info,sizeof(info)) ||
        query(4,&before,sizeof(before))) {
        puts("XCOPY PROBE FAIL: arguments or resident query unavailable"); return 2;
    }
    printf("XCOPY START: driver=%u flags=%u resident=%u readback=%s\n",
        info.version,info.flags,info.resident,(info.flags&8)?"OFF":"ON");
    fflush(stdout); argv[0]="XCOPY"; start=ticks();
    code=spawnv(P_WAIT,"A:\\XCOPY.EXE",argv); end=ticks();
    elapsed=end>=start?end-start:1573040UL-start+end;
    if (query(4,&after,sizeof(after))) { puts("XCOPY PROBE FAIL: final query"); return 2; }
    printf("XCOPY RESULT: exit=%d ticks=%lu completed=%lu transmissions=%lu retries=%lu error=%u poison=%u\n",
        code,elapsed,after.verified-before.verified,after.transmissions-before.transmissions,
        after.retries-before.retries,after.error,after.poisoned);
    return code>=0 && code<=255?code:2;
}
