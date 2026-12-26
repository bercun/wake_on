"""Envia un paquete Wake-on-LAN a un equipo de la red local con interfaz grafica."""

from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk


DEFAULT_MAC_ADDRESS = "90-e6-ba-22-ad-a5"
DEFAULT_BROADCAST_ADDRESS = "255.255.255.255"
DEFAULT_PORT = 9
DEFAULT_PING_ADDRESS = "192.168.1.222"
DEFAULT_WAIT_SECONDS = 30
PROFILES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles.json")

MAC_PATTERN = re.compile(
	r"^(?:[0-9A-Fa-f]{2}([:-])[0-9A-Fa-f]{2}(?:\1[0-9A-Fa-f]{2}){4}|[0-9A-Fa-f]{12})$"
)
ARP_INTERFACE_PATTERN = re.compile(r"(?:Interfaz|Interface):\s*([0-9]+(?:\.[0-9]+){3})")
ARP_ENTRY_PATTERN = re.compile(
	r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})\s+(\S+)"
)


def _get_windows_system_exe(exe_name: str) -> str:
	"""Devuelve la ruta absoluta en System32 para evitar secuestro por PATH."""
	system_root = os.environ.get("SystemRoot", r"C:\Windows")
	candidate = os.path.join(system_root, "System32", exe_name)
	return candidate if os.path.isfile(candidate) else exe_name


def validate_mac_address(mac_address: str) -> str:
	"""Valida y normaliza una direccion MAC a 12 digitos hexadecimales."""
	cleaned = mac_address.strip()
	if not MAC_PATTERN.fullmatch(cleaned):
		raise ValueError(
			f"Direccion MAC no valida: {mac_address}. Usa formato XX-XX-XX-XX-XX-XX, XX:XX:XX:XX:XX:XX o 12 hex."
		)
	return re.sub(r"[:-]", "", cleaned).upper()


def validate_ip_address(ip_text: str, field_name: str = "IP") -> str:
	"""Valida que una cadena sea una direccion IPv4 valida."""
	cleaned = ip_text.strip()
	try:
		addr = ipaddress.ip_address(cleaned)
	except ValueError as exc:
		raise ValueError(f"{field_name} no valida: {ip_text}") from exc
	if addr.version != 4:
		raise ValueError(f"{field_name} debe ser IPv4: {ip_text}")
	return str(addr)


def validate_port(port_value: int | str) -> int:
	"""Valida que el puerto UDP este en el rango 1-65535."""
	try:
		port = int(port_value)
	except (TypeError, ValueError) as exc:
		raise ValueError(f"Puerto no valido: {port_value}") from exc
	if not 1 <= port <= 65535:
		raise ValueError("El puerto debe estar entre 1 y 65535.")
	return port


def validate_wait_seconds(wait_value: int | str) -> int:
	"""Valida que el tiempo de espera sea un entero mayor o igual a 0."""
	try:
		seconds = int(wait_value)
	except (TypeError, ValueError) as exc:
		raise ValueError(f"Tiempo de espera no valido: {wait_value}") from exc
	if seconds < 0:
		raise ValueError("El tiempo de espera no puede ser negativo.")
	return seconds


def compute_subnet_broadcast(ip_text: str, prefix_len: int = 24) -> str:
	"""Calcula la direccion broadcast dirigida de una subred IPv4 (por defecto /24)."""
	valid_ip = validate_ip_address(ip_text, "IP base")
	network = ipaddress.IPv4Network(f"{valid_ip}/{prefix_len}", strict=False)
	return str(network.broadcast_address)


def detect_local_subnet_broadcast() -> str | None:
	"""Intenta detectar el broadcast de la subred local a partir de la IP local."""
	try:
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
			sock.connect(("192.0.2.1", 80))
			local_ip = sock.getsockname()[0]
	except OSError:
		return None

	if sys.platform == "win32":
		ipconfig_exe = _get_windows_system_exe("ipconfig.exe")
		try:
			res = subprocess.run(
				[ipconfig_exe],
				stdout=subprocess.PIPE,
				stderr=subprocess.PIPE,
				text=True,
				encoding="utf-8",
				errors="replace",
				check=False,
				timeout=5,
			)
			lines = res.stdout.splitlines()
			for idx, line in enumerate(lines):
				if local_ip in line:
					for subline in lines[idx : idx + 4]:
						mask_match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", subline)
						if mask_match and subline != line:
							candidate_mask = mask_match.group(1)
							if candidate_mask.startswith("255."):
								net = ipaddress.IPv4Network(f"{local_ip}/{candidate_mask}", strict=False)
								return str(net.broadcast_address)
		except (FileNotFoundError, subprocess.TimeoutExpired, OSError, ValueError):
			pass

	return compute_subnet_broadcast(local_ip, 24)


