"""A Markdown extension for the docs site: snippet includes whose links work on the site.

Pages and root files such as CONTRIBUTING.md link to each other with repository paths, so the
links work on GitHub. The site publishes the root files and the design guidelines through
pymdownx.snippets includes, and an included file's links would then resolve from the page that
includes it, and break. This extension takes over Snippets' preprocessor, as Zensical's own
include-markdown adapter does, and rewrites the links of the page and of every file it includes
before Snippets inlines them, with `rewrite_links` from docs_site_model.py. Zensical's strict
build then checks every rewritten link and anchor.

It runs inside Zensical, in the server environment with the `docs` dependency group, so it may
import Markdown, PyMdown Extensions and Zensical. scripts/docs_site.py puts this folder on the
import path. Configure it in mkdocs.yml after pymdownx.snippets:

    - docs_site_markdown:
        branch: main
        pages:
          CONTRIBUTING.md: community/contributing.md
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from markdown import Extension, Markdown
from pymdownx.snippets import SnippetExtension, SnippetPreprocessor
from zensical.extensions.context import ContextPreprocessor

from docs_site_model import LinkMap, plain_path, rewrite_links


class _Preprocessor(SnippetPreprocessor):
    """Snippets, with each file's links rewritten for the page before it is inlined."""

    def __init__(self, md: Markdown, snippets: dict[str, Any], options: dict[str, Any]) -> None:
        super().__init__(snippets, md)
        # Snippets doesn't keep the Markdown instance, which holds Zensical's page context.
        self.md = md
        self.options = options

    def _context(self) -> tuple[Path, str, LinkMap]:
        context = ContextPreprocessor.from_markdown(self.md)
        if context is None:
            raise RuntimeError("docs_site_markdown runs only inside a Zensical build.")
        config = context.config
        root = Path(plain_path(config["root_dir"])).resolve()
        docs_dir = Path(config["docs_dir"]).as_posix()
        repo = str(config["repo_url"]).rstrip("/")
        branch = self.options["branch"]
        links = LinkMap(
            docs_dir=docs_dir,
            pages=dict(self.options["pages"]),
            blob_url=f"{repo}/blob/{branch}/",
            tree_url=f"{repo}/tree/{branch}/",
            is_dir=lambda path: (root / path).is_dir(),
        )
        return root, f"{docs_dir}/{context.page.path}", links

    def parse_snippets(
        self,
        lines: list[str],
        file_name: str | None = None,
        is_url: bool = False,  # noqa: FBT001, FBT002 - the signature Snippets calls.
        is_section: bool = False,  # noqa: FBT001, FBT002
    ) -> list[str]:
        if not is_url:
            root, page_source, links = self._context()
            source = page_source
            if file_name is not None:
                source = Path(plain_path(file_name)).resolve().relative_to(root).as_posix()
            page = page_source.removeprefix(links.docs_dir.rstrip("/") + "/")
            lines = rewrite_links(lines, source, page, links)
        return super().parse_snippets(lines, file_name, is_url, is_section)


class DocsSiteExtension(Extension):
    def __init__(self, **kwargs: Any) -> None:
        self.config = {
            "branch": ["main", "The branch that links to GitHub point at"],
            "pages": [{}, "Repository files published by a docs page, to that page's path"],
        }
        super().__init__(**kwargs)

    def extendMarkdown(self, md: Markdown) -> None:  # noqa: N802 - Markdown's API.
        snippets = next(
            (ext for ext in md.registeredExtensions if isinstance(ext, SnippetExtension)), None
        )
        if snippets is None:
            raise RuntimeError("List pymdownx.snippets before docs_site_markdown in mkdocs.yml.")
        processor = _Preprocessor(md, snippets.getConfigs(), self.getConfigs())
        md.registerExtension(self)
        # Replaces Snippets' own preprocessor, under its name and priority.
        md.preprocessors.register(processor, "snippet", 32)


def makeExtension(**kwargs: Any) -> DocsSiteExtension:  # noqa: N802 - Markdown's API.
    return DocsSiteExtension(**kwargs)
