# Brand assets

The pages show a **neutral project logo** (`logo.svg`) so the repository does
not depend on, or redistribute, any third-party trademark.

## Using the official university logos

Only do this once you have permission to use them.

1. Put the files here, e.g. `university.svg` (or `.webp`) and `vision2030.svg`.
2. In every page header (`frontend/*.html`), replace
   `<img src="img/brand/logo.svg" …>` with the official file(s) and a correct `alt` text.
3. Keep the files **local**. The Content-Security-Policy only allows images
   from this site (`img-src 'self' data:`), so hot-linked logos are blocked.

University names and logos belong to their respective owners.
