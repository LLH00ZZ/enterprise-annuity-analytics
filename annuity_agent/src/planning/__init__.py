"""Grounded annuity planning. Shared libraries are loaded from the copied tree only."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/x) for x in ('retrieval','analysis')]
import adapter
