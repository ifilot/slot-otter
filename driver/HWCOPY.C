/* DOS directory and copy regressions, included by HWRT.C. GPL-3.0-or-later.
 * Only operate on known paths inside the new, guarded RWTEMP directory.
 * Keep search records out of the small 8086 stack. */
#define C_SRC "S:\\RWTEMP\\SRC"
#define C_DST "S:\\RWTEMP\\DST"
#define C_OLD "S:\\RWTEMP\\IN"
#define C_NEW "S:\\RWTEMP\\OUT"
#define C_DEPTH 16
#define C_LEAVES 241
#define C_HITS 256
#define C_ATTR 0x37

static struct ffblk cursors[C_HITS];
static char srcpath[68],dstpath[68];
static unsigned copied_files,removed_dirs;
static unsigned long copied_bytes;
static int copy_passed;

static void require_path(int ok,const char *op,const char *path) {
    if(!ok) {
        message("COPY ERROR: %s %s (DOS=%u)\n",op,path,_doserrno);
        check(0,"directory and copy regression");
    }
}
static void make_folder(const char *path) {
    require_path(mkdir(path)==0,"mkdir",path);
}
static void write_new(const char *path,unsigned n) {
    int h=open(path,O_WRONLY|O_CREAT|O_EXCL|O_BINARY,S_IREAD|S_IWRITE);
    require_path(h>=0,"create",path);
    if(n) require_path(write(h,buffer,n)==n,"write",path);
    require_path(!close(h),"close",path);
}
static void read_exact(const char *path,unsigned n) {
    unsigned char extra;
    int h=open(path,O_RDONLY|O_BINARY);
    require_path(h>=0,"open",path);
    require_path(read(h,buffer,n)==n && read(h,&extra,1)==0,"length/EOF",path);
    require_path(!close(h),"close",path);
}
/* Every scan has a known manifest. Even if DOS hides a read failure
 * behind error 18, a missing entry fails before we can accept the end. */
static void expect_hit(struct ffblk *f,const char *name,int dir) {
    if(findnext(f) || strcmp(f->ff_name,name) || !!(f->ff_attrib&FA_DIREC)!=dir) {
        message("COPY ERROR: expected %s after search in %s\n",name,srcpath);
        check(0,"next entry name and type");
    }
}
static void begin_walk(struct ffblk *f,const char *path) {
    char spec[72];
    sprintf(spec,"%s\\*.*",path);
    require_path(!findfirst(spec,f,C_ATTR) && !strcmp(f->ff_name,"."),"find first",path);
    expect_hit(f,"..",1);
}
static void end_walk(struct ffblk *f,const char *path) {
    struct DOSERROR detail;
    int code;
    require_path(findnext(f)!=0,"extra entry in",path);
    code=dosexterr(&detail);
    require_path(_doserrno==18 && (!code || code==18),"end of listing",path);
}
static void branch(char *path,unsigned depth) {
    strcpy(path,C_OLD);
    while(depth--) strcat(path,"\\A");
}
static void leaf_path(char *path,unsigned index) {
    branch(path,C_DEPTH);
    sprintf(path+strlen(path),"\\D%03u",index);
}
/* Called by a separate instance. It exits without exhausting any search. */
static int abandon_searches(void) {
    unsigned i;
    char spec[72];
    struct ffblk f;
    harderr(critical);
    for(i=0;i<32;++i) {
        leaf_path(spec,i);
        strcat(spec,"\\*.*");
        if(findfirst(spec,&f,C_ATTR) || strcmp(f.ff_name,".")) return 1;
    }
    return critical_count!=0;
}
static void search_pressure(void) {
    unsigned i,k;
    char path[68],name[13];
    hardware_phase("256 simultaneous directory searches");
    for(i=0;i<=C_DEPTH;++i) {
        branch(path,i);
        make_folder(path);
    }
    for(i=0;i<C_LEAVES;++i) {
        leaf_path(path,i);
        make_folder(path);
        sprintf(path+strlen(path),"\\I%03u.TMP",i);
        write_new(path,0);
        if(!((i+1)%32)) message("PROGRESS: prepared %u/%u leaf directories\n",i+1,C_LEAVES);
    }
    memcpy(buffer,"last file",9);
    write_new(C_OLD "\\TAIL.DAT",9);
    /* 241 leaves and the first 15 ancestors. Each ffblk survives 255
     * other starts. Resume in a permutation, independently of FAT order. */
    for(i=0;i<C_HITS;++i) {
        if(i<C_LEAVES) leaf_path(srcpath,i);
        else branch(srcpath,i-C_LEAVES+1);
        begin_walk(&cursors[i],srcpath);
    }
    for(i=0;i<C_HITS;++i) {
        k=(i*73U)%C_HITS;
        if(k<C_LEAVES) {
            leaf_path(srcpath,k);
            sprintf(name,"I%03u.TMP",k);
            expect_hit(&cursors[k],name,0);
            end_walk(&cursors[k],srcpath);
            strcat(srcpath,"\\"); strcat(srcpath,name);
            require_path(!unlink(srcpath),"remove marker",srcpath);
        } else {
            branch(srcpath,k-C_LEAVES+1);
            expect_hit(&cursors[k],"A",1);
            end_walk(&cursors[k],srcpath);
        }
        if(!((i+1)%64)) message("PROGRESS: resumed %u/256 searches\n",i+1);
    }
    check(1,"256 independent saved searches resumed and exhausted");
}

