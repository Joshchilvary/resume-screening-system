import os
import re
import shutil
import zipfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db import DatabaseError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import escape
from django.utils.text import get_valid_filename
from django.views.decorators.http import require_POST

from .forms import LoginForm, RegisterForm, ResumeMatchForm
from .job_description_parser import parse_job_description
from .match_engine import match_resume_to_job
from .models import ResumeResult, ScreeningRun
from .resume_parser import extract_resume_info, extract_text_from_resume


ALLOWED_RESUME_EXTENSIONS = {'.docx'}


def home(request):
    return render(request, 'matcher/home.html')


def healthz(request):
    return HttpResponse('ok', content_type='text/plain')


class UserLoginView(LoginView):
    template_name = 'matcher/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_invalid(self, form):
        messages.error(self.request, 'Invalid username or password.')
        return super().form_invalid(form)


class UserLogoutView(LogoutView):
    next_page = 'login'
    http_method_names = ['post', 'options']

    def dispatch(self, request, *args, **kwargs):
        if request.method.lower() != 'post':
            messages.error(request, 'Please use the logout button to sign out.')
            return redirect('login')
        return super().dispatch(request, *args, **kwargs)


def register(request):
    if request.user.is_authenticated:
        return redirect('screening')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Account created successfully. Please log in.')
            return redirect('login')
    else:
        form = RegisterForm()
    return render(request, 'matcher/register.html', {'form': form})


