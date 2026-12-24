#!/bin/sh
# cURL-only source installer for MemeCode (Git is not required).
set -eu
APP_DIR="${MEMECODE_HOME:-$HOME/.local/share/memecode}"
if [ -n "${TERMUX_VERSION:-}" ] && [ -n "${PREFIX:-}" ] && [ -d "$PREFIX/bin" ]; then BIN_DIR="$PREFIX/bin"; else BIN_DIR="$HOME/.local/bin"; fi
ACTION="${1:-install}"
say() { printf '\n[MemeCode] %s\n' "$*"; }
fail() { say "ERROR: $*"; exit 1; }

case "$ACTION" in
  install|update) ;;
  uninstall)
    if [ -d "$APP_DIR" ]; then
      printf '¿Desinstalar MemeCode de %s? [y/N] ' "$APP_DIR"
      IFS= read -r answer || answer=""
      case "$answer" in y|Y|yes|YES) rm -rf "$APP_DIR" ;; *) say "Cancelado."; exit 0 ;; esac
    fi
    rm -f "$BIN_DIR/memecode" "$BIN_DIR/memecode-neural"
    say "MemeCode desinstalado."; exit 0 ;;
  *) fail "Uso: install.sh [install|update|uninstall]" ;;
esac

command -v curl >/dev/null 2>&1 || fail "Falta cURL."
command -v tar >/dev/null 2>&1 || fail "Falta tar."
PYTHON=""
for candidate in /usr/bin/python3 /usr/local/bin/python3; do
  if [ -x "$candidate" ] && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1; then
    PYTHON="$candidate"
    break
  fi
done
[ -n "$PYTHON" ] || PYTHON="$(command -v python3 || command -v python || true)"
[ -n "$PYTHON" ] || fail "Falta Python 3."
"$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' || fail "Se requiere Python 3.10 o superior."

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
mkdir -p "$(dirname "$APP_DIR")" "$BIN_DIR"
say "Descargando MemeCode..."
curl -fL --retry 3 "https://codeload.github.com/Reaccionador2Jeje/MemeCode/tar.gz/refs/heads/main" -o "$TMP/memecode.tgz" || fail "Descarga de MemeCode fallida."
mkdir "$TMP/app"
tar -xzf "$TMP/memecode.tgz" -C "$TMP/app" --strip-components=1 || fail "Archivo de MemeCode inválido."
[ -f "$TMP/app/runtime/agent.py" ] || fail "El archivo no contiene el runtime esperado."
# Reuse the user's existing Memingo when it can execute MemeCode's policy core.
# Only download/build Memingo when no compatible global CLI is available.
MEMINGO_BIN="$(command -v memingo || true)"
USE_GLOBAL_MEMINGO=0
if [ -n "$MEMINGO_BIN" ]; then
  say "Comprobando Memingo existente ($MEMINGO_BIN)..."
  if "$MEMINGO_BIN" run "$TMP/app/src/agent_core.mgo" > "$TMP/core.json" 2>/dev/null &&
     "$PYTHON" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8")); assert isinstance(d,dict) and isinstance(d.get("policy"),list)' "$TMP/core.json" 2>/dev/null; then
    USE_GLOBAL_MEMINGO=1
    say "Memingo global compatible: se reutilizará; no se descargará otra copia."
  else
    say "El Memingo global no ejecuta el núcleo requerido; se usará la versión del proyecto."
  fi
fi
if [ "$USE_GLOBAL_MEMINGO" -eq 0 ]; then
  say "Descargando Memingo (solo porque no hay una versión global compatible)..."
  curl -fL --retry 3 "https://codeload.github.com/Reaccionador2Jeje/Memingo/tar.gz/refs/heads/feat/arch-aur-packaging" -o "$TMP/memingo.tgz" || fail "Descarga de Memingo fallida."
  mkdir "$TMP/memingo"
  tar -xzf "$TMP/memingo.tgz" -C "$TMP/memingo" --strip-components=1 || fail "Archivo de Memingo inválido."
  [ -f "$TMP/memingo/pyproject.toml" ] || fail "No se encontró el paquete Memingo."
fi

say "Preparando el entorno Python aislado..."
# Debian may have pip only in the system installation, while venv has no pip.
# Select an absolute system pip executable and target the temporary interpreter
# explicitly. Never invoke the old MemeCode venv's Python or pip.
PIP=""
for candidate in /usr/bin/pip3 /usr/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip; do
  if [ -x "$candidate" ]; then PIP="$candidate"; break; fi
