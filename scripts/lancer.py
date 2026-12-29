"""Met à jour puis ouvre l'assistante (sous Windows : double-clic sur Lancer-assistante.bat).

  1. récupère la dernière version du code sur GitHub ;
  2. installe les dépendances si leur liste a changé ;
  3. met l'index à jour si les documents ont changé ;
  4. démarre l'API et l'interface, puis ouvre le navigateur.

Une étape de mise à jour qui échoue (pas d'Internet, conflit) n'empêche pas le démarrage.
Seule la bibliothèque standard est importée au chargement : les dépendances peuvent manquer.

  python scripts/lancer.py --partager   # crée aussi un lien temporaire (scripts/partager.py)
  python scripts/lancer.py --verifier   # sans mise à jour ; s'arrête dès que tout répond (CI)
"""

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
API_PORT, FRONT_PORT = 8000, 5173
FRONT_URL = f"http://localhost:{FRONT_PORT}"
STARTUP_TIMEOUT_S = 600  # le premier démarrage charge, voire télécharge, le modèle

# Pas de proxy : celui de Windows peut intercepter les appels à localhost.
http_without_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class State:
    """Empreintes de ce qui est déjà installé ou indexé, pour ne refaire que le nécessaire."""

    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            self.values: dict[str, str] = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            self.values = {}

    def changed(self, name: str, value: str) -> bool:
        return self.values.get(name) != value

    def record(self, name: str, value: str) -> None:
        self.values[name] = value
        self.path.write_text(json.dumps(self.values, indent=2), "utf-8")


def file_fingerprint(*paths: Path) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes() if path.exists() else b"-")
    return digest.hexdigest()


