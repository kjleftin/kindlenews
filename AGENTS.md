# Repository Instructions

After changing EPUB generation code or templates, regenerate the sample EPUB and validate it:

```sh
uv run --script src/kindlenews/hello_epub.py --output hello-world.epub
epubcheck hello-world.epub
```

Treat EPUBCheck errors or warnings as issues to fix before finishing the change.