def load_profiles(file_path: str = PROFILES_FILE) -> list[dict]:
	"""Carga los perfiles guardados desde un archivo JSON local."""
	if not os.path.isfile(file_path):
		return []
	try:
		with open(file_path, "r", encoding="utf-8") as fh:
			data = json.load(fh)
	except (OSError, json.JSONDecodeError):
		return []
	if not isinstance(data, list):
		return []
	valid_profiles: list[dict] = []
	for item in data:
		if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip():
			valid_profiles.append(item)
	return valid_profiles


def save_profiles(profiles: list[dict], file_path: str = PROFILES_FILE) -> None:
	"""Guarda la lista de perfiles en un archivo JSON local."""
	with open(file_path, "w", encoding="utf-8") as fh:
		json.dump(profiles, fh, indent=2, ensure_ascii=False)


def build_magic_packet(mac_address: str) -> bytes:
	"""Construye el paquete magico de Wake-on-LAN (102 bytes) para una MAC."""
	normalized_mac = validate_mac_address(mac_address)
	mac_bytes = bytes.fromhex(normalized_mac)
	return b"\xff" * 6 + mac_bytes * 16


def wake_on_lan(
	mac_address: str,
	broadcast_address: str = DEFAULT_BROADCAST_ADDRESS,
	port: int = DEFAULT_PORT,
	interface_ip: str | None = None,
) -> None:
	"""Envia el paquete Wake-on-LAN por broadcast UDP, opcionalmente ligado a una interfaz."""
	valid_broadcast = validate_ip_address(broadcast_address, "Direccion broadcast")
	valid_port = validate_port(port)
	valid_iface = validate_ip_address(interface_ip, "Interfaz origen") if interface_ip else None
	magic_packet = build_magic_packet(mac_address)

	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
		sock.settimeout(5)
		sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
		if valid_iface:
			sock.bind((valid_iface, 0))
		sock.sendto(magic_packet, (valid_broadcast, valid_port))


def check_ping(ip_address: str) -> bool:
	"""Comprueba si una IPv4 responde a un ping unico."""
	valid_ip = validate_ip_address(ip_address, "IP de ping")

	if sys.platform == "win32":
		ping_exe = _get_windows_system_exe("ping.exe")
		ping_command = [ping_exe, "-n", "1", "-w", "1000", valid_ip]
	else:
		ping_command = ["ping", "-c", "1", "-W", "1", valid_ip]

	try:
		result = subprocess.run(
			ping_command,
			stdout=subprocess.PIPE,
			stderr=subprocess.PIPE,
			text=True,
			check=False,
			timeout=5,
		)
		return result.returncode == 0
	except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
		return False


def wait_and_check_ping(ip_address: str, wait_seconds: int = DEFAULT_WAIT_SECONDS) -> bool:
	"""Espera un tiempo y comprueba si la IP responde a ping."""
	seconds = validate_wait_seconds(wait_seconds)
	print(f"Esperando {seconds} segundos antes de comprobar {ip_address}...")
	time.sleep(seconds)
	return check_ping(ip_address)


def ping_sweep_subnet(base_ip: str, max_workers: int = 64) -> int:
	"""Hace un barrido rapido de ping en la subred /24 de `base_ip` para poblar la tabla ARP."""
	valid_ip = validate_ip_address(base_ip, "IP base para barrido")
	network = ipaddress.IPv4Network(f"{valid_ip}/24", strict=False)
	hosts = [str(host) for host in network.hosts()]

	with ThreadPoolExecutor(max_workers=max_workers) as executor:
		results = list(executor.map(check_ping, hosts))
	return sum(1 for ok in results if ok)


def parse_arp_output(output: str) -> list[dict[str, str]]:
	"""Extrae entradas IPv4/MAC de la salida de `arp -a`."""
	entries: list[dict[str, str]] = []
	current_interface = "-"

	for line in output.splitlines():
		iface_match = ARP_INTERFACE_PATTERN.search(line)
		if iface_match:
			current_interface = iface_match.group(1)
			continue

		entry_match = ARP_ENTRY_PATTERN.match(line)
		if not entry_match:
			continue

		ip_str, mac_str, entry_type = entry_match.groups()
		try:
			validate_ip_address(ip_str, "IP ARP")
		except ValueError:
			continue

		mac_norm = mac_str.replace(":", "-").lower()
		entries.append(
			{
				"interface": current_interface,
				"ip": ip_str,
				"mac": mac_norm,
				"type": entry_type,
			}
		)
	return entries


