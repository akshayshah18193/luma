@echo off
setlocal
if not defined VCToolsInstallDir call "%ProgramFiles(x86)%\Microsoft Visual Studio\2019\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not exist build mkdir build
cl /nologo /O2 /MT /LD equalizer.c /Fo:build\equalizer.obj /link /NOENTRY /NODEFAULTLIB /OUT:luma_eq.dll /IMPLIB:build\equalizer.lib

