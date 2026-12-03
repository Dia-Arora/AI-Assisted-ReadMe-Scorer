"""MLflow helpers.

`mlflow.set_tracking_uri()` also writes the MLFLOW_TRACKING_URI environment variable, so
one call silently redirects every later MLflow call in the same process. `use_tracking_uri`
sets it for a block of code and then restores the previous value.
"""
import contextlib
import os


@contextlib.contextmanager
def use_tracking_uri(uri):
    import mlflow
    previous_env = os.environ.get("MLFLOW_TRACKING_URI")
    previous = mlflow.get_tracking_uri()
    mlflow.set_tracking_uri(uri)
    try:
        yield
    finally:
        mlflow.set_tracking_uri(previous)
        if previous_env is None:
            os.environ.pop("MLFLOW_TRACKING_URI", None)
        else:
            os.environ["MLFLOW_TRACKING_URI"] = previous_env