/* Same file names, disk order and payloads as tests/search_fixture.py.
 * The copy reads each actual source file. Verification independently
 * reconstructs the expected bytes, catching even identical bad copies. */
#define SEED_TREE 0
#define COPY_TREE 1
#define VERIFY_TREE 2
static void batch_file(unsigned action,unsigned id,const char *text) {
    unsigned i,n=id?id*19+1:strlen(text);
    if(action==SEED_TREE) {
        if(id) memset(buffer,id,n);
        else memcpy(buffer,text,n);
        write_new(srcpath,n);
    } else {
        read_exact(srcpath,n);
        for(i=0;i<n;++i)
            if(buffer[i]!=(id?id:(unsigned char)text[i])) {
                message("MISMATCH: %s offset=%u\n",srcpath,i);
                check(0,"copy fixture exact bytes");
            }
        if(action==COPY_TREE) write_new(dstpath,n);
    }
    ++copied_files; copied_bytes+=n;
}
static void batch(unsigned action,unsigned depth) {
    struct ffblk *f=&cursors[depth],abandoned;
    unsigned i,from=strlen(srcpath),to=strlen(dstpath);
    char name[13];
    if(action==SEED_TREE) make_folder(srcpath);
    else begin_walk(f,srcpath);
    if(action==COPY_TREE) make_folder(dstpath);
    if(!depth) {
        for(i=0;i<2;++i) {
            name[0]='A'+i; name[1]=0;
            if(action!=SEED_TREE) expect_hit(f,name,1);
            sprintf(srcpath+from,"\\%s",name);
            sprintf(dstpath+to,"\\%s",name);
            batch(action,1);
            srcpath[from]=dstpath[to]=0;
        }
        for(i=1;i<=54;++i) {
            sprintf(name,"N%02u.DAT",i);
            if(action!=SEED_TREE) expect_hit(f,name,0);
            if(action==COPY_TREE)
                require_path(!findfirst(i&1?C_SRC "\\A\\*.*":C_SRC "\\B\\*.*",
                                        &abandoned,C_ATTR),"interleave search",srcpath);
            sprintf(srcpath+from,"\\%s",name);
            sprintf(dstpath+to,"\\%s",name);
            batch_file(action,i,NULL);
            srcpath[from]=dstpath[to]=0;
        }
    } else {
        if(action!=SEED_TREE) expect_hit(f,"ONE.DAT",0);
        strcpy(srcpath+from,"\\ONE.DAT"); strcpy(dstpath+to,"\\ONE.DAT");
        batch_file(action,0,depth==2?"B/X":srcpath[from-1]=='A'?"A":"B");
        srcpath[from]=dstpath[to]=0;
        if(depth==1 && srcpath[from-1]=='B') {
            if(action!=SEED_TREE) expect_hit(f,"X",1);
            strcpy(srcpath+from,"\\X"); strcpy(dstpath+to,"\\X");
            batch(action,2);
            srcpath[from]=dstpath[to]=0;
        }
    }
    if(action!=SEED_TREE) end_walk(f,srcpath);
}
static void batch_run(unsigned action,const char *root) {
    strcpy(srcpath,root); strcpy(dstpath,C_DST);
    copied_files=0; copied_bytes=0;
    batch(action,0);
    message("TREE: %s files=%u bytes=%lu\n",root,copied_files,copied_bytes);
    check(copied_files==57 && copied_bytes==28274UL,"54 top-level and 3 nested files");
}
static void remove_folder(const char *path) {
    require_path(!rmdir(path),"rmdir",path);
    ++removed_dirs;
}
/* Use copy/delete semantics even on the same drive. A rename would skip
 * the paused parent searches and the 257 removals before TAIL.DAT. */