done
[ -n "$PIP" ] || fail "No se encontró pip del sistema en /usr/bin o /usr/local/bin."
"$PIP" --version >/dev/null 2>&1 || fail "El pip del sistema no puede ejecutarse."
"$PYTHON" -m venv "$TMP/venv" || fail "No se pudo crear venv. En Debian instala el paquete mínimo python3-venv."
"$PIP" --python "$TMP/venv/bin/python" --disable-pip-version-check install "textual>=0.80,<2" || fail "Falló la instalación de la interfaz terminal usando pip del sistema."
if [ "$USE_GLOBAL_MEMINGO" -eq 0 ]; then
  "$PIP" --python "$TMP/venv/bin/python" --disable-pip-version-check install "$TMP/memingo" || fail "Falló la instalación de Memingo en el entorno privado."
  "$TMP/venv/bin/memingo" --help >/dev/null 2>&1 || fail "Memingo no quedó disponible en el entorno privado."
fi
"$TMP/venv/bin/python" -m py_compile "$TMP/app/runtime/agent.py" "$TMP/app/runtime/host_bridge.py" "$TMP/app/runtime/tui.py" "$TMP/app/neural/agent.py" "$TMP/app/neural/planner.py" || fail "Falló la comprobación de Python."
if [ "$USE_GLOBAL_MEMINGO" -eq 1 ]; then
  "$MEMINGO_BIN" --help >/dev/null 2>&1 || fail "El Memingo global dejó de estar disponible."
fi
mv "$TMP/venv" "$TMP/app/.venv"

# Do not touch the working installation until every download, dependency and
# syntax check has succeeded. Keep a rollback copy until the new tree is in place.
if [ -e "$APP_DIR" ]; then
  [ -d "$APP_DIR" ] && [ -f "$APP_DIR/runtime/agent.py" ] || fail "$APP_DIR existe y no parece una instalación de MemeCode."
  say "Reemplazando la instalación anterior (conservando rollback)..."
  mv "$APP_DIR" "$TMP/old-app"
fi
if ! mv "$TMP/app" "$APP_DIR"; then
  if [ -d "$TMP/old-app" ]; then mv "$TMP/old-app" "$APP_DIR"; fi
  fail "No se pudo activar la nueva instalación; se restauró la anterior."
fi

cat > "$BIN_DIR/memecode" <<'LAUNCHER'
#!/bin/sh
set -eu
APP_DIR="${MEMECODE_HOME:-$HOME/.local/share/memecode}"
PY="$APP_DIR/.venv/bin/python"
AGENT="$APP_DIR/runtime/agent.py"
[ -x "$PY" ] && [ -f "$AGENT" ] || { echo "MemeCode no está instalado." >&2; exit 1; }
case "${1:-}" in
  doctor)
    echo "MemeCode: instalación encontrada"
    "$PY" --version
    if command -v memingo >/dev/null 2>&1; then memingo --help >/dev/null 2>&1 && echo "Memingo del sistema: OK"; elif [ -x "$APP_DIR/.venv/bin/memingo" ]; then "$APP_DIR/.venv/bin/memingo" --help >/dev/null 2>&1 && echo "Memingo privado: OK"; else echo "Memingo: NO DISPONIBLE"; exit 1; fi
    "$PY" -m py_compile "$AGENT" "$APP_DIR/runtime/host_bridge.py" "$APP_DIR/runtime/tui.py" "$APP_DIR/neural/agent.py" "$APP_DIR/neural/planner.py" && echo "Python + TUI + Neural: OK"
    ;;
  setup) exec "$PY" "$AGENT" --setup ;;
  neural) shift; export PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}"; exec "$PY" -m neural.agent --workspace "$PWD" "$@" ;;
  update) exec sh "$APP_DIR/install.sh" update ;;
  uninstall) exec sh "$APP_DIR/install.sh" uninstall ;;
  help|-h|--help) echo "Uso: memecode [setup|doctor|neural|update|uninstall|tarea...]" ;;
  "") exec "$PY" "$AGENT" --workspace . --chat ;;
  *) exec "$PY" "$AGENT" "$@" ;;
esac
LAUNCHER
chmod +x "$BIN_DIR/memecode"

cat > "$BIN_DIR/memecode-neural" <<'NEURAL'
#!/bin/sh
set -eu
APP_DIR="${MEMECODE_HOME:-$HOME/.local/share/memecode}"
PY="$APP_DIR/.venv/bin/python"
[ -x "$PY" ] || { echo "MemeCode no está instalado." >&2; exit 1; }
export PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}"
exec "$PY" -m neural.agent --workspace "$PWD" "$@"
NEURAL
chmod +x "$BIN_DIR/memecode-neural"
# The installer is part of the downloaded source tree.
[ -f "$APP_DIR/install.sh" ] || fail "No se encontró install.sh en el código descargado."
say "Instalación completada. Ejecuta: memecode doctor"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *)
  if [ "$BIN_DIR" = "$HOME/.local/bin" ]; then
    for profile in "$HOME/.profile" "$HOME/.bashrc"; do
      touch "$profile"
      grep -Fq 'export PATH="$HOME/.local/bin:$PATH"' "$profile" || printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$profile"
    done
    say "Se añadió $BIN_DIR al PATH de futuras sesiones."
  else say "Añade $BIN_DIR a PATH."; fi ;;
esac
say "La API es opcional; configura el proveedor después con: memecode setup"
