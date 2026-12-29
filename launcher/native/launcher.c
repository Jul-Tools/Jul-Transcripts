/*
 * Jul-Transcripts native Windows GUI launcher.
 * No CRT, shell commands, registry mutations, downloads or elevation.
 * The PE builder fills its reserved import and icon resource sections.
 */
#include <stdint.h>
typedef uint16_t W;
typedef uint32_t D;
typedef int32_t B;
typedef void *P;
typedef struct { D cb; P reserved,desktop,title; D x,y,xsize,ysize,xchars,ychars,fill,flags; uint16_t show,cbReserved; P reserved2,in,out,err; } STARTUP;
typedef struct {P process,thread; D processId,threadId;} PROC;
_Static_assert(sizeof(STARTUP)==104, "STARTUPINFOW ABI");
_Static_assert(sizeof(PROC)==24, "PROCESS_INFORMATION ABI");
typedef D (*GetModuleFileName)(P,W*,D);
typedef D (*GetFileAttributes)(const W*);
typedef D (*SearchPath)(const W*,const W*,const W*,D,W*,W**);
typedef B (*CreateProcess)(const W*,W*,P,P,B,D,P,const W*,STARTUP*,PROC*);
typedef B (*CloseHandle)(P);
typedef void (*ExitProcess)(D);
typedef int (*MessageBox)(P,const W*,const W*,D);
__attribute__((section(".jimp"),used,aligned(8))) volatile unsigned char import_area[4096]={1};
__attribute__((section(".rsrc"),used,aligned(8))) unsigned char resource_area[24576]={1};
#define API(type,index) ((type)(*(volatile uintptr_t*)(import_area+8*(index))))
#define MAXPATH 32768
static W root[MAXPATH], candidate[MAXPATH], script[MAXPATH], cmd[MAXPATH];
static unsigned length(const W*s){unsigned n=0;while(s[n])++n;return n;}
static int append(W*d,const W*s){unsigned n=length(d), i=0;while(s[i]){if(n+1>=MAXPATH)return 0;d[n++]=s[i++];}d[n]=0;return 1;}
static int copy(W*d,const W*s){d[0]=0;return append(d,s);}
static int isfile(const W*s){D a=API(GetFileAttributes,1)(s);return a!=0xffffffffu && !(a&0x10);}
static void zero(void *p,unsigned n){volatile unsigned char*b=p;for(unsigned i=0;i<n;i++)b[i]=0;}
static W lower(W c){return (c>=L'A'&&c<=L'Z')?c+32:c;}
static int windowsapps(const W*s){
  const W*needle=L"\\windowsapps\\";
  for(unsigned i=0;s[i];i++){unsigned j=0;while(s[i+j] && lower(s[i+j])==needle[j]){if(!needle[++j])return 1;}}
  return 0;
}
static int launch(const W*exe,int pyLauncher){
  STARTUP st;PROC p;zero(&st,sizeof st);zero(&p,sizeof p);st.cb=sizeof st;
  cmd[0]=0;
  if(!append(cmd,L"\"")||!append(cmd,exe)||!append(cmd,L"\" ")||
     (pyLauncher&&!append(cmd,L"-3 "))||!append(cmd,L"\"")||
     !append(cmd,script)||!append(cmd,L"\""))return 0;
  B ok=API(CreateProcess,3)(exe,cmd,0,0,0,0x08000000,0,root,&st,&p);
  if(ok){API(CloseHandle,4)(p.process);API(CloseHandle,4)(p.thread);}
  return ok;
}
static int try_local(const W*relative){
  return copy(candidate,root)&&append(candidate,relative)&&isfile(candidate)&&launch(candidate,0);
}
static int try_path(const W*name,int pyLauncher){
  D n=API(SearchPath,2)(0,name,0,MAXPATH,candidate,0);
  if(!n||n>=MAXPATH||windowsapps(candidate)||!isfile(candidate))return 0;
  return launch(candidate,pyLauncher);
}
static void fail(const W*message){API(MessageBox,7)(0,message,L"Jul-Transcripts",0x10);API(ExitProcess,5)(1);}
void entry(void){
  D n=API(GetModuleFileName,0)(0,root,MAXPATH);
  if(!n||n>=MAXPATH){fail(L"Cannot locate application folder.");return;}
  while(n && root[n-1]!=L'\\')n--;
  if(!n){fail(L"Cannot locate application folder.");return;}
  root[n]=0;
  if(!copy(script,root)||!append(script,L"Jul-Transcripts.pyw")||!isfile(script)){
    fail(L"Startup files are missing. Extract the entire Jul-Transcripts ZIP before opening the app.");return;
  }
  if(try_local(L".venv\\Scripts\\pythonw.exe")||
     try_local(L".venv\\Scripts\\python.exe")||
     try_path(L"pythonw.exe",0)||try_path(L"pyw.exe",1)||
     try_path(L"python.exe",0)||try_path(L"py.exe",1)){
    API(ExitProcess,5)(0);return;
  }
  fail(L"No compatible Python interpreter was found. Install Python 3.10 or later with Tkinter and Python on PATH, or open Jul-Transcripts.pyw using an existing installation.");
}
