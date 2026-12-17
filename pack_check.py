#!/usr/bin/env python3
"""pack-check: check a submission pack against the requirements you were given.

You type the requirements once, from the page that states them, with the URL and
the date you read it. Then this checks the folder you are about to submit: is
every required document there, is anything over its word or page limit, how long
until the deadline, and which requirements still have no source behind them.

It knows nothing about any particular university, funder or programme. The
requirements file is yours; the tool never ships a list of real ones, and the
examples and tests use invented institutions.

It does not read a document for meaning, does not judge quality, and cannot
check a requirement it was not given.
"""

import argparse
import datetime
import json
import os
import re
import sys
import zipfile

TEXT_SUFFIXES = ('.txt', '.md', '.markdown', '.rst')
WORD_SUFFIXES = TEXT_SUFFIXES + ('.docx',)


def normalise(name):
    """'Statement of purpose.pdf' -> ['statement', 'of', 'purpose']"""
    stem = os.path.splitext(os.path.basename(name))[0]
    return [part for part in re.split(r'[^a-z0-9]+', stem.lower()) if part]


def matches(document_name, filename):
    """A document matches a file when the document's words appear in the filename."""
    wanted = normalise(document_name)
    have = normalise(filename)
    if not wanted or not have:
        return False
    if wanted == have:
        return True
    joined = '-'.join(have)
    return '-'.join(wanted) in joined or joined in '-'.join(wanted)


def word_count(path):
    """Words in a text or .docx file, or None when the format cannot be counted."""
    lower = path.lower()
    if lower.endswith(TEXT_SUFFIXES):
        with open(path, encoding='utf-8', errors='replace') as handle:
            return len(handle.read().split())
    if lower.endswith('.docx'):
        try:
            with zipfile.ZipFile(path) as archive:
                xml = archive.read('word/document.xml').decode('utf-8', 'replace')
        except (KeyError, zipfile.BadZipFile):
            return None
        text = re.sub(r'<[^>]+>', ' ', xml)
        return len(text.split())
    return None


def page_count(path):
    """Pages in a PDF, counted from its page objects.

    This is an approximation: it counts '/Type /Page' markers, which every PDF
    writer emits for each page but which a compressed object stream can hide.
    When the count is zero the file is reported as uncountable rather than as
    zero pages.
    """
    if not path.lower().endswith('.pdf'):
        return None
    with open(path, 'rb') as handle:
        data = handle.read()
    pages = len(re.findall(rb'/Type\s*/Page[^s]', data))
    return pages or None


