import os
import re
from docx import Document


def extract_text_from_file(file_path):
    if file_path.endswith(".docx"):
        doc = Document(file_path)
        return "\n".join([para.text for para in doc.paragraphs])
    elif file_path.endswith(".txt"):
        with open(file_path, 'r', encoding='utf-8') as file:
            return file.read()
    return ""


def extract_job_description_info(text):
    text_lower = text.lower()

    # Extract experience
    exp_match = re.search(r'(\d+)\+?\s*(?:years|yrs)?\s*(?:of)?\s*experience', text_lower)
    experience = int(exp_match.group(1)) if exp_match else 0

    # Extract degrees
    degrees = []
    if re.search(r"bachelor|b\.sc|bsc", text_lower):
        degrees.append("bachelor")
    if re.search(r"master|m\.sc|msc", text_lower):
        degrees.append("master")
    if re.search(r"diploma", text_lower):
        degrees.append("diploma")

    # Extract locations
    location_keywords = ['nigeria', 'lagos', 'abuja', 'kenya', 'nairobi']
    locations = [loc for loc in location_keywords if loc in text_lower]

    # Extract skills
        # Extract skills using general skill database
    from .skills_db import GENERAL_SKILLS
    found_skills = []
    for skill in GENERAL_SKILLS:
        if re.search(r'\b' + re.escape(skill) + r'\b', text_lower):
            found_skills.append(skill)

    return {
        "locations": locations,
        "degrees": degrees,
        "experience": experience,
        "skills": found_skills
    }


def extract_job_info_from_folder(folder_path):
    print("\U0001F4D5 Starting Job Description Extraction...\n")
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        text = extract_text_from_file(file_path)
        info = extract_job_description_info(text)

        print(f"=== Extracted from {file_path} ===")
        print(f"📍 Locations: {info['locations']}")
        print(f"🎓 Degrees: {info['degrees']}")
        print(f"🧐 Experience: {info['experience']} years")
        print(f"🪠 Skills (first 10): {info['skills'][:10]}")
        print("=" * 50 + "\n")


if __name__ == "__main__":
    extract_job_info_from_folder("data/job_descriptions")
