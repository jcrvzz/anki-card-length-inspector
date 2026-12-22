# Card Length Inspector (Anki add-on)

Find notes that are too long, by **word** or **character** count, then shorten them in the Browser or delete them.

## Features
- Scan any Anki search (e.g. `deck:"My Deck"`) for notes with at least N words or characters.
- Pick a **note type**, then one of **its fields**, or measure all fields combined. The status line tells you how many notes of other types weren't scanned.
- HTML, images, `[sound:…]` tags and cloze markup are ignored, so `{{c1::cat::hint}}` counts as "cat".
- Results are sorted longest first, and you can hover a preview to see the full text.
- **Sync with Browser**: selecting a row selects that note in your open Browser, so you can edit it right away. This also works with add-ons that allow several Browser windows.
- Delete notes from the list. You can undo with Edit → Undo in the main window.
- The inspector is a normal window, so you can resize it, maximise it and snap it to the side of the screen.

## Usage
Open it from **Tools → Card Length Inspector…**, or from the Browser via **Notes → Card Length Inspector…**. When opened from the Browser, it uses the Browser's current search.

## Install
- **AnkiWeb:** Tools → Add-ons → Get Add-ons → paste code `1702323818` ([add-on page](https://ankiweb.net/shared/info/1702323818))
- **Manual:** copy this folder into your Anki add-ons folder, which you can find with Tools → Add-ons → View Files. Then restart Anki.

Tested on Anki 25.9.

## Config
See [config.md](config.md).

## License
MIT

## Other Anki tools by me

- [Card Pulse](https://github.com/jcrvzz/anki-card-pulse): an add-on that shows when you last saw a card and the interval it got, on the answer side.
- [Progressive Cloze](https://github.com/jcrvzz/anki-progressive-cloze): a cloze note type that reveals hints one letter at a time.
