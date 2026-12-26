@echo off
setlocal

rem Ejecuta este archivo desde la carpeta donde esta guardado el .bat.
cd /d "%~dp0"

rem Usa python si esta disponible en el PATH; si no, prueba el lanzador py de Windows.
where python >nul 2>&1
if %errorlevel% equ 0 (
	python "%~dp0wakup.py"
) else (
	py -3 "%~dp0wakup.py"
)

if not %errorlevel% equ 0 (
	echo.
	echo Se produjo un error al ejecutar wakup.py.
)

pause
endlocal
