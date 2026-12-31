"""papershelf: a searchable library built from a folder of PDFs."""
__version__ = "2.27.0"
ENGINE = 1          # one more when the packages, Python or Tesseract change: a small update is then not enough

import sys as _sys

if _sys.platform == "win32":
    from .desk import quiet as _quiet
    _quiet()
