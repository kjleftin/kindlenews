# kindlenews
Personal project to deliver news to my kindle.

## Local setup

Install the required local tools with Homebrew:

```sh
brew install epubcheck kindle-previewer
```

Create a `.env` file with your Guardian API key:

```sh
GUARDIAN_API_KEY=your-api-key
KINDLE_EMAIL=your-kindle-address@kindle.com
RESEND_API_KEY=your-resend-api-key
```

## Usage

Generate the Guardian section brief EPUB:

```sh
uv run --script src/kindlenews/hello_epub.py --output hello-world.epub
```

The default brief includes one chapter for each section, with 5 story subsections per chapter:

```text
us-news
world
science
technology
money
travel
```

Customize the story count per section:

```sh
uv run --script src/kindlenews/hello_epub.py --output hello-world.epub --page-size 5
```

Generate and send the EPUB to `KINDLE_EMAIL`:

```sh
uv run --script src/kindlenews/hello_epub.py --output hello-world.epub --send
```
