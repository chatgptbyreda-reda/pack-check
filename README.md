# pack-check

Check a submission pack against the requirements you were given.

You type the requirements once, from the page that states them, with the URL and
the date you read it. Then this checks the folder you are about to send: is every
required document there, is anything over its word or page limit, how long until
the deadline, and which requirements still have no source behind them.

It knows nothing about any university, funder or programme. The requirements file
is yours, and every example and test in this repository uses an invented
institution (Northvale University and its MSc in Imaginary Biology).

## Quick start

```bash
git clone https://github.com/chatgptbyreda-reda/pack-check.git
cd pack-check

python3 pack_check.py --requirements examples/requirements.example.json \
    --pack examples/pack --today 2027-01-01
```

```
Northvale University MSc in Imaginary Biology
  deadline 2027-01-15: 14 days left
  over the word limit: Statement of purpose has 600 words, limit 500
  files no requirement asked for: notes.md
```

Exit code is 1 when something needs fixing, 0 when the pack is complete, and 2
when it was not asked to check anything.

## The requirements file

```json
{
  "name": "Northvale University MSc in Imaginary Biology",
  "checked": "2026-12-17",
  "sources": [
    {"id": "guidelines", "url": "https://example.edu/apply",
     "title": "How to apply", "checked": "2026-12-17"}
  ],
  "deadline": {"date": "2027-01-15", "source": "guidelines",
               "quote": "Applications close on 15 January 2027."},
  "documents": [
    {"name": "Curriculum vitae", "required": true, "max_pages": 2,
     "source": "guidelines", "quote": "Your CV must not exceed two pages."},
    {"name": "Statement of purpose", "required": true, "max_words": 500,
     "source": "guidelines", "quote": "The statement must not exceed 500 words."},
    {"name": "Transcript", "required": true, "source": "guidelines",
     "quote": "A transcript is required."},
    {"name": "Portfolio", "required": false}
  ]
}
```

Every requirement that states something carries `source` and `quote`: the id of
a page in `sources`, and the sentence on that page that says it. Check that with

```bash
python3 pack_check.py --requirements my.json --verify-requirements
```

which exits 1 if a stated requirement has no quote, or names a source that is not
listed. The same rule the rest of these tools follow: a fact without its page and
its sentence is a guess wearing a suit.

## How a document is found

A requirement matches a file when the document's words appear in the filename, in
any order of separators: `Statement of purpose` matches `statement-of-purpose.md`
and `my-statement-of-purpose-final.md`. Case, dashes, underscores and spaces do
not matter.

## What it counts, and what it cannot

| Format | Words | Pages |
| --- | --- | --- |
| `.txt`, `.md`, `.markdown`, `.rst` | yes | no |
| `.docx` | yes, from the document XML | no |
| `.pdf` | no | approximately, from page markers |
| anything else | reported as uncountable, never as fine | |

When it cannot count something it says so and tells you to check by hand. It
never reports an uncountable file as within its limit, because that is the one
mistake that gets a submission rejected.

A PDF whose pages are stored in compressed object streams can defeat the page
count; that shows up as uncountable, not as zero pages.

## What it will not do

- **It does not know your programme.** No requirements are shipped with it, and
  nothing here is a template of what a real institution asks for.
- **It does not read your documents for meaning.** It counts words and pages and
  looks at filenames. It cannot tell whether a statement answers the question.
- **It does not check the requirements are still true.** That is what the
  `checked` date and the `quote` are for: so you can see how old the answer is
  and where it came from before you trust it.

## Tests

```bash
python3 -m unittest -v
```

25 tests, standard library only, Python 3.8 or newer, no network, no keys.

## Licence

MIT. See [LICENSE](LICENSE).
