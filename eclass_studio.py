#!/usr/bin/env python3
"""Lecture studio: log in, download, transcribe and read lectures as documents.

    venv/bin/python eclass_studio.py              # app window
    venv/bin/python eclass_studio.py --no-window  # print the local address instead
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "studio"))

import server as backend  # noqa: E402


def set_dock_icon():
    """Show the studio logo in the Dock instead of the Python icon (macOS)."""
    if sys.platform != "darwin":
        return
    from AppKit import NSApplication, NSImage
    from PyObjCTools import AppHelper

    image = NSImage.alloc().initWithContentsOfFile_(os.path.join(backend.WEB, "logo.png"))
    if image:
        AppHelper.callAfter(NSApplication.sharedApplication().setApplicationIconImage_, image)


def main():
    studio = backend.Studio()
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 0
    httpd, url = backend.serve(studio, port)
    studio.check_login()
    try:
        if "--no-window" in sys.argv:
            print(url, flush=True)
            while True:
                time.sleep(3600)
        else:
            import webview

            webview.create_window("강의 노트", url, width=1280, height=840, min_size=(900, 620),
                                  text_select=True, background_color="#F7F5F0")
            webview.start(set_dock_icon)
    except KeyboardInterrupt:
        pass
    finally:
        backend.shutdown(studio, httpd)


if __name__ == "__main__":
    main()
