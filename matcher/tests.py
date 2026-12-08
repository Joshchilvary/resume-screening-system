import io
import os
import tempfile
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from docx import Document

from matcher.job_description_parser import extract_job_description_details, parse_job_description
from matcher.match_engine import match_resume_to_job
from matcher.resume_parser import extract_resume_info, extract_text_from_resume


def make_docx(text):
    doc = Document()
    for line in text.split('\n'):
        doc.add_paragraph(line)
    bio = io.BytesIO()
    doc.save(bio)
    bio.seek(0)
    return bio.getvalue()


def make_zip(files):
    """files: dict[name] = bytes"""
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, 'w') as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    bio.seek(0)
    return bio.getvalue()


class ParserTests(TestCase):
    def test_job_description_parsing(self):
        text = (
            "Job Title: Software Engineer\n"
            "Location: Lagos, Nigeria\n"
            "Degree: Bachelor's in Computer Science\n"
            "Experience: 3+ years of experience\n"
            "Skills: Python, Django, REST APIs, SQL, Git\n"
        )
        info = extract_job_description_details(text.lower())
        self.assertIn('bachelor', info['degrees'])
        self.assertEqual(info['experience'], 3)
        self.assertIn('lagos', info['locations'])
        self.assertIn('python', info['skills'])
        self.assertIn('django', info['skills'])
        self.assertIn('sql', info['skills'])

    def test_job_description_file_parsing(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'jd.txt'
            p.write_text("Need a nurse in Abuja. BSc required. 2 years experience. Patient care and BCLS.", encoding='utf-8')
            info = parse_job_description(p)
            self.assertEqual(info['experience'], 2)
            self.assertIn('abuja', info['locations'])
            self.assertIn('bachelor', info['degrees'])
            self.assertIn('nursing', info['skills']) if 'nursing' in info['skills'] else self.assertIn('patient care', info['skills'])

    def test_resume_parsing_from_docx(self):
        content = (
            "Jane Doe\n"
            "Lagos, Nigeria\n"
            "B.Sc. Computer Science\n"
            "5 years of experience in software development\n"
            "Skills: Python, Django, SQL, Git, REST APIs\n"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'resume.docx'
            p.write_bytes(make_docx(content))
            text = extract_text_from_resume(p)
            info = extract_resume_info(text)
            self.assertIn('bachelor', info['degrees'])
            self.assertEqual(info['experience'], 5)
            self.assertIn('lagos', info['locations'])
            self.assertIn('python', info['skills'])
            self.assertIn('django', info['skills'])


class MatchEngineTests(TestCase):
    def test_good_match(self):
        job = {'degrees': ['bachelor'], 'experience': 2, 'locations': ['lagos'], 'skills': ['python', 'django', 'sql']}
        resume = {'degrees': ['bachelor'], 'experience': 3, 'locations': ['lagos'], 'skills': ['python', 'django', 'sql', 'git']}
        result = match_resume_to_job(resume, job)
        self.assertGreaterEqual(result['score'], 0.5)
        self.assertEqual(result['match_label'], 'Good match')
        self.assertTrue(result['degree_match'])
        self.assertTrue(result['experience_match'])
        self.assertTrue(result['location_match'])
        self.assertEqual(result['missing_skills'], [])

    def test_poor_match(self):
        job = {'degrees': ['master'], 'experience': 5, 'locations': ['abuja'], 'skills': ['python', 'django', 'sql', 'aws']}
        resume = {'degrees': ['bachelor'], 'experience': 1, 'locations': ['lagos'], 'skills': ['excel']}
        result = match_resume_to_job(resume, job)
        self.assertLess(result['score'], 0.5)
        self.assertEqual(result['match_label'], 'Bad match')
        self.assertFalse(result['degree_match'])
        self.assertFalse(result['experience_match'])

    def test_partial_match(self):
        job = {'degrees': ['bachelor'], 'experience': 2, 'locations': ['lagos'], 'skills': ['python', 'django', 'sql', 'git']}
        resume = {'degrees': ['bachelor'], 'experience': 1, 'locations': ['lagos'], 'skills': ['python', 'sql']}
        result = match_resume_to_job(resume, job)
        self.assertGreaterEqual(result['score'], 0.0)
        self.assertLessEqual(result['score'], 1.0)
        self.assertIn('python', result['matched_skills'])
        self.assertIn('django', result['missing_skills'])


class UploadValidationTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_rejects_non_txt_job_description(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('jd.pdf', b'%PDF-1.4 fake', content_type='application/pdf')
                zip_bytes = make_zip({'r.docx': make_docx('hello')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'Job description must be a .txt file')

    def test_rejects_non_zip_resumes(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('jd.txt', b'Python developer needed', content_type='text/plain')
                bad = SimpleUploadedFile('resumes.rar', b'not a zip', content_type='application/octet-stream')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': bad})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'Resumes must be uploaded as a .zip file')

    def test_rejects_oversized_job_description(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_JOB_DESCRIPTION_UPLOAD_SIZE=10):
                jd = SimpleUploadedFile('jd.txt', b'This is too large', content_type='text/plain')
                zip_bytes = make_zip({'r.docx': make_docx('hello')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'too large')


class ZipSafetyTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_rejects_zip_slip_path(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('jd.txt', b'Python developer 2 years experience bachelor lagos', content_type='text/plain')
                bio = io.BytesIO()
                with zipfile.ZipFile(bio, 'w') as zf:
                    zf.writestr('../evil.docx', make_docx('evil'))
                bio.seek(0)
                rz = SimpleUploadedFile('resumes.zip', bio.read(), content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'unsafe paths')
                # Ensure the evil file was not written outside the temp extract area
                self.assertFalse((Path(td).parent / 'evil.docx').exists())

    def test_rejects_zip_with_no_supported_resumes(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('jd.txt', b'Python developer 2 years experience bachelor', content_type='text/plain')
                zip_bytes = make_zip({'notes.txt': b'just text'})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'No supported resume files')


class ScreeningWorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_successful_screening_creates_result_and_displays(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd_text = b"Software Engineer\nLocation: Lagos\nDegree: Bachelor's\nExperience: 2 years\nSkills: Python, Django, SQL\n"
                jd = SimpleUploadedFile('job.txt', jd_text, content_type='text/plain')
                resume_bytes = make_docx("John Doe\nLagos\nBSc Computer Science\n3 years experience\nPython Django SQL Git")
                zip_bytes = make_zip({'john_resume.docx': resume_bytes})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')

                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'john_resume.docx')
                self.assertContains(resp, 'Job Description:')

                output_dir = Path(td) / 'output'
                files = list(output_dir.glob('match_result_*.txt'))
                self.assertEqual(len(files), 1)
                content = files[0].read_text(encoding='utf-8')
                self.assertIn('Job Description: job.txt', content)
                self.assertIn('john_resume.docx', content)
                self.assertIn('Score:', content)

    def test_screening_get_renders_form(self):
        resp = self.client.get(reverse('screening'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Job Description')


class HistoryAndResultAccessTests(TestCase):
    def setUp(self):
        self.client = Client()

    def _make_result_file(self, media_root, name='match_result_20260101_120000.txt'):
        out = Path(media_root) / 'output'
        out.mkdir(parents=True, exist_ok=True)
        p = out / name
        p.write_text('Job Description: jd.txt\nResume ZIP: r.zip\nTimestamp: 20260101_120000\n\nScore: 0.5\nGood match\n', encoding='utf-8')
        return p

    def test_history_lists_results(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                resp = self.client.get(reverse('history'))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'jd.txt')

    def test_view_result(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                resp = self.client.get(reverse('view_result', args=['match_result_20260101_120000.txt']))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'Job Description: jd.txt')

    def test_download_result(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                resp = self.client.get(reverse('download_result', args=['match_result_20260101_120000.txt']))
                self.assertEqual(resp.status_code, 200)
                self.assertIn('attachment', resp.get('Content-Disposition', ''))
                resp.close()

    def test_delete_result(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                p = self._make_result_file(td)
                resp = self.client.post(reverse('history'), {'delete_file': p.name}, follow=True)
                self.assertEqual(resp.status_code, 200)
                self.assertFalse(p.exists())

    def test_clear_all(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td, 'match_result_20260101_120000.txt')
                self._make_result_file(td, 'match_result_20260102_120000.txt')
                resp = self.client.post(reverse('history'), {'clear_all': '1'}, follow=True)
                self.assertEqual(resp.status_code, 200)
                remaining = list((Path(td) / 'output').glob('*.txt'))
                self.assertEqual(remaining, [])


class PathTraversalProtectionTests(TestCase):
    def setUp(self):
        self.client = Client()

    def _make_result_file(self, media_root):
        out = Path(media_root) / 'output'
        out.mkdir(parents=True, exist_ok=True)
        p = out / 'match_result_20260101_120000.txt'
        p.write_text('Job Description: jd.txt\n', encoding='utf-8')
        return p

    def test_view_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                # Attempt to traverse to settings.py (exists in project) via crafted name
                resp = self.client.get(reverse('view_result', args=['..\\..\\resume_matcher\\settings.py']))
                self.assertEqual(resp.status_code, 404)

    def test_view_rejects_non_matching_filename(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                # Create a file that doesn't match the expected pattern
                out = Path(td) / 'output'
                out.mkdir(parents=True, exist_ok=True)
                (out / 'secret.txt').write_text('secret', encoding='utf-8')
                resp = self.client.get(reverse('view_result', args=['secret.txt']))
                self.assertEqual(resp.status_code, 404)

    def test_download_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                resp = self.client.get(reverse('download_result', args=['..\\..\\resume_matcher\\settings.py']))
                self.assertEqual(resp.status_code, 404)

    def test_delete_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                self._make_result_file(td)
                # Create a sentinel file outside output that must NOT be deleted
                sentinel = Path(td) / 'sentinel.txt'
                sentinel.write_text('do not delete', encoding='utf-8')
                resp = self.client.post(reverse('history'), {'delete_file': '../sentinel.txt'})
                self.assertEqual(resp.status_code, 302)  # redirects with error message
                self.assertTrue(sentinel.exists())

    def test_download_rejects_arbitrary_file(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                out = Path(td) / 'output'
                out.mkdir(parents=True, exist_ok=True)
                (out / 'notes.txt').write_text('nope', encoding='utf-8')
                resp = self.client.get(reverse('download_result', args=['notes.txt']))
                self.assertEqual(resp.status_code, 404)
