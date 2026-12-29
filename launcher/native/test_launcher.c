/* Linux-only harness: exercise native discovery and command line using mocked
 * Win32 API functions with Microsoft x64 calling conventions. No real process
 * creation occurs. This complements PE structural checks, not Windows tests. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <setjmp.h>
#include <string.h>
typedef uint16_t W;
typedef uint32_t D;
typedef void *P;
#define MS __attribute__((ms_abi))
extern volatile unsigned char import_area[4096];
extern void MS entry(void);
static jmp_buf escape;
static int scenario, code, launches, messages;
static int equals(const W*a,const W*b){while(*a&&*a==*b){a++;b++;}return *a==*b;}
static D setstr(W*d,const W*s){D n=0;while(s[n]){d[n]=s[n];n++;}d[n]=0;return n;}
static void require(int ok,const char*what){if(!ok){fprintf(stderr,"FAIL: %s (scenario %d)\n",what,scenario);exit(1);}}
static D MS module(P module,W*out,D cap){(void)module;(void)cap;return setstr(out,L"C:\\Test Folder\\Jul-Transcripts.exe");}
static D MS attrs(const W*path){
 if(equals(path,L"C:\\Test Folder\\Jul-Transcripts.pyw"))return scenario==4?0xffffffff:0x20;
 if(equals(path,L"C:\\Test Folder\\.venv\\Scripts\\pythonw.exe"))return scenario==1?0x20:0xffffffff;
 if(equals(path,L"C:\\Test Folder\\.venv\\Scripts\\python.exe"))return scenario==2?0x20:0xffffffff;
 if(equals(path,L"C:\\Windows\\pyw.exe"))return 0x20;
 return 0xffffffff;
}
static D MS search(const W*p,const W*name,const W*ext,D n,W*out,W**part){
 (void)p;(void)ext;(void)n;(void)part;
 if(scenario==3 && equals(name,L"pythonw.exe"))return setstr(out,L"C:\\Users\\Me\\AppData\\Local\\Microsoft\\WindowsApps\\pythonw.exe");
 if(scenario==3 && equals(name,L"pyw.exe"))return setstr(out,L"C:\\Windows\\pyw.exe");
 return 0;
}
static int MS create(const W*exe,W*command,P a,P b,int inherit,D flags,P env,const W*cwd,P start,P info){
 (void)a;(void)b;(void)inherit;(void)env;(void)start;
 launches++; require(flags==0x08000000,"CREATE_NO_WINDOW");
 require(equals(cwd,L"C:\\Test Folder\\"),"working directory");
 if(scenario==1){
  require(equals(exe,L"C:\\Test Folder\\.venv\\Scripts\\pythonw.exe"),"local pythonw preferred");
  require(equals(command,L"\"C:\\Test Folder\\.venv\\Scripts\\pythonw.exe\" \"C:\\Test Folder\\Jul-Transcripts.pyw\""),"quoted paths");
 }else if(scenario==2){
  require(equals(exe,L"C:\\Test Folder\\.venv\\Scripts\\python.exe"),"local python fallback");
 }else if(scenario==3){
  require(equals(exe,L"C:\\Windows\\pyw.exe"),"pyw fallback");
  require(equals(command,L"\"C:\\Windows\\pyw.exe\" -3 \"C:\\Test Folder\\Jul-Transcripts.pyw\""),"pyw args");
 }else require(0,"unexpected launch");
 ((P*)info)[0]=(P)1;((P*)info)[1]=(P)2;return 1;
}
static int MS closeh(P p){require(p==(P)1||p==(P)2,"process handle");return 1;}
static void MS end(D result){code=(int)result;longjmp(escape,1);}
static int MS box(P p,const W*text,const W*title,D type){(void)p;(void)text;(void)title;(void)type;messages++;return 1;}
int main(void){
 volatile uintptr_t*slots=(volatile uintptr_t*)import_area;
 slots[0]=(uintptr_t)module;slots[1]=(uintptr_t)attrs;slots[2]=(uintptr_t)search;slots[3]=(uintptr_t)create;
 slots[4]=(uintptr_t)closeh;slots[5]=(uintptr_t)end;slots[7]=(uintptr_t)box;
 for(scenario=1;scenario<=5;scenario++){
  launches=messages=0;code=-1;
  if(setjmp(escape)==0)entry();
  require(code==(scenario<=3?0:1),"exit status");
  require(launches==(scenario<=3?1:0),"launch count");
  require(messages==(scenario<=3?0:1),"message count");
 }
 puts("Native launcher mock tests passed: 5 scenarios.");
 return 0;
}
