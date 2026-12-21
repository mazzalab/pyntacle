"""Cairo for igraph's figures on macOS, when Pyntacle is installed with pip.

pip installs cairocffi, which finds the cairo library with
``ctypes.util.find_library``. On macOS that searches only ~/lib,
/usr/local/lib, /lib and /usr/lib (``ctypes.macholib.dyld``), so it misses the
cairo of Homebrew on Apple silicon (/opt/homebrew/lib) and of MacPorts
(/opt/local/lib). igraph looks for cairo once, when it is imported, so the
library has to be loaded before igraph is.
"""
import os

PREFIXES = ("/opt/homebrew/lib", "/opt/local/lib")
DEFAULT_FALLBACK = (os.path.expanduser("~/lib"), "/usr/local/lib", "/lib", "/usr/lib")


def load_macos_cairo():
    """Import pycairo or, failing that, cairocffi with the Homebrew and MacPorts
    library folders added to the search. Does nothing when neither loads."""
    try:
        import cairo  # noqa: F401  (pycairo, as in the conda environment)
        return
    except ImportError:
        pass
    prefixes = [p for p in PREFIXES if os.path.isdir(p)]
    if not prefixes:
        return
    key = "DYLD_FALLBACK_LIBRARY_PATH"
    saved = os.environ.get(key)
    # ctypes reads the variable at each search, and drops its defaults when it is set
    os.environ[key] = ":".join(list(saved.split(":") if saved else DEFAULT_FALLBACK) + prefixes)
    try:
        import cairocffi  # noqa: F401
    except (ImportError, OSError):
        pass
    finally:
        if saved is None:
            del os.environ[key]
        else:
            os.environ[key] = saved
