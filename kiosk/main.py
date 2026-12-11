#!/usr/bin/env python3
"""
Entry point khởi chạy ứng dụng Edge Kiosk (PyQt5 + Face AI + PN532 RFID).
"""

import os
import sys

KIOSK_ROOT = os.path.dirname(os.path.abspath(__file__))
if KIOSK_ROOT not in sys.path:
    sys.path.insert(0, KIOSK_ROOT)

from ui.kiosk_app import main


if __name__ == "__main__":
    main()
