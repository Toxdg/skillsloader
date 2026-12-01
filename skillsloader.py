#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
skillsloader - CLI to synchronize skills from a global repository into any project directory.

Run it from any project folder in CMD/terminal:
    python skillsloader.py
    python skillsloader.py --claude        # use .claude/skills instead of .agents/skills

Requirements: only Python (standard library). No external packages.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Set, Dict

# ---------------------------------------------------------------------------
# Configuration (change paths or set SKILLS_GLOBAL_DIRS env var)
# Path separator: ; (e.g. D:\repo1;D:\repo2)
# ---------------------------------------------------------------------------
def _parse_dirs_from_env(env_value: Optional[str], default: str) -> List[Path]:
    """Parses a list of paths from environment variable or default value.
    Separator: ; (semicolon) – on Windows we don't split on :, because it's a drive letter.
    Empty fragments are ignored.
    """
    raw = env_value if env_value else default
    parts = [p.strip() for p in raw.split(";")]
    dirs: List[Path] = []
    for p in parts:
        if p:
            dirs.append(Path(p))
    return dirs


GLOBAL_SKILLS_DIRS = _parse_dirs_from_env(
    os.environ.get("SKILLS_GLOBAL_DIRS"),
    r"D:\projekty\gemini-agent-skills",
)

DEFAULT_TARGET_DIR = ".agents/skills"   # default target directory in project
CLAUDE_TARGET_DIR = ".claude/skills"    # when --claude is passed
SKILL_FILENAME = "SKILL.md"

# ---------------------------------------------------------------------------
# Favorite skills (favorites) – stored in a file next to the script
# ---------------------------------------------------------------------------
FAVORITES_FILE = Path(__file__).resolve().parent / "favorites.json"


@dataclass
class Skill:
    key: str          # skill folder name (identifier)
    name: str         # display name (from frontmatter or folder name)
    description: str  # description (from frontmatter, may be empty)
    source: Path      # path to skill folder in global repository