def documents_fingerprint(root: Path) -> str:
    """Noms, tailles et dates : lire tous les PDF à chaque lancement serait trop long."""
    digest = hashlib.sha256(file_fingerprint(root / "data/sources.yaml").encode())
    raw = root / "data/raw"
    for path in sorted(raw.rglob("*")):
        if path.is_file():
            info = path.stat()
            digest.update(f"{path.relative_to(raw)}|{info.st_size}|{info.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def run(*command: str, cwd: Path) -> bool:
    try:
        return subprocess.run(command, cwd=cwd).returncode == 0
    except OSError:
        return False


def update_code(root: Path) -> bool:
    """Fusionne origin/main. En cas de conflit, revient à l'état d'avant."""

    def merging() -> bool:
        return (root / ".git/MERGE_HEAD").exists()

    if merging():
        print("  Une fusion Git est déjà en cours : mise à jour ignorée.")
        return False
    if run("git", "pull", "--no-rebase", "--no-edit", "origin", "main", cwd=root):
        return True
    if merging():
        run("git", "merge", "--abort", cwd=root)
        print("  Tes modifications et celles de GitHub se contredisent : rien n'a été changé.")
    print("  Mise à jour impossible : je continue avec la version de ton PC.")
    return False


def install_backend(root: Path, state: State) -> None:
    wanted = file_fingerprint(root / "requirements.txt")
    if not state.changed("backend", wanted):
        return
    print("  Dépendances Python...")
    if run(sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt", cwd=root):
        state.record("backend", wanted)
    else:
        print("  Installation incomplète : nouvel essai au prochain lancement.")


def install_frontend(root: Path, state: State) -> None:
    front = root / "frontend"
    wanted = file_fingerprint(front / "package.json", front / "package-lock.json")
    if (front / "node_modules").exists() and not state.changed("frontend", wanted):
        return
    print("  Dépendances de l'interface...")
    if run(shutil.which("npm") or "npm", "install", "--no-audit", "--no-fund", cwd=front):
        # npm peut réécrire package-lock.json : on enregistre l'état obtenu.
        state.record(
            "frontend", file_fingerprint(front / "package.json", front / "package-lock.json")
        )
    else:
        print("  Installation incomplète : nouvel essai au prochain lancement.")


def on_battery() -> bool:
    if sys.platform != "win32":
        return False
    status = (ctypes.c_ubyte * 12)()  # SYSTEM_POWER_STATUS ; octet 0 : 0 = sur batterie
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(status)) and status[0] == 0


def sync_documents(root: Path, state: State) -> None:
    wanted = documents_fingerprint(root)
    if not state.changed("documents", wanted):
        print("  Aucun document modifié.")
        return
    if on_battery():
        print("  Des documents sont à indexer, et le PC est sur batterie.")
        choice = input("  Branche-le puis appuie sur Entrée (ou tape P pour le faire plus tard) : ")
        if choice.strip().lower() == "p":
            return
    print("  Indexation des documents (peut être longue, ne ferme pas la fenêtre)...")
    if run(sys.executable, "scripts/sync.py", cwd=root):
        state.record("documents", wanted)
    else:
        print("  Indexation incomplète (détails ci-dessus) : nouvel essai au prochain lancement.")


def port_in_use(port: int, host: str = "localhost") -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def responds(url: str) -> bool:
    try:
        with http_without_proxy.open(url, timeout=3) as response:
            return response.status == 200
    except (OSError, ValueError):
        return False


def start_ollama() -> subprocess.Popen | None:
    """Démarre Ollama s'il est le LLM choisi, installé sur ce PC et arrêté."""
    from src.config import get_settings

    settings = get_settings()
    url = urlsplit(settings.ollama_base_url)
    if settings.llm_provider != "ollama" or url.hostname not in ("localhost", "127.0.0.1"):
        return None
    if port_in_use(url.port or 80, url.hostname):
        return None
    ollama = shutil.which("ollama")
    if not ollama:
        print("  Ollama ne répond pas : ouvre-le depuis le menu Démarrer.")
        return None
    return subprocess.Popen([ollama, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start_servers(root: Path) -> list[subprocess.Popen]:
    node = shutil.which("node")
    vite = root / "frontend/node_modules/vite/bin/vite.js"
    if not node or not vite.exists():
        raise SystemExit("Node.js ou les dépendances de l'interface manquent (voir ci-dessus).")
    api = [sys.executable, "-m", "uvicorn", "app:app", "--reload", "--port", str(API_PORT)]
    # Vite sans passer par npm, qui demanderait de confirmer l'arrêt sous Windows.
    front = [node, str(vite), "--port", str(FRONT_PORT), "--strictPort"]
    return [
        subprocess.Popen(api, cwd=root),
        subprocess.Popen(front, cwd=root / "frontend"),
    ]


def stop(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is not None:
            continue
        if sys.platform == "win32":  # terminate() laisserait vivre le processus enfant d'uvicorn
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            process.terminate()
        process.wait()


def wait_until_ready(processes: list[subprocess.Popen]) -> bool:
    deadline = time.monotonic() + STARTUP_TIMEOUT_S
    while time.monotonic() < deadline:
        if any(p.poll() is not None for p in processes):
            return False
        # L'API d'abord : Vite affiche une erreur pour chaque appel relayé avant qu'elle soit prête.
        if responds(f"http://127.0.0.1:{API_PORT}/health") and responds(f"{FRONT_URL}/api/health"):
            return True
        time.sleep(1)
    return False


def share_and_wait(state: State, servers: list[subprocess.Popen], check_only: bool) -> int:
    from scripts import partager  # après la mise à jour du code

    shared: list[subprocess.Popen] = []
    try:
        partager.share(ROOT, state, shared, check_only)
        if check_only:
            return 0
        while all(p.poll() is None for p in servers + shared):
            time.sleep(1)
        print("\nLe partage s'est arrêté.")
        return 1
    finally:
        stop(shared)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verifier", action="store_true", help="Démarre, vérifie, puis s'arrête")
    parser.add_argument("--partager", action="store_true", help="Crée aussi un lien temporaire")
    args = parser.parse_args()
    check_only = args.verifier

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    state = State(ROOT / ".lanceur.json")

    if not check_only:
        print("[1/4] Mise à jour du code")
        update_code(ROOT)

    if port_in_use(API_PORT) or port_in_use(FRONT_PORT):
        if responds(f"{FRONT_URL}/api/health"):
            print("L'assistante est déjà ouverte dans une autre fenêtre.")
            if args.partager:
                return share_and_wait(state, [], check_only)
            print("Pour prendre en compte de nouveaux documents, ferme-la puis relance.")
            webbrowser.open(FRONT_URL)
            return 0
        print("Une ancienne fenêtre de l'assistante tourne encore : ferme-la puis relance.")
        return 1

    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
    if not check_only:
        print("[2/4] Dépendances")
        install_backend(ROOT, state)
        install_frontend(ROOT, state)
        print("[3/4] Documents")
        sync_documents(ROOT, state)

    print("[4/4] Démarrage (une minute ou plus)")
    ollama = start_ollama()
    servers = start_servers(ROOT)
    try:
        if not wait_until_ready(servers):
            print("\nL'assistante n'a pas démarré. Le message d'erreur est ci-dessus.")
            return 1
        print(f"\nL'assistante est prête : {FRONT_URL}")
        if args.partager:
            return share_and_wait(state, servers, check_only)
        if check_only:
            return 0
        print("Laisse cette fenêtre ouverte. Pour arrêter l'assistante, ferme-la.\n")
        webbrowser.open(FRONT_URL)
        while all(p.poll() is None for p in servers):
            time.sleep(1)
        print("\nL'assistante s'est arrêtée.")
        return 1
    finally:
        stop(servers + ([ollama] if ollama else []))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
