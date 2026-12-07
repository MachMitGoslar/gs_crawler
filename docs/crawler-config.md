# Crawler Configuration Schema

This document describes the YAML configuration schema for generic crawlers.

The schema is code: `worker/engine/models.py`. Unknown keys and invalid values (`strategy: newest`, a broken
`regex`, `type: nested` without `items`) are refused when the config is loaded, with the place in the file:
in `python3 scripts/test-crawler.py <id>`, and in production as a red run with `InvalidConfig`.

## Basic Structure

```yaml
# Crawler identification
id: "002_gz"                    # Unique identifier (used in output filenames)
name: "Goslarsche Zeitung"      # Human-readable name

# Target configuration
url: "https://example.com/page"
base_url: "https://example.com" # Optional: for relative URL resolution

# Scheduling (cron format)
# On Temporal (`runtime: temporal` in crawlers.yaml) the schedule in crawlers.yaml applies;
# keep both equal, the worker logs a warning if they differ.
schedule: "0 * * * *"           # Hourly
run_on_start: true              # Run once when the schedule is first created (default true)

# Retries (optional; read on every run)
retry:
  max_attempts: 3               # Default 3; retried: timeouts, connection errors, 5xx, 408/425/429, 0 entries
  initial_interval: 5s          # Default 5s, doubles per attempt (s, m, h or plain seconds)
  timeout: 60s                  # Default 60s per attempt
# Not retried, the run turns red at once: other 4xx, invalid config, parse errors
# 0 entries: the page is fetched again (some sites briefly serve a page without the list), red after the last attempt
# A run is read config → fetch → parse → write, each a step of its own in the Temporal UI

# Selectors - CSS selectors for data extraction
selectors:
  # Container selector - the repeating element containing each item
  container: "article.StoryPreviewBox"

  # Field selectors (relative to container)
  title:
    selector: "h2.article-heading a"
    attribute: "text"           # text, href, src, or any attribute

  description:
    selector: "div.article-preview"
    attribute: "text"

  image_url:
    selector: "div.PictureContainer img"
    attribute: "src"
    prefix: ""                  # Optional: prepend to value
    regex: ""                   # Optional: keep only the first capture group (see below)

  call_to_action_url:
    selector: "h2.article-heading a"
    attribute: "href"
    prefix: ""                  # Optional: prepend to value

# Output configuration
output:
  single:
    enabled: true
    filename: "002_goslarsche.json"
    # For single output, redirect CTA to the "all" file
    cta_override: "https://crawler.goslar.app/crawler/<id>/{all_filename}"
    # Optional: fixed image URL for the single file (the "all" file keeps the scraped images)
    image_override: "https://crawler.goslar.app/images/teaser.jpg"

  all:
    enabled: true
    filename: "002_goslarsche-alle.json"

# Selection strategy for single output
selection:
  strategy: "first"             # first, random, latest

# Post-processing of the single card
post_process:
  single_description_template: "{count} Angebote, z. B. {title}"   # placeholders {title}, {description}, {count}
```

## Field Selector Options

### Basic selector
```yaml
title:
  selector: "h2 a"
  attribute: "text"
```

### Extract part of an attribute (regex)
```yaml
image_url:
  selector: "div.list-img div"
  attribute: "style"            # e.g. background-image:url('/media/a.jpg?123');
  regex: "url\\(['\"]?([^'\")]+)['\"]?\\)"
  prefix: "https://example.com" # applied after the regex, only to relative values
```
The regex runs on the extracted value; the first capture group (or the whole match
without groups) becomes the value. No match falls back to `fallback`/`default`.

### Remove child elements from a text (exclude)
```yaml
description:
  selector: "div.list-text p"
  attribute: "text"
  exclude: "span.more, span.sr-only"   # CSS selector; matches are removed before the text is read
```
Only applies to `attribute: "text"`. The page itself is not modified, other fields still see the full element.

### Publication date (published_at)
```yaml
published_at:
  selector: "div.teaser time"
  attribute: "datetime"        # e.g. 2026-10-25T10:00:00+01:00
  date_format: "%d.%m.%Y"      # Optional: strptime pattern for non-ISO dates (text "25.10.2026")
```
German month names work with `%B`/`%b` independent of the locale (`"23. Oktober"` with
`"%d. %B"`). A format without a year uses the current year (the previous one if the date would
lie in the future). Use `regex` to cut the date out of surrounding text such as hidden labels.
Without `published_at` (or if the value cannot be parsed) the current time is used. The value is
normalized to `YYYY-MM-DDTHH:MM`; time zones are dropped. With `selection.strategy: "latest"`
the entry with the newest date is chosen.

`date_format: "epoch_ms_hex"` reads milliseconds since 1970 written as hex, e.g. the cache
buster of cm4all download links (`...pdf?cdp=a&_=1a07754c90c`, cut out with
`regex: "[?&]_=([0-9a-f]+)"`).

### Sort entries (sort)
```yaml
sort: "latest"                 # top level: newest published_at first, ids renumbered
```
For pages that list items unordered. Affects the "all" file and, with `strategy: "first"`,
the single file.

### The container itself (:scope)
```yaml
description:
  selector: ":scope"           # text that sits directly in the container, e.g. between <br>
  regex: "(Ausgabe\\s*\\d+/\\d{4})"
```

### A value from the whole page (from_page)
```yaml
image_url:
  selector: "div.c-hero img"   # e.g. a banner shared by all entries
  attribute: "src"
  from_page: true              # search the whole page instead of the entry
```

### With prefix/suffix
```yaml
image_url:
  selector: "img"
  attribute: "src"
  prefix: "https://example.com"
```

### Nested selectors (for complex structures)
```yaml
title:
  selector: "div.container h3"
  fallback: "Default Title"     # Use if selector returns nothing
```

## Selection Strategies

- `first`: Always pick the first item
- `random`: Pick a random item from all scraped items
- `latest`: Pick the newest `published_at` (requires `selectors.published_at`)

## Examples

See individual crawler configs in this directory for real-world examples.
