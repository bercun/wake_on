@echo off
setlocal

rem Ejecuta este archivo desde la carpeta donde esta guardado el .bat.
cd /d "%~dp0"

set "VENV_DIR=%~dp0.venv"
set "REQ_FILE=%~dp0requirements.txt"

rem Verifica si existe el entorno virtual; si no existe, lo crea e instala dependencias.
if not exist "%VENV_DIR%\Scripts\activate.bat" (
	echo No se encontro el entorno virtual. Creando .venv...
	call :find_python
	if errorlevel 1 (
		echo No se encontro una instalacion valida de Python.
		goto :error_exit
	)

	%PYTHON_CMD% -m venv "%VENV_DIR%"
	if errorlevel 1 (
		echo Error al crear el entorno virtual.
		goto :error_exit
	)

	if exist "%REQ_FILE%" (
		echo Instalando dependencias desde requirements.txt...
		"%VENV_DIR%\Scripts\python.exe" -m pip install -r "%REQ_FILE%"
		if errorlevel 1 (
			echo Error al instalar las dependencias.
			goto :error_exit
		)
	)
)

rem Activa el entorno virtual y ejecuta wakup.py.
call "%VENV_DIR%\Scripts\activate.bat"
if errorlevel 1 (
	echo Error al activar el entorno virtual.
	goto :error_exit
)

python "%~dp0wakup.py"
if errorlevel 1 (
	echo.
	echo Se produjo un error al ejecutar wakup.py.
)

pause
endlocal
exit /b 0

:find_python
python --version >nul 2>&1
if %errorlevel% equ 0 (
	set "PYTHON_CMD=python"
	exit /b 0
)

py -3 --version >nul 2>&1
if %errorlevel% equ 0 (
	set "PYTHON_CMD=py -3"
	exit /b 0
)

if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
	"%LOCALAPPDATA%\Python\bin\python.exe" --version >nul 2>&1
	if %errorlevel% equ 0 (
		set "PYTHON_CMD="%LOCALAPPDATA%\Python\bin\python.exe""
		exit /b 0
	)
)

exit /b 1

:error_exit
pause
endlocal
exit /b 1
