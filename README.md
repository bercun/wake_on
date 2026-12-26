# Wake-on-LAN (Python + GUI)

Herramienta en Python para encender equipos de la red local mediante **Wake-on-LAN (Magic Packet)**, con interfaz gráfica en `tkinter`, gestión de perfiles locales, selección automática de interfaz de red y escáner ARP.

## Características

- **Interfaz gráfica (`wakup.py`)**:
  - Parámetros configurables con valores por defecto (`MAC`, `Broadcast IP`, `Puerto UDP`, `IP para Ping`, `Espera Ping (s)` e `Interfaz origen`).
  - Botón dedicado **Encender OpenMediaVault**: usa el perfil `openmediavault` (o los valores por defecto con espera de `15s`), envía el Magic Packet y verifica por `ping` si el equipo encendió.
  - Botón **Enviar Wake-on-LAN** para usar cualquier configuración manual o perfil seleccionado.
  - **Mensajes de estado en tiempo real**: confirma si el paquete se envió correctamente, muestra la cuenta regresiva antes del `ping` e informa si el equipo respondió o no.
  - **Perfiles guardados (`profiles.json`)**: guarda, carga y elimina equipos localmente (ignorado por Git en `.gitignore`).
  - **Selección de interfaz origen + broadcast de subred**: evita que Windows envíe el broadcast por adaptadores virtuales (como VMware/Hyper-V) en lugar de la red LAN real.
  - **Escáner ARP (`arp -a`) y barrido `/24`**: lista dispositivos en caché ARP y permite hacer un barrido rápido de ping `/24` para poblar la tabla y rellenar `MAC` e `IP` con un clic.
- **Modo consola opcional**: `python wakup.py --cli`.

## Requisitos

- Python 3 (probado con Python 3.14.2).
- No requiere librerías externas: utiliza únicamente módulos de la biblioteca estándar de Python (`tkinter`, `socket`, `subprocess`, `ipaddress`, `concurrent.futures`, `json`, `re`, `threading`, `time`).
- El archivo [requirements.txt](requirements.txt) se mantiene documentado para compatibilidad con `pip install -r requirements.txt`.

## Uso rápido en Windows

Ejecuta [wakup.bat](wakup.bat) (doble clic o desde terminal):

1. Comprueba si existe el entorno virtual `.venv`.
2. Si no existe, lo crea automáticamente e instala `requirements.txt`.
3. Activa `.venv` y ejecuta `wakup.py`.

## Archivos principales

- `wakup.py`: aplicación principal (GUI y modo `--cli`).
- `wakup.bat`: lanzador automático con creación y activación de `.venv`.
- `requirements.txt`: dependencias del proyecto (solo biblioteca estándar).
- `.gitignore`: excluye `.venv/`, `__pycache__/`, `*.pyc` y `profiles.json`.
