import os
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils.html import escape
from django.utils.text import get_valid_filename

from .forms import ResumeMatchForm
from .job_description_parser import parse_job_description
from .match_engine import match_resume_to_job
from .resume_parser import extract_resume_info, extract_text_from_resume


ALLOWED_RESUME_EXTENSIONS = {'.docx'}
OUTPUT_DIR_NAME = 'output'
RESULT_FILENAME_RE = re.compile(r'^match_result_\d{8}_\d{6}\.txt$')


def home(request):
    return render(request, 'matcher/home.html')


def _output_dir():
    path = Path(settings.MEDIA_ROOT) / OUTPUT_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_result_path(filename):
    # Only allow our own generated filenames to prevent path traversal / arbitrary reads.
    name = Path(filename).name
    if name != filename or not RESULT_FILENAME_RE.fullmatch(name):
        raise Http404('Result not found.')
    base = _output_dir().resolve()
    candidate = (base / name).resolve()
    if base not in candidate.parents and candidate != base:
        raise Http404('Result not found.')
    if not candidate.is_file():
        raise Http404('Result not found.')
    return candidate


def _safe_extract_zip(zip_file, dest_dir):
    max_files = getattr(settings, 'MAX_RESUMES_IN_ZIP', 200)
    max_file_size = getattr(settings, 'MAX_RESUME_FILE_SIZE', 5 * 1024 * 1024)
    max_total = getattr(settings, 'MAX_ZIP_EXTRACTED_SIZE', 100 * 1024 * 1024)
    dest = Path(dest_dir).resolve()
    total = 0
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
            if info.file_size > max_file_size:
                raise ValueError(f'File "{base_name}" exceeds the per-file size limit.')
            total += info.file_size
            if total > max_total:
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
            with zf.open(info) as src, open(target, 'wb') as out:
                shutil.copyfileobj(src, out, length=1024 * 64)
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
            jd_path = upload_dir / f'{datetime.now().strftime("%Y%m%d%H%M%S%f")}_{jd_name}'
            with open(jd_path, 'wb+') as f:
                for chunk in jd_file.chunks():
                    f.write(chunk)

            temp_dir = Path(settings.MEDIA_ROOT) / 'temp_extracts' / f'run_{datetime.now().strftime("%Y%m%d%H%M%S%f")}'
            temp_dir.mkdir(parents=True, exist_ok=True)

            try:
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

                output_dir = _output_dir()
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                output_filename = f'match_result_{timestamp}.txt'
                output_path = output_dir / output_filename

                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(f"Job Description: {jd_name}\n")
                    f.write(f"Resume ZIP: {get_valid_filename(zip_file.name) or 'resumes.zip'}\n")
                    f.write(f"Timestamp: {timestamp}\n\n")
                    for i, match in enumerate(match_results, start=1):
                        f.write(f"--- Resume {i}: {match['resume_name']} ---\n")
                        f.write(f"Score: {match['score']}\n")
                        f.write(f"{match['match_label']}\n")
                        f.write(f"Location Match: {match['location_match']}\n")
                        f.write(f"Degree Match: {match['degree_match']}\n")
                        f.write(f"Experience Match: {match['experience_match']} ({match['resume_experience']} years)\n")
                        f.write(f"Skills Matched: {match['matched_skills']}\n")
                        f.write(f"Missing Skills: {match['missing_skills']}\n\n")

                raw_text = output_path.read_text(encoding='utf-8')
                context['full_result'] = _build_highlighted_result(raw_text)
                context['match_results'] = match_results
                context['job_description_name'] = jd_name
                context['saved_file'] = output_filename
            except (ValueError, zipfile.BadZipFile) as e:
                form.add_error('resume_zip', str(e))
            except Exception:
                form.add_error(None, 'An error occurred while processing the uploaded files. Please verify the files and try again.')
            finally:
                # Clean up temporary extraction and uploaded JD copy
                shutil.rmtree(temp_dir, ignore_errors=True)
                try:
                    if jd_path.exists():
                        jd_path.unlink()
                except OSError:
                    pass
        # if invalid, fall through and render errors
    else:
        form = ResumeMatchForm()

    context['form'] = form
    return render(request, 'matcher/screening.html', context)


