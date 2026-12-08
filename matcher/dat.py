import os
import zipfile

# Paths for job descriptions and resumes
base_dir = "/mnt/data/job_test_data"
os.makedirs(base_dir, exist_ok=True)

# Job descriptions
job_descriptions = {
    "Software_Engineer.txt": """Job Title: Software Engineer
Location: Remote
Degree: Bachelor's in Computer Science or related field
Experience: 2+ years in software development
Skills: Python, Django, REST APIs, SQL, Git
Description: We are seeking a passionate Software Engineer to join our backend team to develop scalable web applications.
""",
    "Data_Analyst.txt": """Job Title: Data Analyst
Location: Lagos, Nigeria
Degree: Bachelor's in Statistics, Computer Science, or related field
Experience: 1+ years in data analysis
Skills: SQL, Excel, Tableau, Python, Data Cleaning
Description: The Data Analyst will interpret data, analyze results, and help drive business decisions.
""",
    "Graphic_Designer.txt": """Job Title: Graphic Designer
Location: Hybrid (Abuja)
Degree: Bachelor's in Graphic Design or related field
Experience: 2+ years in graphic design
Skills: Adobe Photoshop, Illustrator, Figma, Creativity, Branding
Description: We need a creative Graphic Designer to produce engaging designs for digital and print media.
""",
    "Project_Manager.txt": """Job Title: Project Manager
Location: On-site (Port Harcourt)
Degree: Bachelor's in Business Administration, Management, or related field
Experience: 3+ years in project management
Skills: Leadership, Communication, Agile, MS Project, Risk Management
Description: The Project Manager will oversee projects, manage teams, and ensure timely delivery.
""",
    "Cybersecurity_Specialist.txt": """Job Title: Cybersecurity Specialist
Location: Remote
Degree: Bachelor's in Cybersecurity, Computer Science, or related field
Experience: 2+ years in cybersecurity roles
Skills: Network Security, Firewalls, Penetration Testing, SIEM, Risk Assessment
Description: Responsible for protecting systems and networks from cyber threats.
""",
    "Marketing_Executive.txt": """Job Title: Marketing Executive
Location: On-site (Lagos)
Degree: Bachelor's in Marketing, Business, or related field
Experience: 1+ years in marketing
Skills: Social Media Marketing, SEO, Content Creation, Communication, Analytics
Description: Plan and execute marketing campaigns to increase brand awareness and sales.
"""
}

# Save job descriptions
for filename, content in job_descriptions.items():
    with open(os.path.join(base_dir, filename), "w", encoding="utf-8") as f:
        f.write(content)

# Sample resumes for each role
resume_template = """Name: {name}
Email: {email}
Phone: {phone}
Location: {location}
Degree: {degree}
Experience: {experience} years
Skills: {skills}
Summary: {summary}
"""

roles = {
    "Software_Engineer": {
        "degree": "B.Sc. in Computer Science",
        "skills": "Python, Django, REST APIs, SQL, Git",
        "summary": "Backend developer with a passion for building scalable web applications."
    },
    "Data_Analyst": {
        "degree": "B.Sc. in Statistics",
        "skills": "SQL, Excel, Tableau, Python, Data Cleaning",
        "summary": "Detail-oriented analyst with strong data interpretation skills."
    },
    "Graphic_Designer": {
        "degree": "B.A. in Graphic Design",
        "skills": "Adobe Photoshop, Illustrator, Figma, Branding",
        "summary": "Creative designer with experience in digital and print media."
    },
    "Project_Manager": {
        "degree": "B.Sc. in Business Administration",
        "skills": "Leadership, Communication, Agile, MS Project, Risk Management",
        "summary": "Proven leader with a track record of delivering projects on time."
    },
    "Cybersecurity_Specialist": {
        "degree": "B.Sc. in Cybersecurity",
        "skills": "Network Security, Firewalls, Penetration Testing, SIEM, Risk Assessment",
        "summary": "Security specialist dedicated to safeguarding digital assets."
    },
    "Marketing_Executive": {
        "degree": "B.Sc. in Marketing",
        "skills": "Social Media Marketing, SEO, Content Creation, Communication, Analytics",
        "summary": "Results-driven marketer focused on building strong brand presence."
    }
}

# Create resumes for each role
import random

for role, details in roles.items():
    role_dir = os.path.join(base_dir, role)
    os.makedirs(role_dir, exist_ok=True)
    for i in range(1, 11):
        resume_data = resume_template.format(
            name=f"Candidate {i} {role}",
            email=f"candidate{i}@example.com",
            phone=f"+23470123{i:03d}",
            location=random.choice(["Lagos", "Abuja", "Port Harcourt", "Remote"]),
            degree=details["degree"],
            experience=random.randint(1, 5),
            skills=details["skills"],
            summary=details["summary"]
        )
        resume_filename = os.path.join(role_dir, f"resume_{i}.txt")
        with open(resume_filename, "w", encoding="utf-8") as f:
            f.write(resume_data)

# Zip all files for download
zip_path = "/mnt/data/job_test_data.zip"
with zipfile.ZipFile(zip_path, 'w') as zipf:
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            zipf.write(os.path.join(root, file),
                       os.path.relpath(os.path.join(root, file), base_dir))

zip_path
