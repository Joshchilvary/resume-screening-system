import re
import docx2txt

from .skills_db import GENERAL_SKILLS


def extract_text_from_resume(file_path):
    try:
        return docx2txt.process(file_path) or ''
    except Exception:
        return ''


def extract_resume_info(text):
    text = (text or '').lower()

    degrees = []
    degree_keywords = ['b.sc', 'bsc', 'bachelor', "bachelor's", 'msc', 'm.sc', "master's", 'master', 'phd', 'ph.d', 'hnd', 'diploma']
    for degree in degree_keywords:
        if degree in text:
            if 'bachelor' in degree or degree in ('b.sc', 'bsc'):
                degrees.append('bachelor')
            elif 'master' in degree or degree in ('msc', 'm.sc'):
                degrees.append('master')
            elif 'phd' in degree:
                degrees.append('phd')
            else:
                degrees.append(degree.replace('.', ''))

    # Experience: capture explicit year mentions and sum (common in resumes with multiple roles)
    experience_matches = re.findall(r'(\d+)\s*\+?\s*(?:years?|yrs?)', text)
    # Use the max single mention as a conservative estimate to avoid overcounting;
    # but also handle "X years ... Y years" by taking max when numbers look like totals.
    years = [int(x) for x in experience_matches if x.isdigit()]
    if not years:
        experience = 0
    else:
        # If there is an explicit "X years of experience" phrase, prefer that.
        explicit = re.findall(r'(\d+)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?experience', text)
        if explicit:
            experience = max(int(x) for x in explicit)
        else:
            experience = max(years)

    skills = []
    for skill in GENERAL_SKILLS:
        if re.search(r'\b' + re.escape(skill) + r'\b', text):
            skills.append(skill)

    location_matches = re.findall(r'\b(lagos|abuja|nigeria|kenya|nairobi|port harcourt|remote)\b', text)
    locations = list(set(location_matches))

    return {
        'degrees': list(set(degrees)),
        'experience': experience,
        'skills': list(set(skills)),
        'locations': locations,
    }


def parse_uploaded_resumes(file_list):
    results = []
    for file_obj in file_list:
        text = extract_text_from_resume(file_obj)
        info = extract_resume_info(text)
        filename = getattr(file_obj, 'name', str(file_obj))
        results.append({
            'filename': filename,
            'data': info,
        })
    return results
