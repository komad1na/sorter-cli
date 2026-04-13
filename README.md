# Sorter CLI

A colorful, interactive CLI tool for organizing and analyzing files in any folder. Built with pure Python standard library — no dependencies required.

## Features

### Sort
- **By extension** — groups files into folders named after their extension, with total size appended (e.g. `pdf_12.4MB/`)
- **By date** — groups into `YYYY-MM/` folders based on modification time
- **By size** — groups into `small/` (<1MB), `medium/` (<100MB), `large/`
- **Dry run** — simulate sorting without moving anything
- **Undo** — reverse the last sort operation
- **Interactive selection** — pick which extensions to sort with a checkbox-style menu

### Analyze
- **Stats dashboard** — totals, top extensions by size, file age distribution (ASCII bar charts)
- **Find largest files** — top 20 files by size, recursively
- **Find duplicates** — detects identical files via size + MD5 hash, shows wasted space, optional bulk delete

### Clean
- **Delete by extension** — remove all files of selected types
- **Clean empty files/folders** — recursive scan and cleanup

## Usage

```bash
python sorter.py
```

Default target folder is `~/Downloads`. Use the **Change folder** menu option to switch to any other path.

## Requirements

- Python 3.8+
- Works on Windows, Linux, macOS
- No external packages

## Safety

- All destructive operations (delete, duplicate cleanup, empty cleaner) require typing `YES` to confirm
- Sort operations write an undo log (`.sorter_undo.json`) so the last sort can be reversed
- Files that already exist at the destination are skipped, never overwritten
