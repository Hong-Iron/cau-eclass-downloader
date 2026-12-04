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
    studio.check_update()   # every start
    studio.add_slide_text()  # documents made before slide text existed
    try:
        if "--no-window" in sys.argv:
            print(url, flush=True)
            while True:
                time.sleep(3600)
        else:
            import webview

            window = webview.create_window("강의 노트", url, width=1280, height=840, min_size=(900, 620),
                                           text_select=True, background_color="#F6F3EC")

            def closing():
                # ask only while a lecture is being downloaded or turned into a document
                window.confirm_close = studio.busy() or bool(studio.queue)

            window.events.closing += closing
            webview.start(set_dock_icon, localization={
                "global.quitConfirmation": "강의를 받거나 문서를 만드는 중입니다. 창을 닫으면 작업이 멈춥니다. 닫을까요?",
                "global.quit": "닫기", "global.cancel": "계속 작업"})
    except KeyboardInterrupt:
        pass
    finally:
        backend.shutdown(studio, httpd)


if __name__ == "__main__":
    main()
