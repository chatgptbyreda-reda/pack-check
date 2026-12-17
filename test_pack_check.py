"""Tests for pack-check.

Everything here is invented: Northvale University and its MSc in Imaginary
Biology do not exist. The tool ships no real programme, and neither do its tests.
"""

import datetime
import json
import os
import tempfile
import unittest
import zipfile

import pack_check

REQUIREMENTS = {
    'name': 'Northvale University MSc in Imaginary Biology',
    'checked': '2026-12-17',
    'sources': [
        {'id': 'guidelines', 'url': 'https://example.edu/apply',
         'title': 'How to apply', 'checked': '2026-12-17'},
    ],
    'deadline': {'date': '2027-01-15', 'source': 'guidelines',
                 'quote': 'Applications close on 15 January 2027.'},
    'documents': [
        {'name': 'Curriculum vitae', 'required': True, 'max_pages': 2,
         'source': 'guidelines', 'quote': 'Your CV must not exceed two pages.'},
        {'name': 'Statement of purpose', 'required': True, 'max_words': 500,
         'source': 'guidelines', 'quote': 'The statement must not exceed 500 words.'},
        {'name': 'Transcript', 'required': True, 'source': 'guidelines',
         'quote': 'A transcript is required.'},
        {'name': 'Portfolio', 'required': False},
    ],
}


def make_docx(path, text):
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml',
                         '<w:document><w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p>'
                         '</w:body></w:document>' % text)


def make_pdf(path, pages):
    with open(path, 'wb') as handle:
        handle.write(b'%PDF-1.4\n')
        for number in range(pages):
            handle.write(b'%d 0 obj<</Type /Page /Parent 1 0 R>>endobj\n' % (number + 2))
        handle.write(b'%%EOF\n')


class MatchingTest(unittest.TestCase):
    def test_document_words_in_a_filename_match(self):
        self.assertTrue(pack_check.matches('Statement of purpose', 'my-statement-of-purpose.md'))

    def test_unrelated_files_do_not_match(self):
        self.assertFalse(pack_check.matches('Transcript', 'passport.jpg'))

    def test_exact_stem_matches(self):
        self.assertTrue(pack_check.matches('Curriculum vitae', 'curriculum vitae.pdf'))


class CountingTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()

    def test_text_word_count(self):
        path = os.path.join(self.directory, 'a.txt')
        open(path, 'w').write('one two three')
        self.assertEqual(pack_check.word_count(path), 3)

    def test_docx_word_count(self):
        path = os.path.join(self.directory, 'a.docx')
        make_docx(path, 'one two three four')
        self.assertEqual(pack_check.word_count(path), 4)

    def test_unsupported_format_is_not_counted(self):
        path = os.path.join(self.directory, 'a.rtf')
        open(path, 'w').write('whatever')
        self.assertIsNone(pack_check.word_count(path))

    def test_pdf_pages_are_counted(self):
        path = os.path.join(self.directory, 'a.pdf')
        make_pdf(path, 3)
        self.assertEqual(pack_check.page_count(path), 3)

    def test_pdf_without_page_markers_is_uncountable(self):
        path = os.path.join(self.directory, 'b.pdf')
        open(path, 'wb').write(b'%PDF-1.4\n%%EOF\n')
        self.assertIsNone(pack_check.page_count(path))


