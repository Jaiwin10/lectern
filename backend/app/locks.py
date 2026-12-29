"""Locks shared by parts of the app that don't import each other."""

import threading

# PDFium isn't thread-safe: two threads using it at once can crash the whole process.
# Every use in this process takes this lock.
PDFIUM = threading.Lock()
