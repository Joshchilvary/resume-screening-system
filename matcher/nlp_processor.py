import re
# At the top of nlp_processor.py and resumer_parser.py
from .skills_db import GENERAL_SKILLS

def extract_resume_info(text):
    text = text.lower()

    # --- Clean up text ---
    text = re.sub(r'[-•–·]', ' ', text)
    text = re.sub(r'\s+', ' ', text)

    # --- Degree Extraction ---
    degree_patterns = [
        r"\bb\.?\s?sc\b", r"\bbachelor'?s?\sdegree\b", r"\bbsc\b", r"\bba\b",
        r"\bm\.?\s?sc\b", r"\bmasters?\b", r"\bmsc\b", r"\bph\.?\s?d\b", r"\bphd\b",
        r"\bdiploma\b", r"\bhnd\b", r"\bond\b", r"\bassociates?\b", r"\bb\.?\s?eng\b"
    ]
    degrees = []
    for pattern in degree_patterns:
        degrees += re.findall(pattern, text)
    degrees = list(set([d.replace('.', '').replace(' ', '') for d in degrees]))

    # --- Experience Extraction (FIXED: captures ALL experience references) ---
    exp_patterns = [
        r'(\d{1,2})\+?\s*(?:years|yrs)\s*(?:experience|as|in)?',
        r'experience\s*[:-]?\s*(\d{1,2})\+?\s*(?:years|yrs)',
        r'over\s+(\d{1,2})\s*(?:years|yrs)',
        r'at\s+least\s+(\d{1,2})\s*(?:years|yrs)',
        r'minimum\s+of\s+(\d{1,2})\s*(?:years|yrs)'
    ]

    matches = []
    for pattern in exp_patterns:
        found = re.findall(pattern, text)
        for x in found:
            if x.isdigit():
                matches.append(int(x))


    experience = sum(matches) if matches else 0

    # --- Location Extraction ---
    known_locations = ['lagos', 'nigeria', 'abuja', 'kenya', 'nairobi']
    locations = [loc for loc in known_locations if loc in text]

    # --- Skills Extraction ---
    skill_keywords = [
        'python', 'java', 'aws', 'gcp', 'mysql', 'postgresql', 'apis', 'restful apis', 'communication',
        'react', 'html', 'css', 'docker', 'flask', 'django', 'tensorflow', 'keras', 'nlp', 'git',
        'data analysis', 'machine learning', 'javascript', 'networking', 'sqlite', 'linux', 'sql'
    ]
    skills = [skill for skill in skill_keywords if re.search(r'\b' + re.escape(skill) + r'\b', text)]

    return {
        'degrees': degrees,
        'experience': experience,
        'locations': locations,
        'skills': skills
    }
