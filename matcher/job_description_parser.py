import re
from pathlib import Path

from .skills_db import GENERAL_SKILLS


def extract_job_description_details(text):
    degrees = []
    if 'b.sc' in text or 'bsc' in text or 'bachelor' in text:
        degrees.append('bachelor')
    if 'm.sc' in text or 'msc' in text or 'master' in text:
        degrees.append('master')
    if 'phd' in text or 'ph.d' in text:
        degrees.append('phd')
    if 'diploma' in text or 'hnd' in text:
        degrees.append('diploma')

    # Extract experience (first explicit requirement match)
    exp_match = re.search(r'(\d+)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?experience', text)
    experience = int(exp_match.group(1)) if exp_match else 0

    locations = re.findall(r'\b(lagos|abuja|nigeria|kenya|nairobi|port harcourt|remote)\b', text)

    skills = []
    for skill in GENERAL_SKILLS:
        if re.search(r'\b' + re.escape(skill) + r'\b', text):
            skills.append(skill)

    return {
        'degrees': list(set(degrees)),
        'experience': experience,
        'locations': list(set(locations)),
        'skills': list(set(skills)),
    }


def parse_job_description(file_path):
    path = Path(file_path)
    text = path.read_text(encoding='utf-8', errors='ignore').lower()
    return extract_job_description_details(text)
