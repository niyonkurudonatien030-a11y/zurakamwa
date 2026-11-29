"""AmataShield backend package.

Layout tolerance: the intended layout keeps routes/, services/ and ai/ INSIDE backend/. If they were uploaded to the
repository root instead (easy to do from a phone), Python is told to look there too, so the app still starts.
"""
import os as _os

_here = _os.path.dirname(_os.path.abspath(__file__))
_root = _os.path.dirname(_here)
if any(not _os.path.isdir(_os.path.join(_here, _d)) and _os.path.isdir(_os.path.join(_root, _d)) for _d in ("routes", "services", "ai")):
    __path__.append(_root)  # makes `backend.routes` resolve to <repo>/routes when it is not inside backend/