class ProvenanceTest(unittest.TestCase):
    def test_clean_requirements_have_no_problems(self):
        self.assertEqual(pack_check.provenance_problems(REQUIREMENTS), [])

    def test_a_limit_without_a_quote_is_a_problem(self):
        broken = json.loads(json.dumps(REQUIREMENTS))
        del broken['documents'][1]['quote']
        problems = pack_check.provenance_problems(broken)
        self.assertTrue(any('Statement of purpose' in problem for problem in problems))

    def test_an_unknown_source_is_a_problem(self):
        broken = json.loads(json.dumps(REQUIREMENTS))
        broken['documents'][0]['source'] = 'somewhere-else'
        problems = pack_check.provenance_problems(broken)
        self.assertTrue(any('not in sources' in problem for problem in problems))

    def test_a_missing_sources_list_is_a_problem(self):
        broken = json.loads(json.dumps(REQUIREMENTS))
        broken['sources'] = []
        self.assertIn('no sources recorded', pack_check.provenance_problems(broken))


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.pack = os.path.join(self.directory, 'pack')
        os.makedirs(self.pack)
        open(os.path.join(self.pack, 'curriculum-vitae.md'), 'w').write('one two three')
        open(os.path.join(self.pack, 'statement-of-purpose.md'), 'w').write('word ' * 100)
        open(os.path.join(self.pack, 'transcript.txt'), 'w').write('grades')

    def findings(self, requirements=REQUIREMENTS, today=datetime.date(2027, 1, 1)):
        return pack_check.check(requirements, pack_check.collect_files(self.pack), today=today)

    def test_complete_pack_has_no_problems(self):
        findings = self.findings()
        self.assertEqual(pack_check.problem_count(findings), 0)

    def test_missing_required_document(self):
        os.remove(os.path.join(self.pack, 'transcript.txt'))
        findings = self.findings()
        self.assertEqual(findings['missing'], ['Transcript'])

    def test_optional_document_is_not_required(self):
        findings = self.findings()
        self.assertEqual(findings['missing'], [])

    def test_over_the_word_limit(self):
        open(os.path.join(self.pack, 'statement-of-purpose.md'), 'w').write('word ' * 600)
        findings = self.findings()
        self.assertEqual(findings['over_words'], [('Statement of purpose', 600, 500)])

    def test_days_left(self):
        findings = self.findings(today=datetime.date(2027, 1, 10))
        self.assertEqual(findings['deadline_days'], 5)

    def test_passed_deadline_is_negative(self):
        findings = self.findings(today=datetime.date(2027, 2, 1))
        self.assertEqual(findings['deadline_days'], -17)

    def test_unrequested_file_is_listed_not_failed(self):
        open(os.path.join(self.pack, 'notes.md'), 'w').write('scratch')
        findings = self.findings()
        self.assertIn('notes.md', findings['extra_files'])
        self.assertEqual(pack_check.problem_count(findings), 0)

    def test_page_limit_is_checked(self):
        requirements = json.loads(json.dumps(REQUIREMENTS))
        requirements['documents'][0]['max_pages'] = 1
        os.remove(os.path.join(self.pack, 'curriculum-vitae.md'))
        make_pdf(os.path.join(self.pack, 'curriculum-vitae.pdf'), 3)
        findings = self.findings(requirements)
        self.assertEqual(findings['over_pages'], [('Curriculum vitae', 3, 1)])

    def test_render_mentions_the_deadline_and_the_problem(self):
        os.remove(os.path.join(self.pack, 'transcript.txt'))
        text = pack_check.render(self.findings(), REQUIREMENTS)
        self.assertIn('missing: Transcript', text)
        self.assertIn('days left', text)


class CommandLineTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.requirements = os.path.join(self.directory, 'requirements.json')
        with open(self.requirements, 'w') as handle:
            json.dump(REQUIREMENTS, handle)
        self.pack = os.path.join(self.directory, 'pack')
        os.makedirs(self.pack)
        open(os.path.join(self.pack, 'curriculum-vitae.md'), 'w').write('a b c')
        open(os.path.join(self.pack, 'statement-of-purpose.md'), 'w').write('word ' * 100)
        open(os.path.join(self.pack, 'transcript.txt'), 'w').write('grades')

    def test_complete_pack_exits_zero(self):
        self.assertEqual(pack_check.main(['--requirements', self.requirements,
                                          '--pack', self.pack, '--today', '2027-01-01']), 0)

    def test_missing_document_exits_one(self):
        os.remove(os.path.join(self.pack, 'transcript.txt'))
        self.assertEqual(pack_check.main(['--requirements', self.requirements,
                                          '--pack', self.pack, '--today', '2027-01-01']), 1)

    def test_verify_requirements_exits_zero_when_clean(self):
        self.assertEqual(pack_check.main(['--requirements', self.requirements,
                                          '--verify-requirements']), 0)

    def test_no_pack_and_no_verify_exits_two(self):
        self.assertEqual(pack_check.main(['--requirements', self.requirements]), 2)


if __name__ == '__main__':
    unittest.main()
