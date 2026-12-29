"""Ouvre un lien temporaire vers l'assistante (sous Windows : Partager-assistante.bat).

Le lien passe par Cloudflare Quick Tunnel : gratuit, sans compte, HTTPS (exigé par le micro).
Seules les adresses e-mail indiquées peuvent entrer, avec un code reçu par e-mail. Le lien
donne sur la passerelle src/partage.py, jamais sur l'API ni sur le serveur de développement.
Il s'arrête avec la fenêtre et change à chaque lancement.
"""

import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from scripts import lancer

GATEWAY_PORT = 8001
LINK_TIMEOUT_S = 90

# Version et empreinte fixées : on n'exécute que le fichier vérifié. --allowed-mail exige 2026.9.2.
CLOUDFLARED_VERSION = "2026.12.2"
CLOUDFLARED_SHA256 = "6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264"
CLOUDFLARED_URL = (
    "https://github.com/cloudflare/cloudflared/releases/download/"
    f"{CLOUDFLARED_VERSION}/cloudflared-windows-amd64.exe"
)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", re.ASCII)
LINK = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")

MESSAGE = """\
Bonjour,

Voici le lien pour tester l'assistante vocale d'éducation financière :
{link}

1. Ouvrez le lien dans Chrome ou Edge, sur un ordinateur ou un téléphone.
2. Saisissez votre adresse e-mail ({emails}), puis le code reçu par e-mail
   (regardez aussi dans les courriers indésirables).
3. Écrivez une question, ou appuyez sur le micro et autorisez-le.

Une réponse peut prendre une à deux minutes : l'assistante tourne sur mon ordinateur.
C'est un prototype. Vos questions s'affichent sur mon ordinateur : n'indiquez aucune
information confidentielle. Le lien ne fonctionne que pendant le test.
"""


def parse_emails(text: str) -> list[str] | None:
    """Adresses séparées par des espaces ou des virgules ; None si l'une est invalide."""
    emails = [e for e in re.split(r"[\s,;]+", text.strip()) if e]
    return emails if emails and all(EMAIL.fullmatch(e) for e in emails) else None


def ask_emails(state: lancer.State) -> list[str]:
    previous = state.values.get("partage_emails", "")
    print("\nQui peut ouvrir le lien ? Écris son adresse e-mail (un espace entre deux adresses).")
    if previous:
        print(f"  Entrée seule = comme la dernière fois : {previous}")
    while True:
        emails = parse_emails(input("  Adresse e-mail : ") or previous)
        if emails:
            state.record("partage_emails", " ".join(emails))
            return emails
        print("  Adresse non reconnue. Exemple : prenom.nom@exemple.org")


def get_cloudflared(root: Path) -> Path:
    if sys.platform != "win32":
        found = shutil.which("cloudflared")
        if not found:
            raise SystemExit("cloudflared n'est pas installé.")
        return Path(found)
    path = root / ".outils" / f"cloudflared-{CLOUDFLARED_VERSION}.exe"
    if path.exists() and _sha256(path) == CLOUDFLARED_SHA256:
        return path
    print("  Téléchargement de l'outil de partage (56 Mo, une seule fois)...")
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".partiel")
    try:
        with urllib.request.urlopen(CLOUDFLARED_URL, timeout=60) as src, partial.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    except OSError as e:
        raise SystemExit(f"Téléchargement impossible, vérifie ta connexion Internet : {e}") from e
    if _sha256(partial) != CLOUDFLARED_SHA256:
        partial.unlink()
        raise SystemExit("Le fichier téléchargé n'est pas celui attendu : partage annulé.")
    partial.replace(path)
    return path


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build_interface(root: Path) -> None:
    print("  Préparation de l'interface...")
    vite = root / "frontend/node_modules/vite/bin/vite.js"
    result = subprocess.run(
        [shutil.which("node") or "node", str(vite), "build", "--logLevel", "warn"],
        cwd=root / "frontend",
        env={**os.environ, "VITE_API_URL": ""},  # toujours passer par la passerelle
    )
    if result.returncode != 0:
        raise SystemExit("L'interface n'a pas pu être préparée (voir ci-dessus).")


