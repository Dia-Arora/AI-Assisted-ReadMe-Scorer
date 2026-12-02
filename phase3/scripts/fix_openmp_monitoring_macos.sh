#!/bin/sh
# macOS only: make XGBoost and LightGBM load inside .venv-monitoring without Homebrew.
#
# NannyML imports FLAML -> XGBoost, and its DLE estimator uses LightGBM. Both wheels look
# for libomp.dylib in Homebrew folders. scikit-learn ships a libomp copy inside the venv,
# so (exactly like scripts/fix_lightgbm_macos.sh for the main venv) we add that folder to
# each library's rpath and re-sign it. Not needed on Linux/Docker or with `brew install libomp`.
# Re-run after reinstalling xgboost or lightgbm in .venv-monitoring.
# Usage (project root):  sh phase3/scripts/fix_openmp_monitoring_macos.sh
set -e
[ "$(uname)" = "Darwin" ] || { echo "Not macOS, nothing to do."; exit 0; }
PY=.venv-monitoring/bin/python
SITE=$($PY -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
OMP="$SITE/sklearn/.dylibs/libomp.dylib"
[ -f "$OMP" ] || { echo "scikit-learn's libomp not found: $OMP"; exit 1; }
for LIB in "$SITE/xgboost/lib/libxgboost.dylib" "$SITE/lightgbm/lib/lib_lightgbm.dylib"; do
  [ -f "$LIB" ] || continue
  if otool -l "$LIB" | grep -q "sklearn/.dylibs"; then echo "already fixed: $LIB"; continue; fi
  install_name_tool -add_rpath "@loader_path/../../sklearn/.dylibs" "$LIB"
  codesign --force --sign - "$LIB"
  echo "fixed: $LIB"
done
NML_DISABLE_USAGE_LOGGING=1 $PY -c "import xgboost, lightgbm, nannyml; print('nannyml', nannyml.__version__, 'loads OK')"
