#!/usr/bin/env python3
"""Gowesan v2 — Production entry point."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import create_app
application = create_app()
if __name__ == "__main__":
    application.run(host="127.0.0.1", port=5000, debug=False)
