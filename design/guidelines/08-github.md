# GitHub presence

The repository looks like the product: the lockup, one sentence, quiet badges, and a social preview that shows the core idea.

## README header

Use the two header files with a `<picture>` element so GitHub picks the right one for the reader's theme:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme-header-dark.svg">
  <img alt="Horkos. Every verdict is bound to the commit it was sworn on." src="docs/assets/readme-header-light.svg" width="560">
</picture>
```

Then the badges on one line, then the demo GIF. No other images above the fold.

## Badges

- Shields.io flat style, label grey, message in one colour per meaning: build and checks `037835` (go-fill), release and version `016f85` (accent-fill), licence and docs `53595c` (neutral-fg); white text clears 5.6:1 on all three. Five at most: CI, PyPI, licence, OpenSSF Scorecard, docs.
- Example: `https://img.shields.io/badge/licence-Apache--2.0-53595c?style=flat`.
- No emoji or logos inside badges.

## Social preview

- `assets/Social/social-preview.png`, 1280 by 640, uploaded in the repository settings. Graphite ground (`neutral-975`), the lockup, the one-line description, a second line on review by hash, and the two pills that matter: Ready for GO becoming GO given on the same SHA. A large quiet mark bleeds off the bottom right.
- Text stays inside the left 60 percent so the crop on small cards keeps the name.
- Regenerate it with `assets/Social/make-social.py` after a rename.

## Repository details

- Description: `A control room for AI coding agents. Every verdict is bound to the commit it was sworn on.`
- Topics: `ai-agents`, `code-review`, `developer-tools`, `claude-code`, `operations`.
- Issue and PR templates use the vocabulary words for states.
