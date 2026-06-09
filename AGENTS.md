# Repository Instructions

After changing EPUB generation code or templates, regenerate the sample EPUB and validate it:

```sh
uv run --script src/kindlenews/kindlenews.py
epubcheck kindlenews.epub
```

Treat EPUBCheck errors or warnings as issues to fix before finishing the change.
