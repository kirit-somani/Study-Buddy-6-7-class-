import os
import sys

# Ensure backend directory and project root are in sys.path for test execution
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(TESTS_DIR)
ROOT_DIR = os.path.dirname(BACKEND_DIR)

for p in [BACKEND_DIR, ROOT_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)
