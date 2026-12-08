import io
import os
import shutil
import tempfile
import uuid
import zipfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from docx import Document

from matcher.job_description_parser import extract_job_description_details, parse_job_description
from matcher.match_engine import match_resume_to_job
from matcher.models import ResumeResult, ScreeningRun
from matcher.resume_parser import extract_resume_info, extract_text_from_resume
from matcher.views import _safe_extract_zip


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
        self.user = get_user_model().objects.create_user(username='uploader', password='StrongPass123!')
        self.client.force_login(self.user)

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
        self.user = get_user_model().objects.create_user(username='zipuser', password='StrongPass123!')
        self.client.force_login(self.user)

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

    def test_rejects_zip_with_too_many_files(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_RESUMES_IN_ZIP=1):
                jd = SimpleUploadedFile('jd.txt', b'Python developer 2 years experience bachelor', content_type='text/plain')
                zip_bytes = make_zip({'a.docx': make_docx('A python developer'), 'b.docx': make_docx('B python developer')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'ZIP contains too many files')
                self.assertEqual(ScreeningRun.objects.count(), 0)
                self.assertFalse(any((Path(td) / 'temp_extracts').rglob('*'))) if (Path(td) / 'temp_extracts').exists() else None

    def test_rejects_member_exceeding_per_file_limit_by_actual_bytes(self):
        payload = b'A' * 200
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_RESUME_FILE_SIZE=50):
                bio = io.BytesIO()
                with zipfile.ZipFile(bio, 'w') as zf:
                    zf.writestr('big.docx', payload)
                bio.seek(0)
                dest = Path(td) / 'extract'
                dest.mkdir()
                with self.assertRaises(ValueError) as ctx:
                    _safe_extract_zip(bio, dest)
                self.assertIn('per-file size limit', str(ctx.exception))
                self.assertEqual(list(dest.glob('*')), [])

    def test_rejects_total_extracted_size_limit_by_actual_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_RESUME_FILE_SIZE=100, MAX_ZIP_EXTRACTED_SIZE=120):
                bio = io.BytesIO()
                with zipfile.ZipFile(bio, 'w') as zf:
                    zf.writestr('a.docx', b'A' * 80)
                    zf.writestr('b.docx', b'B' * 80)
                bio.seek(0)
                dest = Path(td) / 'extract'
                dest.mkdir()
                with self.assertRaises(ValueError) as ctx:
                    _safe_extract_zip(bio, dest)
                self.assertIn('total size', str(ctx.exception))
                extracted = list(dest.glob('*.docx'))
                self.assertLessEqual(len(extracted), 1)
                self.assertLessEqual(sum(p.stat().st_size for p in extracted), 120)

    def test_rejects_when_actual_bytes_exceed_limit_despite_small_metadata(self):
        payload = b'X' * 200
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_RESUME_FILE_SIZE=50, MAX_ZIP_EXTRACTED_SIZE=500):
                bio = io.BytesIO()
                with zipfile.ZipFile(bio, 'w') as zf:
                    zf.writestr('lied.docx', payload)
                bio.seek(0)

                real_zip = zipfile.ZipFile(bio, 'r')
                real_infos = real_zip.infolist()

                class FakeZip:
                    def __enter__(self):
                        return self
                    def __exit__(self, exc_type, exc, tb):
                        real_zip.close()
                        return False
                    def infolist(self):
                        fakes = []
                        for info in real_infos:
                            fake = zipfile.ZipInfo(info.filename)
                            fake.file_size = 1  # underreported metadata
                            fake.compress_size = info.compress_size
                            fake.compress_type = info.compress_type
                            fakes.append(fake)
                        return fakes
                    def open(self, info, *args, **kwargs):
                        return real_zip.open(info.filename)

                dest = Path(td) / 'extract'
                dest.mkdir()
                with patch('matcher.views.zipfile.ZipFile', return_value=FakeZip()):
                    with self.assertRaises(ValueError) as ctx:
                        _safe_extract_zip(bio, dest)
                self.assertIn('per-file size limit', str(ctx.exception))
                self.assertEqual(list(dest.glob('*.docx')), [])

    def test_partial_extraction_cleanup_after_limit_failure_via_screening(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td, MAX_RESUME_FILE_SIZE=100, MAX_ZIP_EXTRACTED_SIZE=120):
                jd = SimpleUploadedFile('jd.txt', b'Python developer 2 years experience bachelor lagos', content_type='text/plain')
                bio = io.BytesIO()
                with zipfile.ZipFile(bio, 'w') as zf:
                    zf.writestr('a.docx', b'A' * 80)
                    zf.writestr('b.docx', b'B' * 80)
                bio.seek(0)
                rz = SimpleUploadedFile('resumes.zip', bio.read(), content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'total size')
                self.assertEqual(ScreeningRun.objects.count(), 0)
                # Temp extract dir and JD upload must be cleaned
                if (Path(td) / 'temp_extracts').exists():
                    self.assertEqual(list((Path(td) / 'temp_extracts').rglob('*.docx')), [])
                    self.assertEqual(list((Path(td) / 'temp_extracts').rglob('*run_*')), [])
                self.assertFalse(any((Path(td) / 'uploads').glob('*.txt')))

    def test_valid_zip_extracts_safely(self):
        with tempfile.TemporaryDirectory() as td:
            bio = io.BytesIO()
            with zipfile.ZipFile(bio, 'w') as zf:
                zf.writestr('resume.docx', b'PK-safe-test-content')
                zf.writestr('__MACOSX/._resume.docx', b'junk')
                zf.writestr('notes.txt', b'ignore me')
            bio.seek(0)
            dest = Path(td) / 'extract'
            dest.mkdir()
            extracted = _safe_extract_zip(bio, dest)
            self.assertEqual(len(extracted), 1)
            self.assertEqual(extracted[0].name, 'resume.docx')
            self.assertTrue(extracted[0].exists())


class ScreeningWorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='screener', password='StrongPass123!')
        self.client.force_login(self.user)

    def test_cleanup_when_jd_write_fails(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('job.txt', b'Software Engineer Python 2 years bachelor lagos', content_type='text/plain')
                zip_bytes = make_zip({'john_resume.docx': make_docx('John Doe Lagos BSc 3 years Python Django SQL')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')

                real_open = open
                def failing_open(path, mode='r', *args, **kwargs):
                    if str(path).endswith('.txt') and 'wb' in mode:
                        f = real_open(path, mode, *args, **kwargs)
                        original_write = f.write
                        def bad_write(data):
                            original_write(data)
                            raise OSError('simulated disk write failure')
                        f.write = bad_write
                        return f
                    return real_open(path, mode, *args, **kwargs)

                with patch('builtins.open', side_effect=failing_open):
                    resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})

                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'An error occurred while processing the uploaded files')
                self.assertEqual(ScreeningRun.objects.count(), 0)
                self.assertFalse(any((Path(td) / 'uploads').glob('*.txt')))
                self.assertFalse((Path(td) / 'temp_extracts').exists() and any((Path(td) / 'temp_extracts').rglob('*')))

    def test_cleanup_when_temp_dir_creation_fails_after_jd_saved(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('job.txt', b'Software Engineer Python 2 years bachelor lagos', content_type='text/plain')
                zip_bytes = make_zip({'john_resume.docx': make_docx('John Doe Lagos BSc 3 years Python Django SQL')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')

                real_mkdir = Path.mkdir
                def failing_mkdir(self, *args, **kwargs):
                    if self.name.startswith('run_') and 'temp_extracts' in str(self):
                        raise OSError('simulated mkdir failure')
                    return real_mkdir(self, *args, **kwargs)

                with patch('matcher.views.Path.mkdir', autospec=True, side_effect=failing_mkdir):
                    resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})

                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'An error occurred while processing the uploaded files')
                self.assertEqual(ScreeningRun.objects.count(), 0)
                self.assertFalse(any((Path(td) / 'uploads').glob('*.txt')))
                self.assertFalse((Path(td) / 'temp_extracts').exists() and any((Path(td) / 'temp_extracts').rglob('*')))

    def test_cleanup_when_processing_fails_after_temp_resources_created(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('job.txt', b'Software Engineer Python 2 years bachelor lagos', content_type='text/plain')
                zip_bytes = make_zip({'john_resume.docx': make_docx('John Doe Lagos BSc 3 years Python Django SQL')})
                rz = SimpleUploadedFile('resumes.zip', zip_bytes, content_type='application/zip')

                with patch('matcher.views.match_resume_to_job', side_effect=RuntimeError('boom')):
                    resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': rz})

                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'An error occurred while processing the uploaded files')
                self.assertEqual(ScreeningRun.objects.count(), 0)
                self.assertEqual(ResumeResult.objects.count(), 0)
                self.assertFalse(any((Path(td) / 'uploads').glob('*.txt')))
                self.assertFalse((Path(td) / 'temp_extracts').exists() and any((Path(td) / 'temp_extracts').rglob('*')))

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

                self.assertEqual(ScreeningRun.objects.filter(owner=self.user).count(), 1)
                run = ScreeningRun.objects.get(owner=self.user)
                self.assertEqual(run.job_description_name, 'job.txt')
                self.assertEqual(run.resume_zip_name, 'resumes.zip')
                self.assertEqual(run.status, ScreeningRun.Status.COMPLETED)
                self.assertEqual(run.total_candidates, 1)
                self.assertEqual(run.good_match_count, 1)
                self.assertEqual(run.bad_match_count, 0)
                self.assertGreater(float(run.average_score), 0.5)
                self.assertEqual(run.results.count(), 1)
                result = run.results.get()
                self.assertEqual(result.resume_name, 'john_resume.docx')
                self.assertEqual(result.match_label, 'Good match')
                self.assertTrue(result.degree_match)
                self.assertIn('python', [s.lower() for s in result.matched_skills])

                # No persistent uploaded/temp files should remain
                self.assertFalse((Path(td) / 'uploads').exists() and any((Path(td) / 'uploads').glob('*')))
                self.assertFalse((Path(td) / 'temp_extracts').exists() and any((Path(td) / 'temp_extracts').rglob('*')))

    def test_screening_get_renders_form(self):
        resp = self.client.get(reverse('screening'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Job Description')


class HistoryAndResultAccessTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='historyuser', password='StrongPass123!')
        self.client.force_login(self.user)

    def _make_run(self, owner=None, jd_name='jd.txt'):
        owner = owner or self.user
        run = ScreeningRun.objects.create(
            owner=owner,
            job_description_name=jd_name,
            resume_zip_name='resumes.zip',
            status=ScreeningRun.Status.COMPLETED,
            total_candidates=1,
            average_score=Decimal('0.5000'),
            good_match_count=1,
            bad_match_count=0,
            report_text=f'Job Description: {jd_name}\nResume ZIP: resumes.zip\nTimestamp: 20260101_120000\n\nScore: 0.5\nGood match\n',
        )
        ResumeResult.objects.create(
            screening_run=run,
            resume_name='resume.docx',
            score=Decimal('0.5000'),
            match_label='Good match',
            resume_experience_years=2,
            required_experience_years=1,
            degree_match=True,
            experience_match=True,
            location_match=False,
            matched_skills=['python'],
            missing_skills=[],
            rank=1,
        )
        return run

    def test_history_lists_results(self):
        self._make_run()
        resp = self.client.get(reverse('history'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'jd.txt')

    def test_view_result(self):
        run = self._make_run()
        resp = self.client.get(reverse('view_result', args=[run.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Job Description: jd.txt')

    def test_download_result(self):
        run = self._make_run()
        resp = self.client.get(reverse('download_result', args=[run.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('attachment', resp.get('Content-Disposition', ''))
        self.assertIn('Job Description: jd.txt', resp.content.decode('utf-8'))
        resp.close()

    def test_delete_result(self):
        run = self._make_run()
        resp = self.client.post(reverse('history'), {'delete_run_id': str(run.id)}, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(ScreeningRun.objects.filter(id=run.id).exists())
        self.assertEqual(ResumeResult.objects.count(), 0)

    def test_delete_nonexistent_run_returns_not_found_message(self):
        resp = self.client.post(reverse('history'), {'delete_run_id': str(uuid.uuid4())}, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Screening run not found.')


class OwnershipIsolationTests(TestCase):
    def setUp(self):
        self.client = Client()
        User = get_user_model()
        self.user_a = User.objects.create_user(username='usera', password='StrongPass123!')
        self.user_b = User.objects.create_user(username='userb', password='StrongPass123!')

    def _make_run(self, owner, jd_name):
        run = ScreeningRun.objects.create(
            owner=owner,
            job_description_name=jd_name,
            resume_zip_name='resumes.zip',
            status=ScreeningRun.Status.COMPLETED,
            total_candidates=1,
            average_score=Decimal('0.7500'),
            good_match_count=1,
            bad_match_count=0,
            report_text=f'Job Description: {jd_name}\nScore: 0.75\nGood match\n',
        )
        ResumeResult.objects.create(
            screening_run=run,
            resume_name='candidate.docx',
            score=Decimal('0.7500'),
            match_label='Good match',
            rank=1,
        )
        return run

    def test_history_is_scoped_to_current_user(self):
        self._make_run(self.user_a, 'a_job.txt')
        self._make_run(self.user_b, 'b_job.txt')
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse('history'))
        self.assertContains(resp, 'a_job.txt')
        self.assertNotContains(resp, 'b_job.txt')

    def test_user_cannot_view_other_users_result(self):
        run_b = self._make_run(self.user_b, 'b_job.txt')
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse('view_result', args=[run_b.id]))
        self.assertEqual(resp.status_code, 404)

    def test_user_cannot_download_other_users_report(self):
        run_b = self._make_run(self.user_b, 'b_job.txt')
        self.client.force_login(self.user_a)
        resp = self.client.get(reverse('download_result', args=[run_b.id]))
        self.assertEqual(resp.status_code, 404)

    def test_user_cannot_delete_other_users_run(self):
        run_b = self._make_run(self.user_b, 'b_job.txt')
        self.client.force_login(self.user_a)
        resp = self.client.post(reverse('history'), {'delete_run_id': str(run_b.id)})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(ScreeningRun.objects.filter(id=run_b.id).exists())

    def test_invalid_uuid_does_not_expose_records(self):
        self._make_run(self.user_b, 'b_job.txt')
        self.client.force_login(self.user_a)
        resp = self.client.get('/view/00000000-0000-0000-0000-000000000000/')
        self.assertEqual(resp.status_code, 404)


class AuthProtectionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='owner', password='StrongPass123!')
        self.run = ScreeningRun.objects.create(
            owner=self.user,
            job_description_name='jd.txt',
            resume_zip_name='resumes.zip',
            report_text='Job Description: jd.txt\n',
        )

    def test_anonymous_cannot_access_screening(self):
        resp = self.client.get(reverse('screening'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_anonymous_cannot_access_history(self):
        resp = self.client.get(reverse('history'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_anonymous_cannot_access_result(self):
        resp = self.client.get(reverse('view_result', args=[self.run.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_anonymous_cannot_access_download(self):
        resp = self.client.get(reverse('download_result', args=[self.run.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_anonymous_cannot_access_analytics(self):
        resp = self.client.get(reverse('analytics'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)

    def test_anonymous_cannot_delete_record(self):
        resp = self.client.post(reverse('history'), {'delete_run_id': str(self.run.id)})
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('login'), resp.url)
        self.assertTrue(ScreeningRun.objects.filter(id=self.run.id).exists())


class DatabasePersistenceTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='persist', password='StrongPass123!')
        self.client.force_login(self.user)

    def test_failed_processing_does_not_create_completed_run(self):
        with tempfile.TemporaryDirectory() as td:
            with override_settings(MEDIA_ROOT=td):
                jd = SimpleUploadedFile('jd.txt', b'Python developer 2 years experience bachelor', content_type='text/plain')
                bad_zip = SimpleUploadedFile('resumes.zip', b'not-a-real-zip', content_type='application/zip')
                resp = self.client.post(reverse('screening'), {'job_description': jd, 'resume_zip': bad_zip})
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(ScreeningRun.objects.count(), 0)
                self.assertEqual(ResumeResult.objects.count(), 0)

    def test_analytics_scoped_to_user(self):
        other = get_user_model().objects.create_user(username='other', password='StrongPass123!')
        ScreeningRun.objects.create(
            owner=self.user,
            job_description_name='mine.txt',
            resume_zip_name='mine.zip',
            report_text='r',
            total_candidates=2,
            average_score=Decimal('0.8000'),
            good_match_count=2,
            bad_match_count=0,
        )
        ScreeningRun.objects.create(
            owner=other,
            job_description_name='theirs.txt',
            resume_zip_name='theirs.zip',
            report_text='r',
            total_candidates=5,
            average_score=Decimal('0.2000'),
            good_match_count=0,
            bad_match_count=5,
        )
        resp = self.client.get(reverse('analytics'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'mine.txt')
        self.assertNotContains(resp, 'theirs.txt')
        self.assertEqual(resp.context['total_resumes'], 2)
        self.assertEqual(resp.context['good_matches'], 2)
        self.assertEqual(resp.context['bad_matches'], 0)



class RegistrationTests(TestCase):
    def setUp(self):
        self.client = Client()

    def test_register_page_renders(self):
        resp = self.client.get(reverse('register'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Create account')

    def test_successful_registration_redirects_to_login_and_hashes_password(self):
        resp = self.client.post(reverse('register'), {
            'username': 'newuser',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertRedirects(resp, reverse('login'))
        user = get_user_model().objects.get(username='newuser')
        self.assertNotEqual(user.password, 'StrongPass123!')
        self.assertTrue(user.check_password('StrongPass123!'))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_duplicate_username_rejected(self):
        get_user_model().objects.create_user(username='alice', password='StrongPass123!')
        resp = self.client.post(reverse('register'), {
            'username': 'alice',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'A user with that username already exists.')

    def test_password_mismatch_rejected(self):
        resp = self.client.post(reverse('register'), {
            'username': 'bob',
            'password1': 'StrongPass123!',
            'password2': 'DifferentPass123!',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username='bob').exists())
        form = resp.context['form']
        self.assertIn('password2', form.errors)

    def test_weak_password_rejected(self):
        resp = self.client.post(reverse('register'), {
            'username': 'weakling',
            'password1': '123',
            'password2': '123',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username='weakling').exists())
        form = resp.context['form']
        self.assertTrue(form.errors)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = get_user_model().objects.create_user(username='tester', password='StrongPass123!')

    def test_login_page_renders(self):
        resp = self.client.get(reverse('login'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Log in')

    def test_successful_login(self):
        resp = self.client.post(reverse('login'), {
            'username': 'tester',
            'password': 'StrongPass123!',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.url.endswith(reverse('screening')))
        resp2 = self.client.get(reverse('home'))
        self.assertTrue(resp2.context['user'].is_authenticated)

    def test_invalid_credentials(self):
        resp = self.client.post(reverse('login'), {
            'username': 'tester',
            'password': 'wrong-password',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Invalid username or password.')
        resp2 = self.client.get(reverse('home'))
        self.assertFalse(resp2.context['user'].is_authenticated)

    def test_logout_requires_post(self):
        self.client.login(username='tester', password='StrongPass123!')
        resp = self.client.get(reverse('logout'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('login'))
        resp2 = self.client.get(reverse('home'))
        self.assertTrue(resp2.context['user'].is_authenticated)

    def test_logout_post_clears_session(self):
        self.client.login(username='tester', password='StrongPass123!')
        resp = self.client.post(reverse('logout'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('login'))
        resp2 = self.client.get(reverse('home'))
        self.assertFalse(resp2.context['user'].is_authenticated)


class ModelTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user1 = User.objects.create_user(username='owner1', password='StrongPass123!')
        self.user2 = User.objects.create_user(username='owner2', password='StrongPass123!')

    def test_screening_run_created_with_owner(self):
        run = ScreeningRun.objects.create(
            owner=self.user1,
            job_description_name='jd.txt',
            resume_zip_name='resumes.zip',
            status=ScreeningRun.Status.COMPLETED,
            total_candidates=2,
            average_score='0.7500',
            good_match_count=1,
            bad_match_count=1,
            report_text='Job Description: jd.txt\n',
        )
        self.assertEqual(run.owner, self.user1)
        self.assertEqual(str(run.status), 'completed')
        self.assertIsNotNone(run.created_at)
        self.assertEqual(run.results.count(), 0)

    def test_resume_result_belongs_to_screening_run(self):
        run = ScreeningRun.objects.create(
            owner=self.user1,
            job_description_name='jd.txt',
            resume_zip_name='resumes.zip',
            report_text='report',
        )
        result = ResumeResult.objects.create(
            screening_run=run,
            resume_name='alice.docx',
            score='0.8000',
            match_label='Good match',
            resume_experience_years=3,
            required_experience_years=2,
            degree_match=True,
            experience_match=True,
            location_match=False,
            matched_skills=['python', 'django'],
            missing_skills=['aws'],
            rank=1,
        )
        self.assertEqual(result.screening_run, run)
        self.assertEqual(run.results.count(), 1)
        self.assertEqual(run.results.first().resume_name, 'alice.docx')
        self.assertEqual(run.results.first().matched_skills, ['python', 'django'])

    def test_deleting_screening_run_cascades_to_results(self):
        run = ScreeningRun.objects.create(
            owner=self.user1,
            job_description_name='jd.txt',
            resume_zip_name='resumes.zip',
            report_text='report',
        )
        ResumeResult.objects.create(
            screening_run=run,
            resume_name='a.docx',
            score='0.5000',
            match_label='Good match',
            rank=1,
        )
        ResumeResult.objects.create(
            screening_run=run,
            resume_name='b.docx',
            score='0.2000',
            match_label='Bad match',
            rank=2,
        )
        run.delete()
        self.assertEqual(ResumeResult.objects.count(), 0)

    def test_different_users_can_own_different_runs(self):
        run1 = ScreeningRun.objects.create(
            owner=self.user1,
            job_description_name='jd1.txt',
            resume_zip_name='r1.zip',
            report_text='r1',
        )
        run2 = ScreeningRun.objects.create(
            owner=self.user2,
            job_description_name='jd2.txt',
            resume_zip_name='r2.zip',
            report_text='r2',
        )
        self.assertEqual(ScreeningRun.objects.filter(owner=self.user1).count(), 1)
        self.assertEqual(ScreeningRun.objects.filter(owner=self.user2).count(), 1)
        self.assertNotEqual(run1.owner, run2.owner)
