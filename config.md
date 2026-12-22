**Card Length Inspector**

- `default_search`: Anki search used when the inspector is opened from Tools (from the Browser, the Browser's current search is used instead).
- `note_type`: note type to scan, or `""` for all note types.
- `field`: field of that note type to measure, or `"All fields (combined)"`.
- `metric`: `"words"` or `"chars"`.
- `min_count`: only notes with at least this many words/chars are listed.
- `sync_browser`: when `true`, selecting a row selects that note in the Browser ("Sync with Browser" checkbox).

`note_type`, `field`, `metric` and `min_count` are updated automatically each time you press Scan.
