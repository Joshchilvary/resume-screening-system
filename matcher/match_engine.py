def normalize_degree(degree):
    degree = (degree or '').lower()
    if 'b.sc' in degree or 'bsc' in degree or 'bachelor' in degree:
        return 'bachelor'
    if 'm.sc' in degree or 'msc' in degree or 'master' in degree:
        return 'master'
    if 'phd' in degree:
        return 'phd'
    if 'diploma' in degree or 'hnd' in degree:
        return 'diploma'
    return degree.strip()


def normalize_location(loc):
    return (loc or '').lower().strip()


def match_resume_to_job(resume_data, job_data):
    resume_degrees = [normalize_degree(d) for d in resume_data.get('degrees', [])]
    job_degrees = [normalize_degree(d) for d in job_data.get('degrees', [])]

    degree_match = any(degree in job_degrees for degree in resume_degrees) if job_degrees else False

    experience_required = int(job_data.get('experience', 0) or 0)
    resume_experience = int(resume_data.get('experience', 0) or 0)
    experience_match = resume_experience >= experience_required if experience_required > 0 else True

    job_skills = set(skill.lower() for skill in job_data.get('skills', []))
    resume_skills = set(skill.lower() for skill in resume_data.get('skills', []))

    matched_skills = sorted(job_skills.intersection(resume_skills))
    missing_skills = sorted(job_skills.difference(resume_skills))

    skill_score = (len(matched_skills) / len(job_skills)) if job_skills else 0.0

    resume_locations = [normalize_location(loc) for loc in resume_data.get('locations', [])]
    job_locations = [normalize_location(loc) for loc in job_data.get('locations', [])]
    location_match = any(loc in job_locations for loc in resume_locations) if job_locations else False

    score = 0.4 * skill_score + 0.3 * (1.0 if experience_match else 0.0) + 0.2 * (1.0 if degree_match else 0.0) + 0.1 * (1.0 if location_match else 0.0)
    match_label = 'Good match' if score >= 0.5 else 'Bad match'

    return {
        'score': round(score, 4),
        'match_label': match_label,
        'degree_match': degree_match,
        'experience_match': experience_match,
        'resume_experience': resume_experience,
        'matched_skills': matched_skills,
        'missing_skills': missing_skills,
        'location_match': location_match,
    }
