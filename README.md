# skillsloader

CLI tool written in Python for synchronizing agent skills from a global repository into any project directory.

Run it from any project folder in CMD/terminal:

```cmd
skillsloader
skillsloader --claude   # use .claude/skills instead of .agents/skills
```

## What it does

1. **Reads the global skills repository** (`GLOBAL_SKILLS_DIRS`, configurable at the top of the file or via the `SKILLS_GLOBAL_DIRS` environment variable) and lists available skills — searches recursively for `SKILL.md` files, so any folder containing such a file is treated as a separate skill even if deeply nested (e.g. `.gemini/skills/api-designer/SKILL.md`). Parses `name` and `description` from the YAML frontmatter, including multi-line descriptions in `description: >` or `description: |` format. If frontmatter or the file is missing, safe defaults are used (folder name as name, empty description). This also handles a “messy” layout with scattered subfolders.
2. **Checks which skills are already installed** in the current working directory under the target project directory (default: `.agents/skills`, optionally `.claude/skills` with `--claude`).
3. **Shows an interactive selection list** in the terminal (up/down arrows, PgUp/PgDn, Home/End, space to toggle, Enter to confirm, Ctrl+C to exit). Skills already present in the project are pre-selected.

   The view is **compact**: one skill per line `[x] name — description` (description truncated to terminal width, no wrapping, no blank lines between items). A scrollable viewport adapts automatically to the terminal height — the cursor always stays within the visible area, and the top/bottom show how many items are above/below (`--- above: N ---`, `--- below: N ---`). Even with dozens of skills, the list never runs outside the CMD window.
4. **After confirmation**:
   - all selected skills are copied from the global repository to the project directory (including subfolders). If a skill already exists in the project, it is overwritten (update from global repo).
   - deselected skills (that were previously in the project) are removed from the project after extra confirmation (`y/N`). Removal also works when you deselect **all** skills (previously the program exited before removal). The global repository is never touched.

## Requirements

- **Python 3.8+** (uses `shutil.copytree(..., dirs_exist_ok=True)`)
- **No external packages** — only the Python standard library.

If you ever installed extra packages and want to remove them:

```cmd
pip uninstall package_name
```

## Configuration

Change `GLOBAL_SKILLS_DIRS` at the top of `skillsloader.py`, or set the environment variable `SKILLS_GLOBAL_DIRS` with a list of paths separated by semicolon `;`:

```cmd
set SKILLS_GLOBAL_DIRS=C:\path\to\global-skills;C:\another-repo
```

The script recursively searches **all** listed directories for `SKILL.md` files and shows a single combined list of skills. If the same skill (same folder name) appears in multiple repositories, the first one found is used.

## Usage

```cmd
# Default target: .agents/skills
skillsloader

# Alternative target: .claude/skills
skillsloader --claude
```

## Favorite skills (favorites)

The script can remember your favorite skills in a `favorites.json` file next to `skillsloader.py` (no system registry entries, just one simple file to inspect and delete).

- **Key `f`** in the selection list — toggles favorite status for the currently highlighted skill and immediately saves to `favorites.json`.
- Favorite skills are shown with a star `★` and always land at the **top** of the list (the rest follows alphabetically below).
- `favorites.json` is created automatically on first use of the `f` key.

Example `favorites.json` content:

```json
[
  "code-reviewer",
  "database-optimizer",
  "typescript-pro"
]
```

## Keyboard shortcuts

### List mode (default)

| Key | Action |
|-----|--------|
| `Up` / `Down` arrows | Navigate the list |
| `PgUp` / `PgDn` | Scroll one page up / down |
| `Home` / `End` | Jump to start / end of list |
| `Space` | Toggle current skill selected (`[x]` / `[ ]`) |
| `f` / `F` | Add / remove from favorites (`★`) — saves to `favorites.json` |
| `/` | Enter search mode (live filter) |
| `Enter` | Confirm selection and install / update chosen skills |
| `Ctrl+C` | Cancel and exit |
| `Esc` | Cancel and exit (same as `Ctrl+C`) |

### Search mode (after pressing `/`)

| Key | Action |
|-----|--------|
| `Printable chars` and `Space` | Type filter (list narrows live) |
| `Backspace` | Remove last filter character |
| `Enter` | Exit search mode to list (keeps filtered results) |
| `Up` / `Down` arrows | Exit search mode and move selection |
| `Esc` | Clear filter and return to full list |
| `Ctrl+C` | Cancel and exit |

Symbols: `>>` = cursor, `[x]` = selected, `[ ]` = not selected, `★` = favorite, `--- above: N ---` / `--- below: N ---` = items outside viewport.

## Example structure

Global repository:

```
global-skills/
  code-reviewer/
    SKILL.md
    assets/
    references/
  database-optimizer/
    SKILL.md
    sub/
      deep.txt
```

Project before run:

```
my-project/
  .agents/skills/
    code-reviewer/   <- already installed
```

Project after selecting `database-optimizer` and keeping `code-reviewer`:

```
my-project/
  .agents/skills/
    code-reviewer/
    database-optimizer/
      SKILL.md
      sub/
        deep.txt
```

## Wrapper for CMD (run from anywhere)

1. Create a folder for wrappers, e.g. `C:\bin` or `C:\Users\YourName\bin`.
2. Create `C:\bin\skillsloader.bat`:

```bat
@echo off
python "C:\path\to\skillsloader\skillsloader.py" %*
```

3. Add the folder to your system `PATH` (GUI: System → Advanced system settings → Environment Variables → Path, or quickly):

```cmd
setx PATH "%PATH%;C:\bin"
```

4. Restart CMD. Now you can run from any directory:

```cmd
skillsloader
skillsloader --claude
```

## License

MIT License. See the `LICENSE` file for details.