def _safe_extract_zip(zip_file, dest_dir):
    max_files = getattr(settings, 'MAX_RESUMES_IN_ZIP', 200)
    max_file_size = getattr(settings, 'MAX_RESUME_FILE_SIZE', 5 * 1024 * 1024)
    max_total = getattr(settings, 'MAX_ZIP_EXTRACTED_SIZE', 100 * 1024 * 1024)
    dest = Path(dest_dir).resolve()
    total_extracted = 0
    extracted = []

    with zipfile.ZipFile(zip_file, 'r') as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > max_files:
            raise ValueError(f'ZIP contains too many files (max {max_files}).')
        for info in infos:
            name = info.filename
            # Reject absolute paths and traversal
            if name.startswith('/') or name.startswith('\\') or '..' in Path(name).parts:
                raise ValueError('ZIP contains unsafe paths.')
            # Skip macOS/resource junk
            base_name = Path(name).name
            if not base_name or base_name.startswith('._') or base_name.startswith('.'):
                continue
            ext = Path(base_name).suffix.lower()
            if ext not in ALLOWED_RESUME_EXTENSIONS:
                # Ignore non-resume files instead of failing the whole batch
                continue
            # Metadata precheck (fast fail); actual bytes are enforced during extraction.
            if info.file_size > max_file_size:
                raise ValueError(f'File "{base_name}" exceeds the per-file size limit.')
            if total_extracted + info.file_size > max_total:
                raise ValueError('ZIP extracted content exceeds the allowed total size.')

            target = (dest / base_name).resolve()
            if dest not in target.parents:
                raise ValueError('ZIP contains unsafe paths.')
            # Avoid collisions by prefixing if needed
            if target.exists():
                stem, suffix = target.stem, target.suffix
                i = 1
                while target.exists():
                    target = dest / f'{stem}_{i}{suffix}'
                    i += 1

            written = 0
            try:
                with zf.open(info) as src, open(target, 'wb') as out:
                    while True:
                        chunk = src.read(64 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > max_file_size:
                            raise ValueError(f'File "{base_name}" exceeds the per-file size limit.')
                        if total_extracted + written > max_total:
                            raise ValueError('ZIP extracted content exceeds the allowed total size.')
                        out.write(chunk)
            except Exception:
                try:
                    if target.exists():
                        target.unlink()
                except OSError:
                    pass
                raise

            total_extracted += written
            extracted.append(target)

    if not extracted:
        raise ValueError('No supported resume files (.docx) were found in the ZIP.')
    return extracted


def _build_highlighted_result(raw_text):
    # Escape everything first, then insert our safe badges.
    safe = escape(raw_text)
    safe = safe.replace('Good match', '<span class="badge bg-success">Good match</span>')
    safe = safe.replace('Bad match', '<span class="badge bg-danger">Bad match</span>')
    # Highlight scores
    safe = re.sub(r'(Score:\s*)(\d+(?:\.\d+)?)', r"\1<strong class='text-primary'>\2</strong>", safe)
    return safe


def _score_to_decimal(value):
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        dec = Decimal('0')
    if dec < Decimal('0'):
        dec = Decimal('0')
    if dec > Decimal('1'):
        dec = Decimal('1')
    return dec.quantize(Decimal('0.0001'))


def _build_report_text(job_description_name, resume_zip_name, timestamp, match_results):
    lines = [
        f"Job Description: {job_description_name}",
        f"Resume ZIP: {resume_zip_name}",
        f"Timestamp: {timestamp}",
        "",
    ]
    for i, match in enumerate(match_results, start=1):
        lines.append(f"--- Resume {i}: {match['resume_name']} ---")
        lines.append(f"Score: {match['score']}")
        lines.append(f"{match['match_label']}")
        lines.append(f"Location Match: {match['location_match']}")
        lines.append(f"Degree Match: {match['degree_match']}")
        lines.append(f"Experience Match: {match['experience_match']} ({match['resume_experience']} years)")
        lines.append(f"Skills Matched: {match['matched_skills']}")
        lines.append(f"Missing Skills: {match['missing_skills']}")
        lines.append("")
    return "\n".join(lines)


@login_required
def screening(request):
    context = {}
    if request.method == 'POST':
        form = ResumeMatchForm(request.POST, request.FILES)
        if form.is_valid():
            jd_file = request.FILES['job_description']
            zip_file = request.FILES['resume_zip']

            upload_dir = Path(settings.MEDIA_ROOT) / 'uploads'
            upload_dir.mkdir(parents=True, exist_ok=True)

            jd_name = get_valid_filename(jd_file.name) or 'job_description.txt'
            timestamp_token = datetime.now().strftime('%Y%m%d%H%M%S%f')
            jd_path = upload_dir / f'{timestamp_token}_{jd_name}'
            temp_dir = Path(settings.MEDIA_ROOT) / 'temp_extracts' / f'run_{timestamp_token}'
            jd_created = False
            temp_dir_created = False

            try:
                with open(jd_path, 'wb+') as f:
                    jd_created = True
                    for chunk in jd_file.chunks():
                        f.write(chunk)

                temp_dir.mkdir(parents=True, exist_ok=True)
                temp_dir_created = True

                job_data = parse_job_description(jd_path)

                resume_files = _safe_extract_zip(zip_file, temp_dir)
                match_results = []

                for resume_path in resume_files:
                    resume_text = extract_text_from_resume(resume_path)
                    resume_data = extract_resume_info(resume_text)
                    match = match_resume_to_job(resume_data, job_data)
                    match['resume_name'] = resume_path.name
                    match['resume_text'] = resume_text
                    match_results.append(match)

                match_results = sorted(match_results, key=lambda x: x['score'], reverse=True)

                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                report_text = _build_report_text(jd_name, get_valid_filename(zip_file.name) or 'resumes.zip', timestamp, match_results)

                total_candidates = len(match_results)
                good_match_count = sum(1 for m in match_results if float(m['score']) >= 0.5)
                bad_match_count = total_candidates - good_match_count
                average_score = (sum(float(m['score']) for m in match_results) / total_candidates) if total_candidates else 0.0
                required_experience_years = int(job_data.get('experience', 0) or 0)

                with transaction.atomic():
                    run = ScreeningRun.objects.create(
                        owner=request.user,
                        job_description_name=jd_name,
                        resume_zip_name=get_valid_filename(zip_file.name) or 'resumes.zip',
                        status=ScreeningRun.Status.COMPLETED,
                        total_candidates=total_candidates,
                        average_score=_score_to_decimal(average_score),
                        good_match_count=good_match_count,
                        bad_match_count=bad_match_count,
                        report_text=report_text,
                    )
                    ResumeResult.objects.bulk_create([
                        ResumeResult(
                            screening_run=run,
                            resume_name=match['resume_name'],
                            score=_score_to_decimal(match['score']),
                            match_label=match['match_label'],
                            resume_experience_years=int(match.get('resume_experience', 0) or 0),
                            required_experience_years=required_experience_years,
                            degree_match=bool(match.get('degree_match')),
                            experience_match=bool(match.get('experience_match')),
                            location_match=bool(match.get('location_match')),
                            matched_skills=list(match.get('matched_skills', [])),
                            missing_skills=list(match.get('missing_skills', [])),
                            rank=index,
                        )
                        for index, match in enumerate(match_results, start=1)
                    ])

                context['full_result'] = _build_highlighted_result(report_text)
                context['match_results'] = match_results
                context['job_description_name'] = jd_name
                context['run_id'] = run.id
            except (ValueError, zipfile.BadZipFile) as e:
                form.add_error('resume_zip', str(e))
            except DatabaseError:
                raise
            except Exception:
                form.add_error(None, 'An error occurred while processing the uploaded files. Please verify the files and try again.')
            finally:
                # Clean up temporary extraction and uploaded JD copy for this request.
                if temp_dir_created and temp_dir.exists():
                    shutil.rmtree(temp_dir, ignore_errors=True)
                if jd_created and jd_path.exists():
                    try:
                        jd_path.unlink()
                    except OSError:
                        pass
        # if invalid, fall through and render errors
    else:
        form = ResumeMatchForm()

    context['form'] = form
    return render(request, 'matcher/screening.html', context)


@login_required
def history(request):
    if request.method == 'POST':
        if 'delete_run_id' in request.POST:
            run_id = request.POST.get('delete_run_id')
            try:
                run = ScreeningRun.objects.get(id=run_id, owner=request.user)
            except (ScreeningRun.DoesNotExist, ValueError, TypeError):
                messages.error(request, 'Screening run not found.')
                return redirect('history')
            run.delete()
            messages.success(request, 'Screening run deleted.')
            return redirect('history')
        messages.error(request, 'Invalid history action.')
        return redirect('history')

    query = (request.GET.get('q') or '').strip()
    runs = ScreeningRun.objects.filter(owner=request.user)
    if query:
        runs = runs.filter(job_description_name__icontains=query)

    history_items = []
    for run in runs:
        history_items.append({
            'id': run.id,
            'file': str(run.id),
            'job_description': run.job_description_name,
            'resume_zip': run.resume_zip_name,
            'timestamp': run.created_at.strftime('%Y%m%d_%H%M%S'),
            'created_at': run.created_at,
            'total_candidates': run.total_candidates,
            'average_score': run.average_score,
        })

    return render(request, 'matcher/history.html', {
        'history': history_items,
        'total_results': len(history_items),
        'query': query,
    })


@login_required
def view_result(request, run_id):
    run = get_object_or_404(ScreeningRun, id=run_id, owner=request.user)
    return render(request, 'matcher/view_result.html', {
        'filename': run.job_description_name,
        'run': run,
        'content': run.report_text,
    })


@login_required
def download_result(request, run_id):
    run = get_object_or_404(ScreeningRun, id=run_id, owner=request.user)
    safe_name = get_valid_filename(f"{Path(run.job_description_name).stem}_match_result.txt") or 'match_result.txt'
    response = HttpResponse(run.report_text, content_type='text/plain; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{safe_name}"'
    return response


@login_required
def analytics(request):
    runs = ScreeningRun.objects.filter(owner=request.user).order_by('created_at')
    job_names = []
    scores = []
    total_resumes = 0
    good_matches = 0
    bad_matches = 0

    for run in runs:
        job_names.append(run.job_description_name)
        scores.append(float(run.average_score))
        total_resumes += run.total_candidates
        good_matches += run.good_match_count
        bad_matches += run.bad_match_count

    average_score = round(sum(scores) / len(scores), 2) if scores else 0

    return render(request, 'matcher/analytics.html', {
        'job_names': job_names,
        'scores': scores,
        'total_resumes': total_resumes,
        'average_score': average_score,
        'good_matches': good_matches,
        'bad_matches': bad_matches,
    })
