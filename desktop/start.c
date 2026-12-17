#define UNICODE
#include <windows.h>
#include <wchar.h>
static wchar_t root[32768],py[32768],cmd[32768];
int WINAPI wWinMain(HINSTANCE a,HINSTANCE b,PWSTR c,int d){
 DWORD n=GetModuleFileNameW(NULL,root,32768);
 if(!n || n>32000) return 1;
 wchar_t *end=wcsrchr(root,L'\\');
 if(!end) return 1;
 *end=0;
 wcscpy(py,root);
 wcscat(py,L"\\runtime\\pythonw.exe");
 wcscpy(cmd,L"\""); wcscat(cmd,py); wcscat(cmd,L"\" -I -B \"");
 wcscat(cmd,root);
 wcscat(cmd,L"\\launcher\\start.py\"");
 STARTUPINFOW si={sizeof(si)};
 PROCESS_INFORMATION pi={0};
 if(!CreateProcessW(py,cmd,NULL,NULL,FALSE,0,NULL,root,&si,&pi)){
 MessageBoxW(NULL,L"Extract the entire ZIP before opening Herps Launcher. The bundled Python runtime could not start.",L"Herps Launcher",MB_ICONERROR);return 1;}
 CloseHandle(pi.hThread);
 WaitForSingleObject(pi.hProcess,INFINITE);
 DWORD code=1; GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);
 if(code && code!=1) MessageBoxW(NULL,L"Launcher stopped unexpectedly. Check the runtime folder and startup log.",L"Herps Launcher",MB_ICONERROR);
 return (int)code;
}
