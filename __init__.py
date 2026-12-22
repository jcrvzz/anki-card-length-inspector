"""
Card Length Inspector -- find notes with too many words/characters,
then open them in the Browser to shorten, or delete them.
"""

from aqt import gui_hooks, mw
from aqt.qt import QAction


def open_inspector(parent=None, query: str | None = None) -> None:
    from .inspector import InspectorDialog

    dlg = InspectorDialog(parent, query)
    dlg.show()
    if query is not None:
        dlg.scan()


def _setup_tools_menu() -> None:
    action = QAction("Card Length Inspector…", mw)
    action.triggered.connect(lambda: open_inspector(mw))
    mw.form.menuTools.addAction(action)


def _on_browser_menus_did_init(browser) -> None:
    action = QAction("Card Length Inspector…", browser)
    action.triggered.connect(
        lambda: open_inspector(browser, browser.current_search() or None)
    )
    browser.form.menu_Notes.addSeparator()
    browser.form.menu_Notes.addAction(action)


def _on_main_window_init() -> None:
    from . import inspector

    mw.app.focusChanged.connect(inspector.track_focus)


def _on_profile_will_close() -> None:
    from . import inspector

    inspector.close_all_inspectors()


_setup_tools_menu()
gui_hooks.browser_menus_did_init.append(_on_browser_menus_did_init)
gui_hooks.main_window_did_init.append(_on_main_window_init)
gui_hooks.profile_will_close.append(_on_profile_will_close)
