import hashlib
import json
import os
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

UNDO_LOG = ".sorter_undo.json"
NO_EXT_FOLDER = "no_extension"
HASH_CHUNK = 64 * 1024


class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{int(size)}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}PB"


def folder_size(p: Path) -> int:
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file():
                total += f.stat().st_size
        except OSError as e:
            warn(f"stat failed: {f} ({e})")
    return total


def file_hash(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        while chunk := fh.read(HASH_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def warn(msg: str) -> None:
    print(f"{C.DIM}[warn]{C.RESET} {msg}", file=sys.stderr)


def pause() -> None:
    input(f"{C.DIM}Press Enter to continue...{C.RESET}")


def empty_msg(title: str, message: str) -> None:
    header(title)
    print(f"{C.RED}{message}{C.RESET}\n")
    pause()


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def header(title: str) -> None:
    clear()
    bar = "═" * 56
    print(f"{C.CYAN}╔{bar}╗{C.RESET}")
    print(f"{C.CYAN}║{C.BOLD}{C.WHITE}{title.center(56)}{C.RESET}{C.CYAN}║{C.RESET}")
    print(f"{C.CYAN}╚{bar}╝{C.RESET}\n")


def scan(folder: Path) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = defaultdict(list)
    for entry in folder.iterdir():
        if entry.is_file() and entry.name != UNDO_LOG:
            ext = entry.suffix.lower().lstrip(".") or NO_EXT_FOLDER
            groups[ext].append(entry)
    return dict(sorted(groups.items()))


def choose_folder(current: Path) -> Path:
    header("CHANGE FOLDER")
    print(f"{C.DIM}Current:{C.RESET} {C.YELLOW}{current}{C.RESET}\n")
    print(f"{C.DIM}Enter new path (Enter = keep current):{C.RESET}")
    raw = input(f"{C.GREEN}> {C.RESET}").strip().strip('"')
    if not raw:
        return current
    p = Path(raw).expanduser()
    if not p.exists() or not p.is_dir():
        print(f"{C.RED}Folder does not exist.{C.RESET}")
        pause()
        return current
    return p


def preview(folder: Path) -> None:
    header("FILE PREVIEW")
    print(f"{C.DIM}Folder:{C.RESET} {C.YELLOW}{folder}{C.RESET}\n")
    groups = scan(folder)
    if not groups:
        print(f"{C.RED}No files found.{C.RESET}")
    else:
        for ext, files in groups.items():
            print(f"  {C.MAGENTA}.{ext}{C.RESET} {C.DIM}({len(files)}){C.RESET}")
    print()
    pause()


def select_extensions(groups: dict[str, list[Path]]) -> list[str]:
    exts = list(groups.keys())
    selected = set(exts)  # default: all selected

    while True:
        header("SELECT EXTENSIONS")
        for i, ext in enumerate(exts, 1):
            mark = f"{C.GREEN}[x]{C.RESET}" if ext in selected else f"{C.DIM}[ ]{C.RESET}"
            count = len(groups[ext])
            print(f"  {mark} {C.CYAN}{i:>2}.{C.RESET} {C.MAGENTA}.{ext}{C.RESET} {C.DIM}({count} files){C.RESET}")
        print(f"\n{C.DIM}Commands:{C.RESET}")
        print(f"  {C.CYAN}1 2 3{C.RESET}     toggle by number (space or comma separated)")
        print(f"  {C.CYAN}all{C.RESET}       select all")
        print(f"  {C.CYAN}none{C.RESET}      clear selection")
        print(f"  {C.CYAN}done{C.RESET}      confirm and continue")
        print(f"  {C.CYAN}cancel{C.RESET}    go back\n")
        raw = input(f"{C.GREEN}> {C.RESET}").strip().lower()
        if raw in ("done", "d", ""):
            return [e for e in exts if e in selected]
        if raw in ("cancel", "q"):
            return []
        if raw in ("all", "a"):
            selected = set(exts)
            continue
        if raw in ("none", "n"):
            selected = set()
            continue
        for part in raw.replace(",", " ").split():
            if part.isdigit():
                idx = int(part) - 1
                if 0 <= idx < len(exts):
                    ext = exts[idx]
                    if ext in selected:
                        selected.remove(ext)
                    else:
                        selected.add(ext)


def write_undo_log(folder: Path, move_log: list[dict[str, str]]) -> None:
    if not move_log:
        return
    try:
        (folder / UNDO_LOG).write_text(json.dumps(move_log, indent=2))
    except OSError as e:
        warn(f"could not write undo log: {e}")


def sort_files(folder: Path, dry_run: bool) -> None:
    groups = scan(folder)
    if not groups:
        empty_msg("SORT", "No files to sort.")
        return

    chosen = select_extensions(groups)
    if not chosen:
        return

    header("DRY RUN" if dry_run else "SORTING")
    print(f"{C.DIM}Folder:{C.RESET} {C.YELLOW}{folder}{C.RESET}\n")
    moved = 0
    move_log: list[dict[str, str]] = []
    created_targets: list[tuple[str, Path]] = []

    for ext in chosen:
        target = folder / ext
        print(f"{C.CYAN}→ .{ext}{C.RESET} {C.DIM}to {target.name}/{C.RESET}")
        if not dry_run:
            target.mkdir(exist_ok=True)
            created_targets.append((ext, target))
        for f in groups[ext]:
            dest = target / f.name
            if dry_run:
                print(f"  {C.DIM}[dry]{C.RESET} {f.name}")
                continue
            if dest.exists():
                print(f"  {C.YELLOW}skip{C.RESET} {f.name} {C.DIM}(already exists){C.RESET}")
                continue
            try:
                shutil.move(str(f), str(dest))
            except OSError as e:
                print(f"  {C.RED}fail{C.RESET} {f.name} {C.DIM}({e}){C.RESET}")
                continue
            move_log.append({"src": str(f), "dest": str(dest)})
            moved += 1
            print(f"  {C.GREEN}✓{C.RESET} {f.name}")

    if not dry_run and created_targets:
        print()
        for ext, target in created_targets:
            size = folder_size(target)
            new_name = f"{ext}_{human_size(size)}"
            new_path = folder / new_name
            if new_path.exists() and new_path != target:
                print(f"  {C.YELLOW}skip rename{C.RESET} {target.name} {C.DIM}({new_name} exists){C.RESET}")
                continue
            try:
                target.rename(new_path)
            except OSError as e:
                print(f"  {C.RED}rename fail{C.RESET} {target.name} {C.DIM}({e}){C.RESET}")
                continue
            print(f"  {C.MAGENTA}⤷{C.RESET} {target.name} → {C.BOLD}{new_name}{C.RESET}")
            # Update undo log entries to point at the renamed folder
            target_str = str(target)
            new_target_str = str(new_path)
            for entry in move_log:
                if entry["dest"].startswith(target_str + os.sep):
                    entry["dest"] = new_target_str + entry["dest"][len(target_str):]

    if not dry_run:
        write_undo_log(folder, move_log)

    print()
    if dry_run:
        print(f"{C.YELLOW}Dry run — nothing was moved.{C.RESET}")
    else:
        print(f"{C.GREEN}Moved {moved} files.{C.RESET}")
    print()
    pause()


def delete_files(folder: Path) -> None:
    groups = scan(folder)
    if not groups:
        empty_msg("DELETE", "No files found.")
        return

    chosen = select_extensions(groups)
    if not chosen:
        return

    header("DELETE FILES")
    print(f"{C.DIM}Folder:{C.RESET} {C.YELLOW}{folder}{C.RESET}\n")
    total = sum(len(groups[e]) for e in chosen)
    for ext in chosen:
        print(f"  {C.RED}.{ext}{C.RESET} {C.DIM}({len(groups[ext])} files){C.RESET}")
    print()
    print(f"{C.RED}{C.BOLD}WARNING:{C.RESET} you are about to delete {C.RED}{total}{C.RESET} files. This cannot be undone!")
    confirm = input(f"{C.YELLOW}Type 'YES' to confirm: {C.RESET}").strip()
    if confirm != "YES":
        print(f"{C.DIM}Cancelled.{C.RESET}")
        pause()
        return

    deleted = 0
    for ext in chosen:
        for f in groups[ext]:
            try:
                f.unlink()
                print(f"  {C.GREEN}✓{C.RESET} {f.name}")
                deleted += 1
            except OSError as e:
                print(f"  {C.RED}✗{C.RESET} {f.name} {C.DIM}({e}){C.RESET}")
    print()
    print(f"{C.GREEN}Deleted {deleted} files.{C.RESET}\n")
    pause()


def delete_folders(folder: Path) -> None:
    subs = sorted([d for d in folder.iterdir() if d.is_dir()])
    if not subs:
        empty_msg("DELETE FOLDERS", "No subfolders found.")
        return

    selected: set[int] = set()
    while True:
        header("DELETE FOLDERS")
        for i, d in enumerate(subs, 1):
            mark = f"{C.GREEN}[x]{C.RESET}" if i - 1 in selected else f"{C.DIM}[ ]{C.RESET}"
            try:
                size = folder_size(d)
                count = sum(1 for f in d.rglob("*") if f.is_file())
                info = f"{C.DIM}({count} files, {human_size(size)}){C.RESET}"
            except OSError:
                info = f"{C.DIM}(unreadable){C.RESET}"
            print(f"  {mark} {C.CYAN}{i:>2}.{C.RESET} {C.YELLOW}{d.name}/{C.RESET} {info}")
        print(f"\n{C.DIM}Commands:{C.RESET}")
        print(f"  {C.CYAN}1 2 3{C.RESET}     toggle by number (space or comma separated)")
        print(f"  {C.CYAN}all{C.RESET}       select all")
        print(f"  {C.CYAN}none{C.RESET}      clear selection")
        print(f"  {C.CYAN}done{C.RESET}      confirm and continue")
        print(f"  {C.CYAN}cancel{C.RESET}    go back\n")
        raw = input(f"{C.GREEN}> {C.RESET}").strip().lower()
        if raw in ("cancel", "q"):
            return
        if raw in ("done", "d", ""):
            break
        if raw in ("all", "a"):
            selected = set(range(len(subs)))
            continue
        if raw in ("none", "n"):
            selected = set()
            continue
        for part in raw.replace(",", " ").split():
            if part.isdigit():
                idx = int(part) - 1
                if 0 <= idx < len(subs):
                    if idx in selected:
                        selected.remove(idx)
                    else:
                        selected.add(idx)

    chosen = [subs[i] for i in sorted(selected)]
    if not chosen:
        return

    header("DELETE FOLDERS")
    total_files = 0
    total_size = 0
    for d in chosen:
        try:
            total_size += folder_size(d)
            total_files += sum(1 for f in d.rglob("*") if f.is_file())
        except OSError as e:
            warn(f"count failed: {d} ({e})")
        print(f"  {C.RED}{d.name}/{C.RESET}")
    print()
    print(f"{C.RED}{C.BOLD}WARNING:{C.RESET} deleting {C.RED}{len(chosen)}{C.RESET} folders "
          f"({total_files} files, {human_size(total_size)}). This cannot be undone!")
    confirm = input(f"{C.YELLOW}Type 'YES' to confirm: {C.RESET}").strip()
    if confirm != "YES":
        print(f"{C.DIM}Cancelled.{C.RESET}")
        pause()
        return

    deleted = 0
    for d in chosen:
        try:
            shutil.rmtree(d)
            print(f"  {C.GREEN}✓{C.RESET} {d.name}/")
            deleted += 1
        except OSError as e:
            print(f"  {C.RED}✗{C.RESET} {d.name}/ {C.DIM}({e}){C.RESET}")
    print(f"\n{C.GREEN}Deleted {deleted} folders.{C.RESET}\n")
    pause()


def find_duplicates(folder: Path) -> None:
    header("DUPLICATE FINDER")
    print(f"{C.DIM}Scanning...{C.RESET}\n")
    by_size: dict[int, list[Path]] = defaultdict(list)
    for f in folder.rglob("*"):
        try:
            if f.is_file() and f.name != UNDO_LOG:
                by_size[f.stat().st_size].append(f)
        except OSError as e:
            warn(f"stat failed: {f} ({e})")

    dupes: list[tuple[int, list[Path]]] = []
    for size, files in by_size.items():
        if len(files) < 2 or size == 0:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for f in files:
            try:
                by_hash[file_hash(f)].append(f)
            except OSError as e:
                warn(f"hash failed: {f} ({e})")
        for group in by_hash.values():
            if len(group) > 1:
                dupes.append((size, group))

    if not dupes:
        print(f"{C.GREEN}No duplicates found.{C.RESET}\n")
        pause()
        return

    total_waste = 0
    for i, (size, group) in enumerate(dupes, 1):
        waste = size * (len(group) - 1)
        total_waste += waste
        print(f"{C.CYAN}Group {i}{C.RESET} {C.DIM}({human_size(size)} each, {human_size(waste)} wasted){C.RESET}")
        for j, f in enumerate(group):
            tag = f"{C.GREEN}[keep]{C.RESET}" if j == 0 else f"{C.RED}[dup]{C.RESET} "
            print(f"  {tag} {f.relative_to(folder)}")
        print()

    print(f"{C.YELLOW}Total wasted:{C.RESET} {C.BOLD}{human_size(total_waste)}{C.RESET}")
    print(f"\n{C.DIM}Delete all duplicates (keep first in each group)?{C.RESET}")
    confirm = input(f"{C.YELLOW}Type 'YES' to delete: {C.RESET}").strip()
    if confirm == "YES":
        deleted = 0
        for _, group in dupes:
            for f in group[1:]:
                try:
                    f.unlink()
                    deleted += 1
                except OSError as e:
                    warn(f"delete failed: {f} ({e})")
        print(f"{C.GREEN}Deleted {deleted} duplicates.{C.RESET}")
    else:
        print(f"{C.DIM}Cancelled.{C.RESET}")
    print()
    pause()


def _bucket_sort(folder: Path, title: str, bucket_for) -> None:
    header(title)
    files = [f for f in folder.iterdir() if f.is_file() and f.name != UNDO_LOG]
    if not files:
        print(f"{C.RED}No files.{C.RESET}\n")
        pause()
        return

    move_log: list[dict[str, str]] = []
    for f in files:
        try:
            bucket = bucket_for(f)
        except OSError as e:
            warn(f"stat failed: {f} ({e})")
            continue
        target = folder / bucket
        target.mkdir(exist_ok=True)
        dest = target / f.name
        if dest.exists():
            print(f"  {C.YELLOW}skip{C.RESET} {f.name}")
            continue
        try:
            shutil.move(str(f), str(dest))
        except OSError as e:
            print(f"  {C.RED}fail{C.RESET} {f.name} {C.DIM}({e}){C.RESET}")
            continue
        move_log.append({"src": str(f), "dest": str(dest)})
        print(f"  {C.GREEN}✓{C.RESET} {f.name} {C.DIM}→ {bucket}/{C.RESET}")

    write_undo_log(folder, move_log)
    print(f"\n{C.GREEN}Moved {len(move_log)} files.{C.RESET}\n")
    pause()


def sort_by_date(folder: Path) -> None:
    def bucket_for(f: Path) -> str:
        return datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m")
    _bucket_sort(folder, "SORT BY DATE", bucket_for)


def sort_by_size(folder: Path) -> None:
    def bucket_for(f: Path) -> str:
        size = f.stat().st_size
        if size < 1024 * 1024:
            return "small"
        if size < 100 * 1024 * 1024:
            return "medium"
        return "large"
    _bucket_sort(folder, "SORT BY SIZE", bucket_for)


def clean_empty(folder: Path) -> None:
    header("EMPTY CLEANER")
    empty_files: list[Path] = []
    empty_dirs: list[Path] = []

    # Single bottom-up walk — safer for ordered deletion
    for dirpath, _dirnames, filenames in os.walk(folder, topdown=False):
        d = Path(dirpath)
        for name in filenames:
            if name == UNDO_LOG:
                continue
            fp = d / name
            try:
                if fp.stat().st_size == 0:
                    empty_files.append(fp)
            except OSError as e:
                warn(f"stat failed: {fp} ({e})")
        if d == folder:
            continue
        try:
            if not any(d.iterdir()):
                empty_dirs.append(d)
        except OSError as e:
            warn(f"iterdir failed: {d} ({e})")

    if not empty_files and not empty_dirs:
        print(f"{C.GREEN}Nothing to clean.{C.RESET}\n")
        pause()
        return

    print(f"{C.YELLOW}Empty files:{C.RESET} {len(empty_files)}")
    for f in empty_files[:10]:
        print(f"  {C.DIM}{f.relative_to(folder)}{C.RESET}")
    if len(empty_files) > 10:
        print(f"  {C.DIM}... and {len(empty_files) - 10} more{C.RESET}")
    print(f"\n{C.YELLOW}Empty folders:{C.RESET} {len(empty_dirs)}")
    for d in empty_dirs[:10]:
        print(f"  {C.DIM}{d.relative_to(folder)}/{C.RESET}")
    if len(empty_dirs) > 10:
        print(f"  {C.DIM}... and {len(empty_dirs) - 10} more{C.RESET}")

    confirm = input(f"\n{C.YELLOW}Type 'YES' to delete all: {C.RESET}").strip()
    if confirm != "YES":
        print(f"{C.DIM}Cancelled.{C.RESET}")
        pause()
        return

    d_files = 0
    for f in empty_files:
        try:
            f.unlink()
            d_files += 1
        except OSError as e:
            warn(f"delete failed: {f} ({e})")
    d_dirs = 0
    for d in empty_dirs:
        try:
            d.rmdir()
            d_dirs += 1
        except OSError as e:
            warn(f"rmdir failed: {d} ({e})")
    print(f"\n{C.GREEN}Deleted {d_files} files, {d_dirs} folders.{C.RESET}\n")
    pause()


def undo_last(folder: Path) -> None:
    header("UNDO LAST SORT")
    log_path = folder / UNDO_LOG
    if not log_path.exists():
        print(f"{C.RED}No undo log found.{C.RESET}\n")
        pause()
        return

    try:
        moves = json.loads(log_path.read_text())
    except (OSError, json.JSONDecodeError):
        print(f"{C.RED}Undo log is corrupted.{C.RESET}\n")
        pause()
        return

    print(f"{C.DIM}Will restore {len(moves)} files to original locations.{C.RESET}\n")
    confirm = input(f"{C.YELLOW}Type 'YES' to undo: {C.RESET}").strip()
    if confirm != "YES":
        return

    restored = 0
    touched_dirs: set[Path] = set()
    for m in moves:
        src, dest = Path(m["src"]), Path(m["dest"])
        if not dest.exists():
            print(f"  {C.YELLOW}miss{C.RESET} {dest.name}")
            continue
        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(src))
            touched_dirs.add(dest.parent)
            restored += 1
            print(f"  {C.GREEN}✓{C.RESET} {src.name}")
        except OSError as e:
            print(f"  {C.RED}✗{C.RESET} {dest.name} {C.DIM}({e}){C.RESET}")

    for d in touched_dirs:
        try:
            if d.exists() and not any(d.iterdir()):
                d.rmdir()
        except OSError as e:
            warn(f"rmdir failed: {d} ({e})")

    try:
        log_path.unlink()
    except OSError as e:
        warn(f"unlink log failed: {e}")
    print(f"\n{C.GREEN}Restored {restored} files.{C.RESET}\n")
    pause()


def find_large(folder: Path) -> None:
    header("LARGEST FILES")
    print(f"{C.DIM}Scanning recursively...{C.RESET}\n")
    entries: list[tuple[int, Path]] = []
    for f in folder.rglob("*"):
        try:
            if f.is_file() and f.name != UNDO_LOG:
                entries.append((f.stat().st_size, f))
        except OSError as e:
            warn(f"stat failed: {f} ({e})")
    entries.sort(reverse=True, key=lambda x: x[0])
    top = entries[:20]
    if not top:
        print(f"{C.RED}No files found.{C.RESET}\n")
    else:
        for i, (size, f) in enumerate(top, 1):
            rel = f.relative_to(folder)
            print(f"  {C.CYAN}{i:>2}.{C.RESET} {C.YELLOW}{human_size(size):>10}{C.RESET}  {rel}")
    print()
    pause()


def stats_dashboard(folder: Path) -> None:
    header("STATS DASHBOARD")
    entries: list[tuple[Path, os.stat_result]] = []
    for f in folder.rglob("*"):
        try:
            if f.is_file() and f.name != UNDO_LOG:
                entries.append((f, f.stat()))
        except OSError as e:
            warn(f"stat failed: {f} ({e})")

    if not entries:
        print(f"{C.RED}No files.{C.RESET}\n")
        pause()
        return

    total_size = sum(st.st_size for _, st in entries)
    total_files = len(entries)
    print(f"{C.DIM}Total files:{C.RESET} {C.BOLD}{total_files}{C.RESET}")
    print(f"{C.DIM}Total size:{C.RESET}  {C.BOLD}{human_size(total_size)}{C.RESET}\n")

    by_ext: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for f, st in entries:
        ext = f.suffix.lower().lstrip(".") or NO_EXT_FOLDER
        by_ext[ext][0] += 1
        by_ext[ext][1] += st.st_size
    ranked = sorted(by_ext.items(), key=lambda x: x[1][1], reverse=True)[:10]
    max_size = max(v[1] for _, v in ranked) or 1

    print(f"{C.BOLD}By extension (top 10 by size){C.RESET}")
    for ext, (count, size) in ranked:
        bar_len = int(30 * size / max_size)
        bar = f"{C.CYAN}{'█' * bar_len}{C.RESET}"
        print(f"  {C.MAGENTA}.{ext:<10}{C.RESET} {bar} {C.DIM}{count} files, {human_size(size)}{C.RESET}")

    now = datetime.now().timestamp()
    buckets = {"<1d": 0, "<1w": 0, "<1m": 0, "<1y": 0, "older": 0}
    for _, st in entries:
        age = now - st.st_mtime
        if age < 86400:
            buckets["<1d"] += 1
        elif age < 604800:
            buckets["<1w"] += 1
        elif age < 2592000:
            buckets["<1m"] += 1
        elif age < 31536000:
            buckets["<1y"] += 1
        else:
            buckets["older"] += 1

    max_b = max(buckets.values()) or 1
    print(f"\n{C.BOLD}By age{C.RESET}")
    for label, count in buckets.items():
        bar_len = int(30 * count / max_b)
        bar = f"{C.GREEN}{'█' * bar_len}{C.RESET}"
        print(f"  {label:<6} {bar} {C.DIM}{count}{C.RESET}")
    print()
    pause()


def main() -> None:
    if os.name == "nt":
        os.system("")
    folder = Path.home() / "Downloads"
    if not folder.exists():
        folder = Path.cwd()

    while True:
        header("FILE SORTER")
        print(f"  {C.DIM}Folder:{C.RESET} {C.YELLOW}{folder}{C.RESET}\n")
        print(f"  {C.BOLD}Sort{C.RESET}")
        print(f"   {C.CYAN} 1.{C.RESET} Preview files")
        print(f"   {C.CYAN} 2.{C.RESET} Sort by extension")
        print(f"   {C.CYAN} 3.{C.RESET} Sort by date {C.DIM}(YYYY-MM){C.RESET}")
        print(f"   {C.CYAN} 4.{C.RESET} Sort by size {C.DIM}(small/medium/large){C.RESET}")
        print(f"   {C.CYAN} 5.{C.RESET} Dry run {C.DIM}(simulate extension sort){C.RESET}")
        print(f"   {C.CYAN} 6.{C.RESET} Undo last sort")
        print(f"  {C.BOLD}Analyze{C.RESET}")
        print(f"   {C.CYAN} 7.{C.RESET} Stats dashboard")
        print(f"   {C.CYAN} 8.{C.RESET} Find largest files")
        print(f"   {C.CYAN} 9.{C.RESET} Find duplicates")
        print(f"  {C.BOLD}Clean{C.RESET}")
        print(f"   {C.CYAN}10.{C.RESET} {C.RED}Delete by extension{C.RESET}")
        print(f"   {C.CYAN}11.{C.RESET} {C.RED}Delete subfolders{C.RESET}")
        print(f"   {C.CYAN}12.{C.RESET} {C.RED}Clean empty files/folders{C.RESET}")
        print(f"  {C.BOLD}Other{C.RESET}")
        print(f"   {C.CYAN}13.{C.RESET} Change folder")
        print(f"   {C.CYAN} 0.{C.RESET} Exit\n")
        choice = input(f"{C.GREEN}> {C.RESET}").strip()

        if choice == "1":
            preview(folder)
        elif choice == "2":
            sort_files(folder, dry_run=False)
        elif choice == "3":
            sort_by_date(folder)
        elif choice == "4":
            sort_by_size(folder)
        elif choice == "5":
            sort_files(folder, dry_run=True)
        elif choice == "6":
            undo_last(folder)
        elif choice == "7":
            stats_dashboard(folder)
        elif choice == "8":
            find_large(folder)
        elif choice == "9":
            find_duplicates(folder)
        elif choice == "10":
            delete_files(folder)
        elif choice == "11":
            delete_folders(folder)
        elif choice == "12":
            clean_empty(folder)
        elif choice == "13":
            folder = choose_folder(folder)
        elif choice == "0":
            print(f"{C.CYAN}Goodbye!{C.RESET}")
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{C.YELLOW}Interrupted.{C.RESET}")