def start_gateway(root: Path) -> subprocess.Popen:
    if lancer.port_in_use(GATEWAY_PORT):
        raise SystemExit("Un partage est déjà ouvert dans une autre fenêtre : ferme-la d'abord.")
    command = [sys.executable, "-m", "uvicorn", "src.partage:create_app", "--factory"]
    gateway = subprocess.Popen(
        [*command, "--port", str(GATEWAY_PORT), "--log-level", "warning"], cwd=root
    )
    url = f"http://127.0.0.1:{GATEWAY_PORT}"
    for _ in range(60):
        if gateway.poll() is not None:
            break
        if lancer.responds(f"{url}/api/health") and lancer.responds(url):
            return gateway
        time.sleep(0.5)
    lancer.stop([gateway])
    raise SystemExit("La passerelle de partage n'a pas démarré (voir ci-dessus).")


def tunnel_command(cloudflared: Path, emails: list[str]) -> list[str]:
    if not emails:
        raise ValueError("Sans adresse autorisée, le lien serait ouvert à tous.")
    command = [str(cloudflared), "tunnel", "--no-autoupdate"]
    command += ["--url", f"http://127.0.0.1:{GATEWAY_PORT}"]
    for email in emails:
        command += ["--allowed-mail", email]
    return command


def open_tunnel(command: list[str]) -> tuple[subprocess.Popen, str]:
    """Lance le tunnel et attend son adresse."""
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    found: list[str] = []
    ended = threading.Event()

    def read() -> None:  # lire jusqu'au bout, sinon le tunnel se bloque quand le tampon est plein
        for line in process.stdout:
            if not found:
                lines.append(line)
                if match := LINK.search(line):
                    found.append(match.group())
                    ended.set()
        ended.set()

    threading.Thread(target=read, daemon=True).start()
    ended.wait(LINK_TIMEOUT_S)
    if found:
        return process, found[0]
    lancer.stop([process])
    print("".join(lines[-15:]))
    raise SystemExit(
        "Le lien n'a pas pu être créé. Certains réseaux de bureau bloquent ce type de lien :\n"
        "essaie avec le partage de connexion de ton téléphone."
    )


def keep_awake() -> None:
    """Empêche la mise en veille automatique tant que la fenêtre est ouverte."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # CONTINUOUS | SYSTEM_REQUIRED


def show_message(link: str, emails: list[str]) -> None:
    text = MESSAGE.format(link=link, emails=" ou ".join(emails))
    print("\n" + "-" * 70 + f"\n{text}" + "-" * 70)
    if sys.platform == "win32":
        path = Path(tempfile.gettempdir()) / "message-assistante.txt"
        path.write_text(text, "utf-8-sig")
        os.startfile(path)
        print("Ce message s'est ouvert dans le Bloc-notes : copie-le et envoie-le.")
    print("Laisse le PC allumé, branché, écran ouvert. Pour couper le lien, ferme cette fenêtre.")
    if lancer.on_battery():
        print("ATTENTION : le PC est sur batterie, branche-le.")


def share(
    root: Path, state: lancer.State, processes: list[subprocess.Popen], check_only: bool
) -> None:
    """Ajoute à `processes` ce qu'il faudra arrêter, même si une étape échoue."""
    print("\nPartage par un lien temporaire")
    if check_only:  # sans ouvrir de lien
        if sys.platform == "win32":
            subprocess.run([str(get_cloudflared(root)), "--version"], check=True)
        build_interface(root)
        processes.append(start_gateway(root))
        return
    emails = ask_emails(state)
    cloudflared = get_cloudflared(root)
    build_interface(root)
    processes.append(start_gateway(root))
    print("  Création du lien...")
    process, link = open_tunnel(tunnel_command(cloudflared, emails))
    processes.append(process)
    keep_awake()
    show_message(link, emails)
