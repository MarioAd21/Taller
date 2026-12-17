@echo off
cd /d "%~dp0"
title Sistema del taller - no cerrar
python APP.py
if errorlevel 1 pause
