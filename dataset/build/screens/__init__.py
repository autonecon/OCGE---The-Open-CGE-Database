"""Population screens for the staged build.

Each stage supplies its own screen module. The shared helpers in `common` are
the part later stages reuse: hit tables, the explanation join, and the
materiality test.
"""
# Package marker for the screen suites; screens/common.py holds the shared helpers.