# ---------------------------------------------------------------------------
# YAML frontmatter parsing (no external dependencies)
# ---------------------------------------------------------------------------
def _parse_frontmatter(text: str) -> Dict[str, str]:
    """Extract key/value pairs from the --- ... --- block at the start of a file.

    Supports simple keys and YAML block scalars (description: > / |)
    with wrapped multi-line descriptions.
    """
    data: Dict[str, str] = {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return data
    i = 1
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped == "---":
            break
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            # Block scalar (| or >) or empty value with indented continuation
            if value in (">", "|", ""):
                collected: List[str] = []
                i += 1
                while i < len(lines):
                    cont = lines[i]
                    if cont.strip() == "---":
                        break
                    if cont.startswith(" ") or cont.startswith("\t"):
                        collected.append(cont)
                    else:
                        break
                    i += 1
                data[key] = "\n".join(collected)
                continue  # i is already incremented
            data[key] = value
        i += 1
    return data


def load_skills(global_dirs: List[Path]) -> List[Skill]:
    """Return a list of available skills from all provided repositories.

    Searches recursively for SKILL.md files (base.rglob) in each repository –
    every folder containing such a file is a separate skill, even if deeply
    nested (e.g. .gemini/skills/api-designer/SKILL.md). This also handles a
    "messy" layout with scattered subfolders.

    If the same key (folder name) appears in multiple repositories,
    the first one found is used (others are skipped as duplicates).
    """
    skills: List[Skill] = []
    seen: Set[str] = set()
    for base in global_dirs:
        if not base.is_dir():
            continue
        for md in sorted(base.rglob(SKILL_FILENAME), key=lambda p: str(p).lower()):
            if not md.is_file():
                continue
            skill_dir = md.parent
            key = skill_dir.name
            if key in seen:
                # Same folder name already found in another repository –
                # skip duplicate, because skills land in one flat target dir.
                continue
            seen.add(key)
            name = key
            description = ""
            try:
                text = md.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            front = _parse_frontmatter(text)
            if front.get("name"):
                name = front["name"]
            description = front.get("description", "")
            skills.append(
                Skill(key=key, name=name, description=description, source=skill_dir)
            )
    return skills


def load_favorites(path: Path = FAVORITES_FILE) -> Set[str]:
    """Load the set of favorite skill keys from a JSON file."""
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return {str(x) for x in data}
    except (OSError, ValueError):
        pass
    return set()


def save_favorites(favs: Set[str], path: Path = FAVORITES_FILE) -> None:
    """Save the set of favorite skill keys to a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(sorted(favs), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def installed_names(target_dir: Path) -> Set[str]:
    """Return names of skill folders already present in the project."""
    names: Set[str] = set()
    if not target_dir.is_dir():
        return names
    for child in target_dir.iterdir():
        if child.is_dir():
            names.add(child.name)
    return names


# ---------------------------------------------------------------------------
# Key input (cross-platform: Windows + POSIX), stdlib only
# ---------------------------------------------------------------------------
if os.name == "nt":
    import msvcrt  # type: ignore
else:
    import select  # type: ignore
    import termios  # type: ignore
    import tty  # type: ignore


def _read_key() -> Optional[str]:
    """Read a single key. Returns key name or None."""
    if os.name == "nt":
        ch = msvcrt.getch()
        if ch in (b"\x00", b"\xe0"):
            ch2 = msvcrt.getch()
            special = {
                b"H": "up", b"P": "down", b"K": "left", b"M": "right",
                b"I": "page_up", b"Q": "page_down",
                b"G": "home", b"O": "end",
            }
            return special.get(ch2, "arrow")
        if ch == b"\x03":
            return "ctrl_c"
        if ch == b"\x08":
            return "backspace"
        if ch in (b"\r", b"\n"):
            return "enter"
        if ch == b" ":
            return "space"
        if ch == b"\x1b":
            return "esc"
        return ch.decode("utf-8", "replace")

    # POSIX: stdin should be in cbreak mode (set by _raw_mode)
    if select.select([sys.stdin], [], [], None)[0]:
        ch = sys.stdin.read(1)
    else:
        return None
    if ch == "\x1b":
        rest = ""
        while select.select([sys.stdin], [], [], 0.05)[0]:
            rest += sys.stdin.read(1)
            if len(rest) >= 3:
                break
        if rest == "[A":
            return "up"
        if rest == "[B":
            return "down"
        if rest == "[C":
            return "right"
        if rest == "[D":
            return "left"
        if rest == "[5~":
            return "page_up"
        if rest == "[6~":
            return "page_down"
        if rest == "[1~" or rest == "[H":
            return "home"
        if rest == "[4~" or rest == "[F":
            return "end"
        return "esc"
    if ch in ("\r", "\n"):
        return "enter"
    if ch in ("\x7f", "\x08"):
        return "backspace"
    if ch == " ":
        return "space"
    if ch == "\x03":
        return "ctrl_c"
    return ch


# ---------------------------------------------------------------------------
# Raw terminal mode (POSIX) and ANSI sequences
# ---------------------------------------------------------------------------
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
CLEAR = "\x1b[2J\x1b[H"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
RESET = "\x1b[0m"
REVERSE = "\x1b[7m"


def enable_ansi_windows() -> None:
    """Enable ANSI (VT100) processing in modern CMD / Windows Terminal."""
    if os.name != "nt":
        return
    try:
        import ctypes  # type: ignore

        kernel32 = ctypes.windll.kernel32
        stdout = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(stdout, ctypes.byref(mode)):
            ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
            kernel32.SetConsoleMode(stdout, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except Exception:
        pass


@contextmanager
def _raw_mode():
    """Set terminal to cbreak mode (POSIX) and restore it on exit."""
    if os.name == "nt":
        yield
        return
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


# ---------------------------------------------------------------------------
# Interactive skill selection
# ---------------------------------------------------------------------------
def _terminal_size() -> tuple[int, int]:
    """Return terminal window size (columns, lines) in characters."""
    try:
        size = shutil.get_terminal_size(fallback=(80, 24))
        return size.columns, size.lines
    except Exception:
        return 80, 24


def _truncate(text: str, max_len: int) -> str:
    """Truncate text to max_len characters, collapsing newlines and multiple spaces."""
    if max_len <= 1:
        return ""
    text = " ".join(text.split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def _filter_skills(all_skills: List[Skill], query: str) -> List[Skill]:
    """Return subset of skills matching the query (key, name, description)."""
    q = query.strip().lower()
    if not q:
        return all_skills
    return [
        s for s in all_skills
        if q in s.key.lower() or q in s.name.lower() or q in s.description.lower()
    ]


def select_skills(
    skills: List[Skill], preselected: Set[str], favorites: Set[str]
) -> Optional[List[Skill]]:
    """Interactive skill selection with viewport, favorites, and live search.

    One skill = one compact line ([x] name — description). Favorites have ★ and
    are sorted to the top. Key / opens live search (matches key, name, description,
    case-insensitive). Backspace removes the last character, Enter exits search mode,
    Esc clears the filter (or cancels the program when filter is empty).
    Returns selected skills or None on cancel.
    """
    if not skills:
        print("No skills available in global repository.")
        return []
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        # No terminal – run non-interactively: install missing skills.
        print("Non-interactive mode (no TTY): installing missing skills.")
        return [s for s in skills if s.key not in preselected]

    enable_ansi_windows()
    index = 0
    offset = 0
    selected = set(preselected)
    query = ""
    searching = False

    def get_visible() -> List[Skill]:
        return _filter_skills(skills, query)

    def draw() -> None:
        nonlocal offset, index
        visible = get_visible()
        if not visible:
            index = 0
            offset = 0
        cols, rows = shutil.get_terminal_size((120, 30))
        header_lines = 4
        footer_lines = 2
        view_height = max(5, rows - header_lines - footer_lines)

        if index < offset:
            offset = index
        elif index >= offset + view_height:
            offset = index - view_height + 1

        end = min(len(visible), offset + view_height)

        parts: List[str] = [
            CLEAR,
            f"{BOLD}SkillsLoader ({index + 1}/{len(visible)}, selected: {len(selected)}, favorites: {len(favorites)}){RESET}\r\n",
        ]
        mode_hint = (
            "SEARCH MODE: type text | Enter/Arrows: go to list | Esc: clear filter"
            if searching
            else "LIST MODE: /: search | Arrows: up/down | Space: select | f: favorite | Enter: confirm"
        )
        search_bar = f"Filter: [{query}{'_' if searching else ''}] (results: {len(visible)}/{len(skills)})"
        parts.append(f"{DIM}{mode_hint}{RESET}\r\n")
        parts.append(f"{DIM}{search_bar}{RESET}\r\n")
        if offset > 0:
            parts.append(f"{DIM}--- above: {offset} ---{RESET}\r\n")
        else:
            parts.append("\r\n")

        # "[x] " = 4 chars + space before description
        available_for_line = max(10, cols - 1)
        for i in range(offset, end):
            s = visible[i]
            fav_mark = "★ " if s.key in favorites else "  "
            mark = "[x]" if s.key in selected else "[ ]"
            desc_part = f" — {s.description}" if s.description else ""
            line = _truncate(f"{fav_mark}{mark} {s.name}{desc_part}", available_for_line)

            if i == index:
                parts.append(f"{REVERSE}{line:<{available_for_line}}{RESET}\r\n")
            else:
                if " — " in line:
                    left, right = line.split(" — ", 1)
                    parts.append(f"{left}{DIM} — {right}{RESET}\r\n")
                else:
                    parts.append(f"{line}\r\n")

        remaining_below = len(visible) - end
        if remaining_below > 0:
            parts.append(f"{DIM}--- below: {remaining_below} ---{RESET}\r\n")
        else:
            parts.append("\r\n")
        parts.append(f"{DIM}Use arrows and space, Enter confirms{RESET}\r\n")

        sys.stdout.write("".join(parts))
        sys.stdout.flush()

    sys.stdout.write(HIDE_CURSOR)
    sys.stdout.flush()
    try:
        with _raw_mode():
            while True:
                draw()
                key = _read_key()
                if key is None:
                    continue
                if key in ("ctrl_c", "esc"):
                    if searching:
                        # In search mode Esc clears the filter, does not cancel program.
                        query = ""
                        searching = False
                        index = 0
                        offset = 0
                        continue
                    return None
                if searching:
                    if key == "enter":
                        searching = False
                        index = 0
                        offset = 0
                        continue
                    elif key in ("up", "down"):
                        searching = False
                        index = 0
                        offset = 0
                        visible = get_visible()
                        if key == "up" and visible:
                            index = (index - 1) % len(visible)
                        elif key == "down" and visible:
                            index = (index + 1) % len(visible)
                    elif key == "backspace":
                        query = query[:-1]
                        index = 0
                        offset = 0
                    elif key == "space":
                        query += " "
                        index = 0
                        offset = 0
                    elif key and len(key) == 1 and key.isprintable():
                        query += key
                        index = 0
                        offset = 0
                    # Ignore other keys while searching.
                    continue

    # searching == False
                if key == "/":
                    searching = True
                    query = ""
                    index = 0
                    offset = 0
                    continue
                visible = get_visible()
                if not visible:
                    # Nothing matches the filter – ignore navigation.
                    continue
                if key == "up":
                    index = (index - 1) % len(visible)
                elif key == "down":
                    index = (index + 1) % len(visible)
                elif key == "page_up":
                    _, rows = shutil.get_terminal_size((120, 30))
                    vh = max(5, rows - 6)
                    index = max(0, index - vh)
                elif key == "page_down":
                    _, rows = shutil.get_terminal_size((120, 30))
                    vh = max(5, rows - 6)
                    index = min(len(visible) - 1, index + vh)
                elif key == "home":
                    index = 0
                elif key == "end":
                    index = len(visible) - 1
                elif key == "space":
                    cur = visible[index].key
                    if cur in selected:
                        selected.discard(cur)
                    else:
                        selected.add(cur)
                elif key in ("f", "F"):
                    cur = visible[index].key
                    if cur in favorites:
                        favorites.discard(cur)
                    else:
                        favorites.add(cur)
                    save_favorites(favorites)
                    # Re-sort so favorites stay on top, keeping cursor on same skill.
                    skills.sort(key=lambda s: (0 if s.key in favorites else 1, s.name.lower()))
                    index = next((i for i, s in enumerate(get_visible()) if s.key == cur), 0)
                elif key == "enter":
                    return [s for s in skills if s.key in selected]
    except KeyboardInterrupt:
        return None
    finally:
        sys.stdout.write(SHOW_CURSOR)
        sys.stdout.flush()


# ---------------------------------------------------------------------------
# File operations
# ---------------------------------------------------------------------------
def confirm(prompt: str) -> bool:
    """y/N confirmation (default N)."""
    try:
        ans = input(prompt).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return ans in ("y", "yes", "t", "tak")


def copy_skill(skill: Skill, target_dir: Path) -> None:
    dest = target_dir / skill.key
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(skill.source, dest, dirs_exist_ok=True)


def remove_skill(key: str, target_dir: Path) -> None:
    shutil.rmtree(target_dir / key, ignore_errors=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillsloader",
        description="Synchronizes skills from a global repository into the current project.",
    )
    parser.add_argument(
        "--claude",
        action="store_true",
        help="use .claude/skills instead of default .agents/skills",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    target_dir = Path.cwd() / (CLAUDE_TARGET_DIR if args.claude else DEFAULT_TARGET_DIR)
    global_dirs = GLOBAL_SKILLS_DIRS

    print(f"Project directory: {Path.cwd()}")
    print(f"Target directory: {target_dir}")
    print(f"Global skill repos:")
    for d in global_dirs:
        print(f"  - {d}")

    existing = [d for d in global_dirs if d.is_dir()]
    if not existing:
        print(f"ERROR: none of the global skill repositories exist.")
        print("Set SKILLS_GLOBAL_DIRS env var or edit GLOBAL_SKILLS_DIRS at the top of the file.")
        return 1

    try:
        skills = load_skills(global_dirs)
        have = installed_names(target_dir)
    except (OSError, UnicodeError) as exc:
        print(f"ERROR reading repository: {exc}")
        return 1

    interactive = sys.stdin.isatty() and sys.stdout.isatty()

    favorites = load_favorites()
    # Favorites always on top, rest alphabetically.
    skills.sort(key=lambda s: (0 if s.key in favorites else 1, s.name.lower()))

    chosen = select_skills(skills, have, favorites)
    if chosen is None:
        print("Cancelled by user.")
        return 0

    chosen_keys = {s.key for s in chosen}
    newly = [s for s in chosen if s.key not in have]
    # In non-interactive mode we never delete skills from project.
    deselected = (have - chosen_keys) if interactive else set()

    # If nothing selected and nothing to delete – nothing to do.
    if not chosen and not deselected:
        print("Nothing selected.")
        return 0

    # Deletion of deselected skills requires extra confirmation (y/N)
    if deselected:
        print("\nFollowing skills will be DELETED from project:")
        for key in sorted(deselected):
            print(f"  - {key}")
        if not confirm("\nConfirm deletion? (y/N): "):
            print("Deletion cancelled - these skills remain in project.")
            deselected = set()
        else:
            print("Deletion confirmed.")

    # Copying / updating all selected skills (including subfolders inside skill).
    # Existing skills are overwritten from the global repository (update).
    if chosen:
        target_dir.mkdir(parents=True, exist_ok=True)
        for s in chosen:
            try:
                copy_skill(s, target_dir)
                tag = "new" if s.key not in have else "updated"
                print(f"Copied ({tag}): {s.name} ({s.key})")
            except OSError as exc:
                print(f"ERROR copying {s.key}: {exc}")
    else:
        print("No new skills to copy.")

    # Deleting deselected skills (never touches global repository)
    for key in sorted(deselected):
        try:
            remove_skill(key, target_dir)
            print(f"Removed from project: {key}")
        except OSError as exc:
            print(f"ERROR deleting {key}: {exc}")

    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