def load_requirements(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def provenance_problems(requirements):
    """Every stated requirement should name a source that exists and quote it."""
    known = {source.get('id') for source in requirements.get('sources') or []}
    problems = []
    if not requirements.get('sources'):
        problems.append('no sources recorded')
    if not requirements.get('checked'):
        problems.append('no checked date')

    def check(entry, where):
        if entry.get('max_words') is None and entry.get('max_pages') is None \
                and not entry.get('required'):
            return
        if not entry.get('quote'):
            problems.append('%s: no quote' % where)
        if entry.get('source') not in known:
            problems.append('%s: source %r is not in sources' % (where, entry.get('source')))

    deadline = requirements.get('deadline') or {}
    if deadline.get('date'):
        if not deadline.get('quote'):
            problems.append('deadline: no quote')
        if deadline.get('source') not in known:
            problems.append('deadline: source %r is not in sources' % deadline.get('source'))
    for document in requirements.get('documents') or []:
        check(document, document.get('name', 'unnamed document'))
    return problems


def days_left(deadline_date, today):
    try:
        target = datetime.date.fromisoformat(deadline_date)
    except (TypeError, ValueError):
        return None
    return (target - today).days


def check(requirements, files, today=None):
    """Compare a pack with its requirements. Returns a dict of findings."""
    today = today or datetime.date.today()
    findings = {'missing': [], 'over_words': [], 'over_pages': [],
                'uncountable': [], 'extra_files': [], 'deadline_days': None,
                'provenance': provenance_problems(requirements)}

    deadline = requirements.get('deadline') or {}
    findings['deadline_days'] = days_left(deadline.get('date'), today)

    used = set()
    for document in requirements.get('documents') or []:
        name = document.get('name', '')
        found = [path for path in files if matches(name, os.path.basename(path))]
        if not found:
            if document.get('required', True):
                findings['missing'].append(name)
            continue
        used.update(found)
        path = found[0]
        if document.get('max_words') is not None:
            words = word_count(path)
            if words is None:
                findings['uncountable'].append((name, 'words', os.path.basename(path)))
            elif words > document['max_words']:
                findings['over_words'].append((name, words, document['max_words']))
        if document.get('max_pages') is not None:
            pages = page_count(path)
            if pages is None:
                findings['uncountable'].append((name, 'pages', os.path.basename(path)))
            elif pages > document['max_pages']:
                findings['over_pages'].append((name, pages, document['max_pages']))

    findings['extra_files'] = sorted(os.path.basename(path) for path in files
                                     if path not in used)
    return findings


def problem_count(findings):
    return (len(findings['missing']) + len(findings['over_words'])
            + len(findings['over_pages']) + len(findings['provenance']))


def render(findings, requirements):
    lines = ['%s' % requirements.get('name', 'this submission')]
    days = findings['deadline_days']
    deadline = requirements.get('deadline') or {}
    if days is not None:
        when = deadline.get('date')
        if days < 0:
            lines.append('  deadline passed: %s (%d days ago)' % (when, -days))
        elif days == 0:
            lines.append('  deadline is today: %s' % when)
        else:
            lines.append('  deadline %s: %d days left' % (when, days))
    for name in findings['missing']:
        lines.append('  missing: %s' % name)
    for name, words, limit in findings['over_words']:
        lines.append('  over the word limit: %s has %d words, limit %d' % (name, words, limit))
    for name, pages, limit in findings['over_pages']:
        lines.append('  over the page limit: %s has %d pages, limit %d' % (name, pages, limit))
    for name, unit, filename in findings['uncountable']:
        lines.append('  cannot count %s in %s (%s): check it by hand' % (unit, name, filename))
    for problem in findings['provenance']:
        lines.append('  requirement without provenance: %s' % problem)
    if findings['extra_files']:
        lines.append('  files no requirement asked for: %s' % ', '.join(findings['extra_files']))
    if problem_count(findings) == 0:
        lines.append('  every required document is there and within its limits')
    return '\n'.join(lines)


def collect_files(pack_dir):
    out = []
    for root, _, names in os.walk(pack_dir):
        for name in names:
            if name.startswith('.'):
                continue
            out.append(os.path.join(root, name))
    return sorted(out)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='pack-check', description=__doc__)
    parser.add_argument('--requirements', required=True,
                        help='JSON file of the requirements, with their sources and quotes')
    parser.add_argument('--pack', help='folder holding the documents you plan to submit')
    parser.add_argument('--today', help='YYYY-MM-DD, for the deadline count (default: today)')
    parser.add_argument('--verify-requirements', action='store_true',
                        help='only check that every requirement has a source and a quote')
    args = parser.parse_args(argv)

    requirements = load_requirements(args.requirements)

    if args.verify_requirements:
        problems = provenance_problems(requirements)
        for problem in problems:
            print('  %s' % problem)
        print('%s: %d provenance problems' % (requirements.get('name', 'requirements'), len(problems)))
        return 1 if problems else 0

    if not args.pack:
        print('nothing to check: pass --pack DIR, or --verify-requirements', file=sys.stderr)
        return 2
    if not os.path.isdir(args.pack):
        print('not a folder: %s' % args.pack, file=sys.stderr)
        return 2

    today = datetime.date.fromisoformat(args.today) if args.today else None
    findings = check(requirements, collect_files(args.pack), today=today)
    print(render(findings, requirements))
    return 1 if problem_count(findings) else 0


if __name__ == '__main__':
    sys.exit(main())