def scan_arp_table() -> tuple[list[dict[str, str]], str | None]:
	"""Ejecuta `arp -a` y devuelve las entradas encontradas o un mensaje de error."""
	arp_exe = _get_windows_system_exe("arp.exe") if sys.platform == "win32" else "arp"
	arp_encoding = "oem" if sys.platform == "win32" else "utf-8"
	try:
		result = subprocess.run(
			[arp_exe, "-a"],
			stdout=subprocess.PIPE,
			stderr=subprocess.PIPE,
			text=True,
			encoding=arp_encoding,
			errors="replace",
			check=False,
			timeout=10,
		)
	except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
		return [], f"No se pudo ejecutar arp -a: {exc}"

	if result.returncode != 0 and not result.stdout.strip():
		error_detail = result.stderr.strip() or f"codigo de salida {result.returncode}"
		return [], f"Error al ejecutar arp -a: {error_detail}"

	return parse_arp_output(result.stdout), None


class WakeOnLanApp:
	"""Interfaz grafica para configurar parametros WoL, perfiles y escaner ARP."""

	def __init__(self, root: tk.Tk) -> None:
		self.root = root
		self.root.title("Wake-on-LAN + Perfiles + Escaner ARP")
		self.root.geometry("800x630")
		self.root.minsize(720, 560)

		self.mac_var = tk.StringVar(value=DEFAULT_MAC_ADDRESS)
		self.broadcast_var = tk.StringVar(value=DEFAULT_BROADCAST_ADDRESS)
		self.port_var = tk.StringVar(value=str(DEFAULT_PORT))
		self.ping_ip_var = tk.StringVar(value=DEFAULT_PING_ADDRESS)
		self.wait_var = tk.StringVar(value=str(DEFAULT_WAIT_SECONDS))
		self.check_ping_var = tk.BooleanVar(value=True)
		self.auto_subnet_var = tk.BooleanVar(value=True)
		self.hide_multicast_var = tk.BooleanVar(value=True)
		self.interface_var = tk.StringVar(value="Auto")
		self.profile_var = tk.StringVar(value="")
		self.status_var = tk.StringVar(value="Listo. Usa los valores por defecto o selecciona un perfil / equipo ARP.")

		self._profiles: list[dict] = load_profiles()
		self._arp_entries: list[dict[str, str]] = []
		self._build_ui()
		self._refresh_profile_combo()
		self.refresh_arp_async()

	def _build_ui(self) -> None:
		main_frame = ttk.Frame(self.root, padding=12)
		main_frame.pack(fill=tk.BOTH, expand=True)

		# Seccion 0: Perfiles guardados (JSON local)
		profiles_frame = ttk.LabelFrame(main_frame, text="Perfiles guardados (profiles.json local)", padding=8)
		profiles_frame.pack(fill=tk.X, pady=(0, 10))

		ttk.Label(profiles_frame, text="Perfil:").pack(side=tk.LEFT, padx=(0, 6))
		self.profile_combo = ttk.Combobox(profiles_frame, textvariable=self.profile_var, state="readonly", width=28)
		self.profile_combo.pack(side=tk.LEFT, padx=(0, 8))
		self.profile_combo.bind("<<ComboboxSelected>>", self.on_profile_selected)

		ttk.Button(profiles_frame, text="Guardar perfil", command=self.save_current_profile).pack(
			side=tk.LEFT, padx=(0, 6)
		)
		ttk.Button(profiles_frame, text="Eliminar perfil", command=self.delete_selected_profile).pack(
			side=tk.LEFT
		)

		# Seccion 1: Parametros del Magic Packet
		params_frame = ttk.LabelFrame(main_frame, text="Parametros del Magic Packet (Wake-on-LAN)", padding=10)
		params_frame.pack(fill=tk.X, pady=(0, 10))
		params_frame.columnconfigure(1, weight=1)
		params_frame.columnconfigure(3, weight=1)

		ttk.Label(params_frame, text="MAC destino:").grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=4)
		ttk.Entry(params_frame, textvariable=self.mac_var).grid(row=0, column=1, sticky=tk.EW, padx=(0, 12), pady=4)

		ttk.Label(params_frame, text="Broadcast IP:").grid(row=0, column=2, sticky=tk.W, padx=(0, 6), pady=4)
		broadcast_box = ttk.Frame(params_frame)
		broadcast_box.grid(row=0, column=3, sticky=tk.EW, pady=4)
		broadcast_box.columnconfigure(0, weight=1)
		ttk.Entry(broadcast_box, textvariable=self.broadcast_var).grid(row=0, column=0, sticky=tk.EW, padx=(0, 6))
		ttk.Button(broadcast_box, text="Subred", command=self.fill_subnet_broadcast).grid(row=0, column=1)

		ttk.Label(params_frame, text="Puerto UDP:").grid(row=1, column=0, sticky=tk.W, padx=(0, 6), pady=4)
		ttk.Entry(params_frame, textvariable=self.port_var, width=12).grid(
			row=1, column=1, sticky=tk.W, padx=(0, 12), pady=4
		)

		ttk.Label(params_frame, text="IP para Ping:").grid(row=1, column=2, sticky=tk.W, padx=(0, 6), pady=4)
		ttk.Entry(params_frame, textvariable=self.ping_ip_var).grid(row=1, column=3, sticky=tk.EW, pady=4)

		ttk.Label(params_frame, text="Espera Ping (s):").grid(row=2, column=0, sticky=tk.W, padx=(0, 6), pady=4)
		ttk.Entry(params_frame, textvariable=self.wait_var, width=12).grid(
			row=2, column=1, sticky=tk.W, padx=(0, 12), pady=4
		)

		ttk.Label(params_frame, text="Interfaz origen:").grid(row=2, column=2, sticky=tk.W, padx=(0, 6), pady=4)
		self.interface_combo = ttk.Combobox(
			params_frame, textvariable=self.interface_var, values=["Auto"], state="readonly"
		)
		self.interface_combo.grid(row=2, column=3, sticky=tk.EW, pady=4)

		checks_box = ttk.Frame(params_frame)
		checks_box.grid(row=3, column=0, columnspan=4, sticky=tk.W, pady=4)
		ttk.Checkbutton(
			checks_box,
			text="Comprobar Ping",
			variable=self.check_ping_var,
		).pack(side=tk.LEFT, padx=(0, 12))
		ttk.Checkbutton(
			checks_box,
			text="Auto broadcast subred al elegir ARP",
			variable=self.auto_subnet_var,
		).pack(side=tk.LEFT)

		btn_frame = ttk.Frame(params_frame)
		btn_frame.grid(row=4, column=0, columnspan=4, sticky=tk.EW, pady=(8, 0))

		self.send_btn = ttk.Button(btn_frame, text="Enviar Wake-on-LAN", command=self.send_wol_async)
		self.send_btn.pack(side=tk.LEFT, padx=(0, 8))

		self.omv_btn = ttk.Button(
			btn_frame,
			text="Encender OpenMediaVault",
			command=self.wake_openmediavault_async,
		)
		self.omv_btn.pack(side=tk.LEFT, padx=(0, 8))

		ttk.Button(btn_frame, text="Restaurar valores por defecto", command=self.reset_defaults).pack(
			side=tk.LEFT, padx=(0, 8)
		)

		# Seccion 2: Tabla ARP
		arp_frame = ttk.LabelFrame(main_frame, text="Tabla ARP de la red local (arp -a)", padding=10)
		arp_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

		arp_toolbar = ttk.Frame(arp_frame)
		arp_toolbar.pack(fill=tk.X, pady=(0, 6))

		self.scan_btn = ttk.Button(arp_toolbar, text="Escanear red (arp -a)", command=self.refresh_arp_async)
		self.scan_btn.pack(side=tk.LEFT, padx=(0, 8))

		self.sweep_btn = ttk.Button(arp_toolbar, text="Barrido Ping /24 + ARP", command=self.ping_sweep_async)
		self.sweep_btn.pack(side=tk.LEFT, padx=(0, 8))

		ttk.Button(arp_toolbar, text="Usar seleccionado", command=self.apply_selected_arp).pack(
			side=tk.LEFT, padx=(0, 8)
		)

		ttk.Checkbutton(
			arp_toolbar,
			text="Ocultar multicast/broadcast",
			variable=self.hide_multicast_var,
			command=self._render_arp_table,
		).pack(side=tk.RIGHT)

		columns = ("ip", "mac", "type", "interface")
		self.tree = ttk.Treeview(arp_frame, columns=columns, show="headings", selectmode="browse")
		self.tree.heading("ip", text="Direccion IP")
		self.tree.heading("mac", text="Direccion MAC")
		self.tree.heading("type", text="Tipo")
		self.tree.heading("interface", text="Interfaz")

		self.tree.column("ip", width=150, anchor=tk.W)
		self.tree.column("mac", width=170, anchor=tk.W)
		self.tree.column("type", width=110, anchor=tk.W)
		self.tree.column("interface", width=150, anchor=tk.W)

		scrollbar = ttk.Scrollbar(arp_frame, orient=tk.VERTICAL, command=self.tree.yview)
		self.tree.configure(yscrollcommand=scrollbar.set)

		self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
		scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
		self.tree.bind("<Double-1>", lambda _event: self.apply_selected_arp())

		# Barra de estado / registro
		status_frame = ttk.LabelFrame(main_frame, text="Estado", padding=8)
		status_frame.pack(fill=tk.X)
		self.status_label = tk.Label(
			status_frame,
			textvariable=self.status_var,
			wraplength=740,
			justify=tk.LEFT,
			anchor=tk.W,
			font=("Segoe UI", 9, "bold"),
			fg="#1f2937",
		)
		self.status_label.pack(fill=tk.X, anchor=tk.W)

	def _refresh_profile_combo(self) -> None:
		names = [p["name"] for p in self._profiles]
		self.profile_combo["values"] = names
		if self.profile_var.get() not in names:
			self.profile_var.set("")

	def on_profile_selected(self, _event=None) -> None:
		name = self.profile_var.get()
		for profile in self._profiles:
			if profile.get("name") == name:
				self.mac_var.set(str(profile.get("mac", DEFAULT_MAC_ADDRESS)))
				self.broadcast_var.set(str(profile.get("broadcast", DEFAULT_BROADCAST_ADDRESS)))
				self.port_var.set(str(profile.get("port", DEFAULT_PORT)))
				self.ping_ip_var.set(str(profile.get("ping_ip", DEFAULT_PING_ADDRESS)))
				self.wait_var.set(str(profile.get("wait_seconds", DEFAULT_WAIT_SECONDS)))
				self.check_ping_var.set(bool(profile.get("check_ping", True)))
				self.status_var.set(f"Perfil '{name}' cargado.")
				return

	def save_current_profile(self) -> None:
		try:
			validate_mac_address(self.mac_var.get())
			broadcast = validate_ip_address(self.broadcast_var.get(), "Broadcast IP")
			port = validate_port(self.port_var.get())
			ping_ip = validate_ip_address(self.ping_ip_var.get(), "IP para Ping")
			wait_s = validate_wait_seconds(self.wait_var.get())
		except ValueError as exc:
			messagebox.showerror("Parametro invalido", str(exc))
			return

		initial = self.profile_var.get() or "Mi PC"
		name = simpledialog.askstring("Guardar perfil", "Nombre del perfil:", initialvalue=initial, parent=self.root)
		if not name or not name.strip():
			return
		name = name.strip()

		new_profile = {
			"name": name,
			"mac": self.mac_var.get().strip(),
			"broadcast": broadcast,
			"port": port,
			"ping_ip": ping_ip,
			"wait_seconds": wait_s,
			"check_ping": self.check_ping_var.get(),
		}

		updated = False
		for idx, existing in enumerate(self._profiles):
			if existing.get("name") == name:
				self._profiles[idx] = new_profile
				updated = True
				break
		if not updated:
			self._profiles.append(new_profile)

		try:
			save_profiles(self._profiles)
		except OSError as exc:
			messagebox.showerror("Error al guardar", f"No se pudo escribir profiles.json: {exc}")
			return

		self.profile_var.set(name)
		self._refresh_profile_combo()
		self.status_var.set(f"Perfil '{name}' guardado en profiles.json.")

	def delete_selected_profile(self) -> None:
		name = self.profile_var.get()
		if not name:
			messagebox.showinfo("Eliminar perfil", "Selecciona un perfil guardado para eliminar.")
			return
		self._profiles = [p for p in self._profiles if p.get("name") != name]
		try:
			save_profiles(self._profiles)
		except OSError as exc:
			messagebox.showerror("Error al eliminar", f"No se pudo actualizar profiles.json: {exc}")
			return
		self.profile_var.set("")
		self._refresh_profile_combo()
		self.status_var.set(f"Perfil '{name}' eliminado.")

	def fill_subnet_broadcast(self) -> None:
		"""Calcula el broadcast de subred usando la IP de ping o la interfaz local."""
		ping_ip = self.ping_ip_var.get().strip()
		try:
			if ping_ip:
				bcast = compute_subnet_broadcast(ping_ip, 24)
			else:
				bcast = detect_local_subnet_broadcast() or DEFAULT_BROADCAST_ADDRESS
		except ValueError:
			bcast = detect_local_subnet_broadcast() or DEFAULT_BROADCAST_ADDRESS
		self.broadcast_var.set(bcast)
		self.status_var.set(f"Broadcast IP actualizado a subred: {bcast}")

	def reset_defaults(self) -> None:
		"""Restaura los valores por defecto del formulario."""
		self.mac_var.set(DEFAULT_MAC_ADDRESS)
		self.broadcast_var.set(DEFAULT_BROADCAST_ADDRESS)
		self.port_var.set(str(DEFAULT_PORT))
		self.ping_ip_var.set(DEFAULT_PING_ADDRESS)
		self.wait_var.set(str(DEFAULT_WAIT_SECONDS))
		self.check_ping_var.set(True)
		self.profile_var.set("")
		self.status_var.set("Parametros restaurados a los valores por defecto.")

	@staticmethod
	def _is_multicast_or_broadcast(ip_str: str, mac_str: str) -> bool:
		"""Detecta entradas broadcast/multicast que no corresponden a equipos WoL."""
		if mac_str == "ff-ff-ff-ff-ff-ff" or mac_str.startswith("01-00-5e"):
			return True
		try:
			addr = ipaddress.ip_address(ip_str)
			return addr.is_multicast or ip_str.endswith(".255") or ip_str == "255.255.255.255"
		except ValueError:
			return False

	def _render_arp_table(self) -> None:
		"""Actualiza el Treeview con las entradas ARP filtradas."""
		for item in self.tree.get_children():
			self.tree.delete(item)

		hide_special = self.hide_multicast_var.get()
		shown = 0
		for entry in self._arp_entries:
			if hide_special and self._is_multicast_or_broadcast(entry["ip"], entry["mac"]):
				continue
			self.tree.insert(
				"",
				tk.END,
				values=(entry["ip"], entry["mac"], entry["type"], entry["interface"]),
			)
			shown += 1

		self.status_var.set(
			f"Escaneo ARP completado: {shown} equipo(s) mostrado(s) de {len(self._arp_entries)} entrada(s)."
		)

	def refresh_arp_async(self) -> None:
		"""Ejecuta `arp -a` en segundo plano para no bloquear la ventana."""
		self.scan_btn.config(state=tk.DISABLED)
		self.sweep_btn.config(state=tk.DISABLED)
		self.status_var.set("Escaneando tabla ARP con arp -a...")

		def worker() -> None:
			entries, error = scan_arp_table()
			self.root.after(0, lambda: self._on_arp_done(entries, error))

		threading.Thread(target=worker, daemon=True).start()

	def _on_arp_done(self, entries: list[dict[str, str]], error: str | None) -> None:
		self.scan_btn.config(state=tk.NORMAL)
		self.sweep_btn.config(state=tk.NORMAL)
		if error:
			self._arp_entries = []
			self._render_arp_table()
			self.status_var.set(error)
			return
		self._arp_entries = entries
		self._update_interfaces_combo()
		self._render_arp_table()

	def ping_sweep_async(self) -> None:
		"""Realiza un barrido rapido /24 con ping y luego refresca `arp -a`."""
		target_ip = self.ping_ip_var.get().strip()
		try:
			valid_ip = validate_ip_address(target_ip, "IP base para barrido")
		except ValueError:
			detected = detect_local_subnet_broadcast()
			if not detected:
				messagebox.showerror("IP requerida", "Indica una IP valida en 'IP para Ping' para definir la subred /24.")
				return
			valid_ip = detected

		self.scan_btn.config(state=tk.DISABLED)
		self.sweep_btn.config(state=tk.DISABLED)
		subnet_label = str(ipaddress.IPv4Network(f"{valid_ip}/24", strict=False))
		self.status_var.set(f"Realizando barrido rapido de ping en {subnet_label}...")

		def worker() -> None:
			alive_count = ping_sweep_subnet(valid_ip)
			entries, error = scan_arp_table()
			self.root.after(0, lambda: self._on_sweep_done(alive_count, subnet_label, entries, error))

		threading.Thread(target=worker, daemon=True).start()

	def _on_sweep_done(
		self,
		alive_count: int,
		subnet_label: str,
		entries: list[dict[str, str]],
		error: str | None,
	) -> None:
		self.scan_btn.config(state=tk.NORMAL)
		self.sweep_btn.config(state=tk.NORMAL)
		if error:
			self.status_var.set(f"Barrido en {subnet_label} ({alive_count} activos), pero fallo arp -a: {error}")
			return
		self._arp_entries = entries
		self._update_interfaces_combo()
		self._render_arp_table()
		self.status_var.set(
			f"Barrido {subnet_label}: {alive_count} equipo(s) respondieron al ping. Tabla ARP actualizada."
		)

	def _update_interfaces_combo(self) -> None:
		ifaces = sorted(
			{e["interface"] for e in self._arp_entries if e.get("interface") and e["interface"] != "-"}
		)
		values = ["Auto"] + ifaces
		self.interface_combo["values"] = values
		if self.interface_var.get() not in values:
			self.interface_var.set("Auto")

	def _resolve_interface_for_target(self, target_ip: str) -> str | None:
		selected = self.interface_var.get()
		if selected and selected != "Auto":
			return selected
		if not target_ip:
			return None
		try:
			target_net = ipaddress.IPv4Network(f"{target_ip}/24", strict=False)
		except ValueError:
			return None
		for entry in self._arp_entries:
			iface = entry.get("interface", "")
			if iface and iface != "-":
				try:
					if ipaddress.ip_address(iface) in target_net:
						return iface
				except ValueError:
					continue
		return None

	def apply_selected_arp(self) -> None:
		"""Rellena MAC, IP de ping y opcionalmente broadcast de subred desde la fila ARP."""
		selected = self.tree.selection()
		if not selected:
			messagebox.showinfo("Seleccionar equipo", "Selecciona una fila de la tabla ARP primero.")
			return
		values = self.tree.item(selected[0], "values")
		if len(values) < 2:
			return
		ip_str, mac_str = values[0], values[1]
		self.mac_var.set(mac_str)
		self.ping_ip_var.set(ip_str)
		if self.auto_subnet_var.get():
			try:
				self.broadcast_var.set(compute_subnet_broadcast(ip_str, 24))
			except ValueError:
				pass
		self.status_var.set(f"Parametros cargados desde ARP: MAC {mac_str} | IP {ip_str}")

	def wake_openmediavault_async(self) -> None:
		"""Carga los parametros de OpenMediaVault (15s de espera por defecto) y envia WoL."""
		omv_profile = next(
			(p for p in self._profiles if p.get("name", "").strip().lower() == "openmediavault"),
			None,
		)
		if omv_profile:
			self.profile_var.set(omv_profile["name"])
			self.mac_var.set(str(omv_profile.get("mac", DEFAULT_MAC_ADDRESS)))
			self.broadcast_var.set(str(omv_profile.get("broadcast", DEFAULT_BROADCAST_ADDRESS)))
			self.port_var.set(str(omv_profile.get("port", DEFAULT_PORT)))
			self.ping_ip_var.set(str(omv_profile.get("ping_ip", DEFAULT_PING_ADDRESS)))
			self.wait_var.set(str(omv_profile.get("wait_seconds", 15)))
			self.check_ping_var.set(True)
		else:
			self.mac_var.set(DEFAULT_MAC_ADDRESS)
			self.broadcast_var.set(DEFAULT_BROADCAST_ADDRESS)
			self.port_var.set(str(DEFAULT_PORT))
			self.ping_ip_var.set(DEFAULT_PING_ADDRESS)
			self.wait_var.set("15")
			self.check_ping_var.set(True)
		self.send_wol_async()

	def send_wol_async(self) -> None:
		"""Valida entradas, envia el paquete magico y opcionalmente comprueba ping."""
		try:
			mac = self.mac_var.get()
			validate_mac_address(mac)
			broadcast = validate_ip_address(self.broadcast_var.get(), "Broadcast IP")
			port = validate_port(self.port_var.get())
			do_ping = self.check_ping_var.get()
			ping_ip = validate_ip_address(self.ping_ip_var.get(), "IP para Ping") if do_ping else ""
			wait_s = validate_wait_seconds(self.wait_var.get()) if do_ping else 0
		except ValueError as exc:
			messagebox.showerror("Parametro invalido", str(exc))
			return

		iface_ip = self._resolve_interface_for_target(ping_ip or broadcast)
		self.send_btn.config(state=tk.DISABLED)
		self.omv_btn.config(state=tk.DISABLED)
		iface_info = f" desde {iface_ip}" if iface_ip else ""
		self.status_label.config(fg="#1f2937")
		self.status_var.set(f"Enviando Magic Packet a {mac} ({broadcast}:{port}{iface_info})...")

		def worker() -> None:
			try:
				try:
					wake_on_lan(mac, broadcast, port, interface_ip=iface_ip)
					# Si se usa broadcast global 255.255.255.255 con IP de ping conocida,
					# enviamos tambien al broadcast dirigido de esa subred /24.
					if broadcast == "255.255.255.255" and ping_ip:
						subnet_bcast = compute_subnet_broadcast(ping_ip, 24)
						if subnet_bcast != broadcast:
							wake_on_lan(mac, subnet_bcast, port, interface_ip=iface_ip)
				except OSError as exc:
					err_msg = f"ERROR: No se pudo enviar el Wake-on-LAN: {exc}"
					self.root.after(0, lambda m=err_msg: self._on_wol_error(m))
					return

				if not do_ping:
					ok_msg = f"OK: Wake-on-LAN enviado correctamente a {mac} por {broadcast}:{port}{iface_info}."
					self.root.after(0, lambda m=ok_msg: self._on_wol_complete(m, True, True))
					return

				for remaining in range(wait_s, 0, -1):
					self.root.after(
						0,
						lambda r=remaining: self.status_var.set(
							f"OK: Wake-on-LAN enviado a {mac}{iface_info}. Comprobando ping a {ping_ip} en {r}s..."
						),
					)
					time.sleep(1)

				self.root.after(
					0,
					lambda: self.status_var.set(f"Haciendo ping a {ping_ip}..."),
				)
				alive = check_ping(ping_ip)
				if alive:
					msg = (
						f"EXITO: Wake-on-LAN enviado a {mac} y la PC {ping_ip} "
						f"respondio al ping tras {wait_s}s (PC encendida)."
					)
				else:
					msg = (
						f"WAKE-UP ENVIADO SIN PING: El paquete se envio bien a {mac}, "
						f"pero {ping_ip} no respondio tras {wait_s}s (puede seguir arrancando, estar apagada o bloquear ICMP)."
					)
				self.root.after(0, lambda m=msg, a=alive: self._on_wol_complete(m, a, True))
			except Exception as exc:
				err_msg = f"ERROR inesperado: {exc}"
				self.root.after(0, lambda m=err_msg: self._on_wol_error(m))

		threading.Thread(target=worker, daemon=True).start()

	def _on_wol_error(self, message: str) -> None:
		self.send_btn.config(state=tk.NORMAL)
		self.omv_btn.config(state=tk.NORMAL)
		self.status_label.config(fg="#b91c1c")
		self.status_var.set(message)
		messagebox.showerror("Error Wake-on-LAN", message)

	def _on_wol_complete(self, message: str, success: bool = True, show_popup: bool = False) -> None:
		self.send_btn.config(state=tk.NORMAL)
		self.omv_btn.config(state=tk.NORMAL)
		self.status_label.config(fg="#1b7f37" if success else "#b45309")
		self.status_var.set(message)
		if show_popup:
			if success:
				messagebox.showinfo("Confirmacion Wake-on-LAN", message)
			else:
				messagebox.showwarning("Confirmacion Wake-on-LAN", message)


def run_cli() -> None:
	"""Ejecucion por consola con los valores por defecto."""
	wake_on_lan(DEFAULT_MAC_ADDRESS, DEFAULT_BROADCAST_ADDRESS, DEFAULT_PORT)
	print(f"Paquete Wake-on-LAN enviado a {DEFAULT_MAC_ADDRESS}.")
	if wait_and_check_ping(DEFAULT_PING_ADDRESS, DEFAULT_WAIT_SECONDS):
		print(f"La PC {DEFAULT_PING_ADDRESS} responde al ping y parece estar encendida.")
	else:
		print(f"La PC {DEFAULT_PING_ADDRESS} no respondio al ping.")
		print("Puede estar apagada o tener bloqueadas las respuestas ICMP por el firewall.")


def main() -> None:
	if "--cli" in sys.argv:
		run_cli()
		return

	root = tk.Tk()
	WakeOnLanApp(root)
	root.mainloop()


if __name__ == "__main__":
	main()
