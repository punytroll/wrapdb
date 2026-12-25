@echo off
rem Report the last NASM 2.15 release so OpenSSL omits AVX-IFMA.
if not "%~1"=="-v" exit /b 1
if not "%~2"=="" exit /b 1
echo NASM version 2.15.05
