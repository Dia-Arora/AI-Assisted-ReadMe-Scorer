"""Optional LightGBM import.

LightGBM's macOS wheels need the OpenMP runtime (libomp). If it cannot be loaded,
the pipeline keeps working without LightGBM and records why. See
scripts/fix_lightgbm_macos.sh and the README for the fix.
"""
try:
    import lightgbm  # noqa: F401
    from lightgbm import LGBMClassifier, LGBMRegressor

    LIGHTGBM_ERROR = None
except Exception as e:  # ImportError, or OSError when libomp is missing
    LGBMClassifier = LGBMRegressor = None
    LIGHTGBM_ERROR = f"{type(e).__name__}: {str(e).splitlines()[0]}"


def lightgbm_available():
    return LIGHTGBM_ERROR is None


def lightgbm_settings(seed):
    """Fixed settings shared by every LightGBM model (reproducible, quiet)."""
    return dict(random_state=seed, n_jobs=1, deterministic=True, force_col_wise=True,
                min_child_samples=10, verbose=-1)
