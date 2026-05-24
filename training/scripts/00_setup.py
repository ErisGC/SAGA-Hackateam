"""Setup — verifica GPU, instala PyTorch CUDA y el resto de dependencias.

Detecta automáticamente:
- Versión de CUDA disponible (NVIDIA)
- Apple Silicon (MPS)
- Solo CPU (fallback, advertencia)

Y elige la rueda de PyTorch correcta para no romper.
"""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def run(cmd: list[str], quiet: bool = False) -> int:
    if not quiet:
        print(f"   $ {' '.join(cmd)}")
    return subprocess.call(cmd)


def detect_cuda() -> str | None:
    """Devuelve versión CUDA (e.g. '12.1') o None si no hay NVIDIA disponible."""
    try:
        out = subprocess.check_output(["nvidia-smi"], stderr=subprocess.DEVNULL, text=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    # busca "CUDA Version: 12.1" o similar
    for line in out.splitlines():
        if "CUDA Version" in line:
            parts = line.split("CUDA Version:")
            if len(parts) > 1:
                ver = parts[1].strip().split()[0]
                return ver
    # Sí hay nvidia-smi pero no info CUDA en el output → asumir 12.1 (más común)
    return "12.1"


def install_torch(cuda_version: str | None):
    print()
    if platform.system() == "Darwin":
        print("[SETUP] Sistema macOS detectado. Instalando PyTorch con soporte MPS...")
        return run([sys.executable, "-m", "pip", "install", "--progress-bar", "on",
                    "torch>=2.4.0", "torchvision"])
    if cuda_version is None:
        print("⚠️  [WARN] No se detectó GPU NVIDIA. Se instalará PyTorch CPU.")
        print("         El entrenamiento será MUY lento (horas/días). Confírmalo con tu equipo.")
        return run([sys.executable, "-m", "pip", "install", "--progress-bar", "on",
                    "torch>=2.4.0", "torchvision",
                    "--index-url", "https://download.pytorch.org/whl/cpu"])
    # Mapeo CUDA → wheel index
    major = cuda_version.split(".")[0]
    minor = cuda_version.split(".")[1] if "." in cuda_version else "1"
    cuda_tag = f"cu{major}{minor}"   # cu121, cu118, cu124, cu126…
    # PyTorch publica binarios para cu118, cu121, cu124, cu126. Caemos al más cercano.
    canon = {"118": "cu118", "121": "cu121", "122": "cu121", "123": "cu121",
             "124": "cu124", "125": "cu124", "126": "cu126", "128": "cu126"}
    cuda_tag = canon.get(major + minor, "cu121")
    url = f"https://download.pytorch.org/whl/{cuda_tag}"
    print(f"[SETUP] GPU NVIDIA detectada — CUDA {cuda_version} → instalando PyTorch {cuda_tag}")
    print(f"        ↓ Esto descarga ~2.5 GB. Verás progreso de pip aquí abajo.")
    print(f"        ↓ Tarda 3-15 minutos según tu conexión. NO cierres la ventana.")
    print()
    return run([sys.executable, "-m", "pip", "install", "--progress-bar", "on",
                "torch>=2.4.0", "torchvision",
                "--index-url", url])


def verify_torch():
    print()
    print("[VERIFY] Verificando PyTorch + GPU...")
    code = (
        "import torch, platform; "
        "cuda = torch.cuda.is_available(); "
        "mps = getattr(torch.backends, 'mps', None) and torch.backends.mps.is_available(); "
        "name = torch.cuda.get_device_name(0) if cuda else ('mps' if mps else 'cpu'); "
        "vram = torch.cuda.get_device_properties(0).total_memory // (1024**3) if cuda else 0; "
        "print(f'   torch={torch.__version__}  device={name}  vram_gb={vram}  '"
        "f'system={platform.system()}-{platform.machine()}')"
    )
    rc = run([sys.executable, "-c", code])
    if rc != 0:
        print("[ERROR] PyTorch no quedó bien instalado.")
        sys.exit(1)


def install_requirements():
    print()
    print("[SETUP] Instalando librerías de entrenamiento (transformers, peft, trl, bitsandbytes)...")
    print("        ↓ Esto descarga ~1 GB. Verás progreso de pip aquí abajo.")
    print("        ↓ bitsandbytes (700 MB) es el más grande. NO cierres la ventana.")
    print()
    req = ROOT / "requirements-train.txt"
    rc = run([sys.executable, "-m", "pip", "install", "--progress-bar", "on", "-r", str(req)])
    if rc != 0:
        print("[ERROR] No se pudieron instalar requisitos. Revisa la salida arriba.")
        sys.exit(1)


def main():
    print("[SETUP] Verificando entorno...")
    print(f"   python={sys.version.split()[0]}  system={platform.system()} {platform.machine()}")
    cuda = detect_cuda()
    if cuda:
        print(f"   ✓ GPU NVIDIA detectada (CUDA {cuda})")
    elif platform.system() == "Darwin" and platform.machine().startswith("arm"):
        print(f"   ✓ Apple Silicon detectado — usaremos MPS")
    else:
        print(f"   ⚠ No se detectó GPU. Entrenamiento será MUY lento.")

    install_torch(cuda)
    install_requirements()
    verify_torch()
    print()
    print("[OK] Entorno listo.")


if __name__ == "__main__":
    main()