def history(request):
    output_dir = _output_dir()

    if request.method == 'POST':
        if 'delete_file' in request.POST:
            file_to_delete = request.POST.get('delete_file', '')
            try:
                file_path = _safe_result_path(file_to_delete)
            except Http404:
                messages.error(request, 'Invalid result file.')
                return redirect('history')
            file_path.unlink(missing_ok=True)
            messages.success(request, f'Deleted {file_path.name}')
            return redirect('history')

        if 'clear_all' in request.POST:
            for p in output_dir.glob('match_result_*.txt'):
                if RESULT_FILENAME_RE.fullmatch(p.name):
                    try:
                        p.unlink()
                    except OSError:
                        pass
            messages.success(request, 'All history cleared')
            return redirect('history')

    query = (request.GET.get('q') or '').strip().lower()
    history_items = []

    for filepath in sorted(output_dir.glob('match_result_*.txt'), reverse=True):
        if not RESULT_FILENAME_RE.fullmatch(filepath.name):
            continue
        try:
            content = filepath.read_text(encoding='utf-8')
        except OSError:
            continue

        jd_line = next((line for line in content.splitlines() if line.startswith('Job Description:')), '')
        jd_name = jd_line.split(':', 1)[-1].strip() if jd_line else filepath.name

        zip_line = next((line for line in content.splitlines() if line.startswith('Resume ZIP:')), '')
        resume_zip_name = zip_line.split(':', 1)[-1].strip() if zip_line else 'N/A'

        time_line = next((line for line in content.splitlines() if line.startswith('Timestamp:')), '')
        timestamp = time_line.split(':', 1)[-1].strip() if time_line else ''

        if query and query not in jd_name.lower():
            continue

        history_items.append({
            'file': filepath.name,
            'job_description': jd_name,
            'resume_zip': resume_zip_name,
            'timestamp': timestamp,
        })

    return render(request, 'matcher/history.html', {
        'history': history_items,
        'total_results': len(history_items),
        'query': request.GET.get('q', ''),
    })


def view_result(request, filename):
    output_path = _safe_result_path(filename)
    content = output_path.read_text(encoding='utf-8')
    return render(request, 'matcher/view_result.html', {
        'filename': output_path.name,
        'content': content,
    })


def download_result(request, filename):
    output_path = _safe_result_path(filename)
    f = open(output_path, 'rb')
    try:
        response = FileResponse(f, as_attachment=True, filename=output_path.name)
    except Exception:
        f.close()
        raise
    return response


def analytics(request):
    output_dir = _output_dir()
    job_names = []
    scores = []
    total_resumes = 0
    good_matches = 0
    avg_matches = 0

    for filepath in sorted(output_dir.glob('match_result_*.txt')):
        if not RESULT_FILENAME_RE.fullmatch(filepath.name):
            continue
        try:
            content = filepath.read_text(encoding='utf-8').splitlines()
        except OSError:
            continue

        jd_line = next((line for line in content if line.startswith('Job Description:')), '')
        jd_name = jd_line.split(':', 1)[-1].strip() if jd_line else filepath.name
        job_names.append(jd_name)

        file_scores = []
        for line in content:
            if line.startswith('Score:'):
                try:
                    score = float(line.split(':', 1)[-1].strip())
                    file_scores.append(score)
                    total_resumes += 1
                    if score >= 0.5:
                        good_matches += 1
                except ValueError:
                    pass

        avg_score = round(sum(file_scores) / len(file_scores), 2) if file_scores else 0
        scores.append(avg_score)

    average_score = round(sum(scores) / len(scores), 2) if scores else 0
    bad_matches = total_resumes - good_matches

    return render(request, 'matcher/analytics.html', {
        'job_names': job_names,
        'scores': scores,
        'total_resumes': total_resumes,
        'average_score': average_score,
        'good_matches': good_matches,
        'bad_matches': bad_matches,
    })
