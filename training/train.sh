#!/usr/bin/env bash
# ============================================================================
#  SAGA — Entrenamiento del modelo Brain (Banco Serfinanza)
#  Linux / Mac con GPU NVIDIA o Apple Silicon.
# ============================================================================
set -e
cd "$(dirname "$0")"

cat <<'EOF'

==========================================================================
   SAGA  ::  Entrenamiento del modelo Brain
   Banco Serfinanza — Mayo 2026
==========================================================================

EOF

# --- 1. Verificar Python ---
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 no está instalado. Instálalo y vuelve a correr."
  exit 1
fi
PYVER=$(python3 --version 2>&1)
echo "[OK] $PYVER"

# --- 2. Crear venv ---
if [ ! -d ".venv" ]; then
  echo
  echo "[SETUP] Creando entorno virtual en .venv/ ..."
  python3 -m venv .venv
fi

# --- 3. Activar venv ---
# shellcheck disable=SC1091
source .venv/bin/activate

# --- 4. Pip update ---
echo
echo "[SETUP] Actualizando pip..."
python -m pip install --quiet --upgrade pip wheel setuptools

# --- 5. GPU + deps ---
echo
echo "[SETUP] Verificando GPU y dependencias..."
python scripts/00_setup.py

# --- 6. Dataset ---
cat <<'EOF'

==========================================================================
   PASO 1/4 :: Generando dataset sintético (~2000 ejemplos)
==========================================================================
EOF
python scripts/01_dataset.py

# --- 7. Entrenar ---
cat <<'EOF'

==========================================================================
   PASO 2/4 :: Fine-tuning QLoRA  (30-90 min según GPU)
==========================================================================
EOF
python scripts/02_train.py

# --- 8. Validar ---
cat <<'EOF'

==========================================================================
   PASO 3/4 :: Validando modelo en set de holdout
==========================================================================
EOF
python scripts/03_validate.py

# --- 9. Empaquetar ---
cat <<'EOF'

==========================================================================
   PASO 4/4 :: Empaquetando modelo en ZIP
==========================================================================
EOF
python scripts/04_package.py

cat <<EOF

==========================================================================
   LISTO. Envía el archivo:

       $(pwd)/output/brain-lora.zip

   a quien te lo pidió. SAGA lo carga automáticamente.
==========================================================================

EOF
