#!/bin/sh
# Make the LightGBM wheel load on macOS without Homebrew.
#
# LightGBM's macOS wheel looks for libomp.dylib in Homebrew/MacPorts folders.
# scikit-learn already ships a copy of libomp inside the virtualenv, so we add
# that folder to LightGBM's library search path (rpath) and re-sign the library.
#
# Not needed if you have Homebrew and ran `brew install libomp`.
# Re-run after every `pip install lightgbm` (reinstalling replaces the file).
# Usage (from the project root, venv active):  sh scripts/fix_lightgbm_macos.sh
set -e
[ "$(uname)" = "Darwin" ] || { echo "Not macOS, nothing to do."; exit 0; }
SITE=$(python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
LIB="$SITE/lightgbm/lib/lib_lightgbm.dylib"
OMP="$SITE/sklearn/.dylibs/libomp.dylib"
[ -f "$LIB" ] || { echo "LightGBM is not installed: $LIB"; exit 1; }
[ -f "$OMP" ] || { echo "scikit-learn's libomp not found: $OMP"; exit 1; }
if python -c "import lightgbm" 2>/dev/null; then
  echo "LightGBM already loads; nothing to do."; exit 0
fi
install_name_tool -add_rpath "@loader_path/../../sklearn/.dylibs" "$LIB"
codesign --force --sign - "$LIB"
python -c "import lightgbm; print('LightGBM', lightgbm.__version__, 'loads OK')"
