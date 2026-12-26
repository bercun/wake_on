# Wake-on-LAN en Python: guia educativa

Este proyecto envia un paquete Wake-on-LAN (WoL) para encender remotamente el equipo cuya direccion MAC es `90-e6-ba-22-ad-a5`.

El programa usa solamente la biblioteca estandar de Python, por lo que no es necesario instalar paquetes adicionales.

## 1. Que es Wake-on-LAN

Wake-on-LAN permite pedirle a un equipo apagado o suspendido que se encienda enviandole un paquete especial por la red.

El equipo destino debe cumplir estas condiciones:

- Tener Wake-on-LAN habilitado en la BIOS/UEFI.
- Tener activada la opcion correspondiente en el sistema operativo.
- Permanecer conectado a la corriente.
- Normalmente, estar conectado mediante cable Ethernet.
- Compartir red local con el equipo que ejecuta este script.

## 2. Estructura del proyecto

- `wakup.py`: programa Python que construye y envia el paquete.
- `README_EDUCATIVO.md`: esta explicacion.

## 3. Como funciona `wakup.py`

### Constantes de configuracion

```python
MAC_ADDRESS = "90-e6-ba-22-ad-a5"
BROADCAST_ADDRESS = "255.255.255.255"
PORT = 9
```

- `MAC_ADDRESS` identifica la tarjeta de red del equipo que queremos encender.
- `BROADCAST_ADDRESS` hace que el paquete llegue a todos los equipos de la red local.
- `PORT` es el puerto UDP utilizado habitualmente por Wake-on-LAN.

La MAC puede escribirse con guiones, dos puntos o sin separadores. El programa elimina los separadores antes de usarla.

### Validacion y conversion de la MAC

La funcion `build_magic_packet` recibe la MAC como texto:

```python
normalized_mac = re.sub(r"[^0-9A-Fa-f]", "", mac_address)
```

Esta expresion regular conserva solo los caracteres hexadecimales. Por ejemplo:

```text
90-e6-ba-22-ad-a5 -> 90e6ba22ada5
```

Despues se comprueba que existan exactamente 12 caracteres hexadecimales. Son 12 caracteres porque una direccion MAC tiene 6 bytes y cada byte se representa con 2 caracteres hexadecimales.

Finalmente, `bytes.fromhex` convierte el texto en bytes:

```python
mac_bytes = bytes.fromhex(normalized_mac)
```

### Construccion del magic packet

El formato basico de Wake-on-LAN es:

```text
FF FF FF FF FF FF
MAC MAC MAC MAC MAC MAC MAC MAC
MAC MAC MAC MAC MAC MAC MAC MAC
```

En Python se expresa asi:

```python
return b"\xff" * 6 + mac_bytes * 16
```

El resultado tiene 102 bytes:

- 6 bytes con valor `FF`.
- 6 bytes de la MAC repetidos 16 veces: `6 x 16 = 96`.
- Total: `6 + 96 = 102` bytes.

### Creacion del socket UDP

La funcion `wake_on_lan` crea un socket de red:

```python
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
```

- `AF_INET` indica que se usa IPv4.
- `SOCK_DGRAM` indica que se usa UDP.
- `with` cierra el socket automaticamente al terminar.

Para permitir el envio a broadcast se activa esta opcion:

```python
sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
```

Finalmente se envia el paquete:

```python
sock.sendto(magic_packet, (BROADCAST_ADDRESS, PORT))
```

### Espera y comprobacion con ping

Despues de enviar el paquete, `wait_and_check_ping` espera 30 segundos para dar tiempo al equipo a arrancar:

```python
time.sleep(wait_seconds)
```

Luego ejecuta un ping mediante `subprocess.run`. El comando se adapta al sistema operativo:

- En Windows: `ping -n 1 -w 1000 192.168.1.222`.
- En Linux y macOS: `ping -c 1 -W 1 192.168.1.222`.

Si el comando termina con codigo `0`, la funcion devuelve `True` y el programa informa que la PC responde. Si no, devuelve `False`.

La respuesta positiva confirma que el equipo es accesible por red. Una respuesta negativa no demuestra por si sola que este apagado: el firewall puede bloquear ICMP aunque el equipo este encendido.

## 4. Como ejecutarlo

Desde la carpeta del proyecto:

```powershell
python wakup.py
```

Si todo funciona, se mostrara:

```text
Paquete Wake-on-LAN enviado a 90-e6-ba-22-ad-a5.
```

Despues de 30 segundos, el programa intenta comprobar `192.168.1.222` y muestra si respondio al ping. El mensaje de envio confirma que Python envio el paquete, pero no garantiza que el equipo destino se haya encendido. El router, la configuracion de la tarjeta, la BIOS/UEFI y el firewall tambien influyen.

## 5. Prueba sin enviar nada

Para comprobar solamente la construccion del paquete se puede ejecutar:

```powershell
python -c "import wakup; p=wakup.build_magic_packet(wakup.MAC_ADDRESS); print(len(p), p.hex())"
```

El primer valor debe ser `102`.

## 6. Mejoras posibles

### 6.1. Recibir la MAC por argumentos

En lugar de editar el archivo cada vez, se puede usar `argparse`:

```powershell
python wakup.py 90-e6-ba-22-ad-a5
```

Esto permite reutilizar el programa con varios equipos.

### 6.2. Permitir una direccion broadcast configurable

Algunas redes no utilizan `255.255.255.255`. Una mejora seria aceptar una direccion como `192.168.1.255` mediante un argumento o una variable de configuracion.

Esto puede ser necesario cuando el router bloquea el broadcast global.

### 6.3. Enviar varias veces

Algunos equipos responden mejor si reciben el magic packet varias veces con una pequena pausa entre envios. Se puede agregar un numero de intentos y usar `time.sleep` entre ellos.

### 6.4. Manejar errores de red

El programa puede capturar excepciones como `OSError` y mostrar un mensaje mas claro si el sistema no permite abrir el socket o enviar el paquete.

### 6.5. Registrar los envios

Se puede utilizar el modulo `logging` para guardar la hora, la MAC y el resultado de cada intento en un archivo de registro.

### 6.6. Crear una interfaz de usuario

Para uso frecuente se podria agregar una interfaz grafica con Tkinter o una pequena interfaz web local. La funcion `wake_on_lan` ya esta separada, por lo que podria reutilizarse desde esa interfaz.

### 6.7. Agregar pruebas automaticas

Conviene probar al menos:

- Una MAC con guiones.
- Una MAC con dos puntos.
- Una MAC sin separadores.
- Una MAC demasiado corta o con caracteres invalidos.
- El tamano de 102 bytes del paquete.
- Los seis primeros bytes con valor `FF`.

## 7. Limitaciones importantes

Este script envia el paquete en la red local. Despertar un equipo desde Internet requiere configuracion adicional del router, como reenvio de puertos, una VPN o un servicio intermedio. Exponer directamente UDP en Internet puede tener riesgos de seguridad y no es la primera opcion recomendada.

Ademas, algunos adaptadores Wi-Fi, portatiles y configuraciones de ahorro de energia no admiten Wake-on-LAN cuando el equipo esta completamente apagado.