static void deep_walk(int moving) {
    unsigned depth,i,from,to;
    char name[13];
    struct ffblk *f;
    strcpy(srcpath,moving?C_OLD:C_NEW);
    strcpy(dstpath,C_NEW);
    if(moving) make_folder(dstpath);
    for(depth=0;depth<C_DEPTH;++depth) {
        begin_walk(&cursors[depth],srcpath);
        expect_hit(&cursors[depth],"A",1);
        strcat(srcpath,"\\A"); strcat(dstpath,"\\A");
        if(moving) make_folder(dstpath);
    }
    f=&cursors[C_DEPTH];
    begin_walk(f,srcpath);
    from=strlen(srcpath); to=strlen(dstpath);
    for(i=0;i<C_LEAVES;++i) {
        sprintf(name,"D%03u",i);
        expect_hit(f,name,1);
        sprintf(srcpath+from,"\\%s",name);
        sprintf(dstpath+to,"\\%s",name);
        begin_walk(f+1,srcpath); end_walk(f+1,srcpath);
        if(moving) { make_folder(dstpath); remove_folder(srcpath); }
        srcpath[from]=dstpath[to]=0;
        if(!((i+1)%64)) message("PROGRESS: %s %u/%u leaves\n",moving?"move":"verify",i+1,C_LEAVES);
    }
    while(depth) {
        end_walk(&cursors[depth],srcpath);
        if(moving) remove_folder(srcpath);
        *strrchr(srcpath,'\\')=0; *strrchr(dstpath,'\\')=0;
        --depth;
    }
    if(moving) check(removed_dirs==257,"257 child removals before parent resume");
    expect_hit(cursors,"TAIL.DAT",0);
    require_path(exact(moving?C_OLD "\\TAIL.DAT":C_NEW "\\TAIL.DAT","last file"),
                 "tail contents",srcpath);
    if(moving) {
        read_exact(C_OLD "\\TAIL.DAT",9);
        write_new(C_NEW "\\TAIL.DAT",9);
        require_path(exact(C_NEW "\\TAIL.DAT","last file"),"move readback",dstpath);
        require_path(!unlink(C_OLD "\\TAIL.DAT"),"remove original tail",srcpath);
    }
    end_walk(cursors,srcpath);
    if(moving) remove_folder(srcpath);
    check(access(C_OLD,0)!=0 && _doserrno==2,"move source absent");
    check(1,"16 levels, 241 leaves and final TAIL.DAT");
}
static void copy_test(void) {
    hardware_phase("seed the recursive copy fixture");
    batch_run(SEED_TREE,C_SRC);
    search_pressure();
    check(spawnl(P_WAIT,tester_path,tester_path,"/WARM",NULL)==0,
          "child exited with 32 abandoned wildcard searches");
    hardware_phase("recursive copy with interleaved searches");
    batch_run(COPY_TREE,C_SRC);
    batch_run(VERIFY_TREE,C_DST);
    hardware_phase("deep move across the removal history boundary");
    removed_dirs=0;
    deep_walk(1);
}
static void copy_verify(void) {
    hardware_phase("verify source, destination and moved tree");
    batch_run(VERIFY_TREE,C_SRC);
    batch_run(VERIFY_TREE,C_DST);
    deep_walk(0);
    copy_passed=1;
}
