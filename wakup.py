"""Envia un paquete Wake-on-LAN a un equipo de la red local."""

import re
import socket
import subprocess
import sys
import time


MAC_ADDRESS = "90-e6-ba-22-ad-a5"
BROADCAST_ADDRESS = "255.255.255.255"  # Direccion que representa a todos los equipos de la red local.
PORT = 9  # Puerto UDP habitual para Wake-on-LAN.
PING_ADDRESS = "192.168.1.222"  # IP del equipo que queremos comprobar.
WAIT_SECONDS = 30  # Tiempo que damos al equipo para iniciar sus servicios de red.


def build_magic_packet(mac_address: str) -> bytes:
	"""Construye el paquete magico de Wake-on-LAN para una direccion MAC."""
	# Quitamos guiones, dos puntos y cualquier otro separador de la MAC.
	normalized_mac = re.sub(r"[^0-9A-Fa-f]", "", mac_address)
	# Una MAC valida contiene exactamente 12 digitos hexadecimales, es decir, 6 bytes.
	if len(normalized_mac) != 12 or re.fullmatch(r"[0-9A-Fa-f]{12}", normalized_mac) is None:
		raise ValueError(f"Direccion MAC no valida: {mac_address}")

	mac_bytes = bytes.fromhex(normalized_mac)  # Convertimos el texto hexadecimal en bytes.
	# El formato exige 6 bytes FF seguidos de la MAC repetida 16 veces.
	return b"\xff" * 6 + mac_bytes * 16


def wake_on_lan(mac_address: str) -> None:
	"""Envia el paquete Wake-on-LAN por broadcast UDP."""
	magic_packet = build_magic_packet(mac_address)  # Preparamos los 102 bytes del paquete.

	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
		# Permitimos que este socket UDP envie datos a una direccion broadcast.
		sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
		# Enviamos el paquete a todos los equipos; solo el equipo con esa MAC lo procesa.
		sock.sendto(magic_packet, (BROADCAST_ADDRESS, PORT))


def wait_and_check_ping(ip_address: str, wait_seconds: int = WAIT_SECONDS) -> bool:
	"""Espera y comprueba si una IP responde a un ping."""
	print(f"Esperando {wait_seconds} segundos antes de comprobar {ip_address}...")
	time.sleep(wait_seconds)  # Damos tiempo a que el equipo termine de arrancar.

	# Windows usa -n para indicar el numero de pings; Unix usa -c.
	if sys.platform == "win32":
		ping_command = ["ping", "-n", "1", "-w", "1000", ip_address]
	else:
		ping_command = ["ping", "-c", "1", "-W", "1", ip_address]

	try:
		result = subprocess.run(
			ping_command,
			stdout=subprocess.PIPE,
			stderr=subprocess.PIPE,
			text=True,
			check=False,
			timeout=5,
		)
		return result.returncode == 0  # Codigo 0 significa que se recibio una respuesta.
	except (FileNotFoundError, subprocess.TimeoutExpired):
		return False  # No se encontro ping o la comprobacion tardo demasiado.


if __name__ == "__main__":
	# Este bloque solo se ejecuta al lanzar directamente: python wakup.py.
	wake_on_lan(MAC_ADDRESS)
	print(f"Paquete Wake-on-LAN enviado a {MAC_ADDRESS}.")
	if wait_and_check_ping(PING_ADDRESS):
		print(f"La PC {PING_ADDRESS} responde al ping y parece estar encendida.")
	else:
		print(f"La PC {PING_ADDRESS} no respondio al ping.")
		print("Puede estar apagada o tener bloqueadas las respuestas ICMP por el firewall.")
