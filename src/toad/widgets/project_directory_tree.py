from pathlib import Path
from time import monotonic
from typing import Iterable

import asyncio

from textual import work
from textual.binding import Binding
from textual.widgets import DirectoryTree
from textual.widgets.directory_tree import DirEntry

from toad.path_filter import PathFilter


class ProjectDirectoryTree(DirectoryTree):
    BINDING_GROUP_TITLE = "Tree view"
    HELP = """\
## Project files

This shows the files in your project directory.

- **cursor keys** navigation
- **Enter** expand folder
"""
    BINDINGS = [
        Binding(
            "ctrl+c",
            "dismiss",
            "Interrupt",
            tooltip="Interrupt running command",
            show=False,
        ),
        Binding("ctrl+r", "refresh", "Refresh", tooltip="Refresh file view", show=True),
    ]

    RELOAD_COOLDOWN_SECONDS = 1.0

    def __init__(
        self,
        path: str | Path,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        self.path_filter: PathFilter | None = None
        self._dirty = False
        self._loaded_once = False
        self._last_reload = 0.0
        path = Path(path).resolve() if isinstance(path, str) else path.resolve()
        super().__init__(path, name=name, id=id, classes=classes, disabled=disabled)

    def should_reload_now(self) -> bool:
        """Return True only when this tree is attached, on the active screen, and visible."""
        if not self.is_attached or not self.screen.is_active:
            return False
        if self.app.has_class("-hide-sidebar"):
            return False
        for ancestor in self.ancestors:
            if getattr(ancestor, "collapsed", False):
                return False
        return True

    async def reload(self):  # type: ignore[override]
        if self._loaded_once:
            if not self.should_reload_now():
                self._dirty = True
                return
            if (monotonic() - self._last_reload) < self.RELOAD_COOLDOWN_SECONDS:
                self._dirty = True
                return
        self._dirty = False
        self._last_reload = monotonic()
        self._loaded_once = True
        return await super().reload()

    async def watch_path(self) -> None:
        """Watch for changes to the `path` of the directory tree.

        If the path is changed the directory tree will be repopulated using
        the new value as the root.
        """
        has_cursor = self.cursor_node is not None
        self.reset_node(self.root, str(self.path), DirEntry(self.PATH(self.path)))
        await self.reload()
        if has_cursor:
            self.cursor_line = 0
        self.scroll_to(0, 0, animate=False)

    async def on_mount(self) -> None:
        path = Path(self.path) if isinstance(self.path, str) else self.path
        path = await asyncio.to_thread(path.resolve)
        self.path_filter = await asyncio.to_thread(PathFilter.from_git_root, path)

    def filter_paths(self, paths: Iterable[Path]) -> Iterable[Path]:
        """Filter the paths before adding them to the tree.

        Args:
            paths: The paths to be filtered.

        Returns:
            The filtered paths.

        By default this method returns all of the paths provided. To create
        a filtered `DirectoryTree` inherit from it and implement your own
        version of this method.
        """

        if (path_filter := self.path_filter) is not None:
            for path in paths:
                if not path_filter.match(path):
                    yield path
        else:
            yield from paths

    @work
    async def action_refresh(self) -> None:
        await self.reload()
        self.notify("Project directory has been refreshed", title="Directory Tree")
