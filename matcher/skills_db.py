# skills_db.py

GENERAL_SKILLS = [
    # --- Tech ---
    'python', 'java', 'javascript', 'sql', 'mysql', 'postgresql', 'mongodb',
    'html', 'css', 'react', 'node.js', 'django', 'flask', 'rest apis', 'docker',
    'kubernetes', 'aws', 'gcp', 'azure', 'git', 'linux', 'tensorflow', 'pytorch',
    'pandas', 'numpy', 'scikit-learn', 'machine learning', 'nlp', 'data science',

    # --- Business & Finance ---
    'accounting', 'finance', 'excel', 'powerpoint', 'word', 'sap', 'erp', 'crm',
    'budgeting', 'financial modeling', 'audit', 'tax', 'bookkeeping', 'quickbooks',
    'financial reporting', 'accounts payable', 'accounts receivable', 'payroll',

    # --- Marketing & Communications ---
    'seo', 'sem', 'google analytics', 'social media', 'content creation',
    'email marketing', 'copywriting', 'branding', 'public relations', 'adobe creative suite',
    'facebook ads', 'google ads', 'marketing strategy', 'campaign management',

    # --- Healthcare ---
    'nursing', 'patient care', 'emr', 'epic', 'bcls', 'acls', 'hipaa', 'medical records',
    'phlebotomy', 'triage', 'healthcare administration', 'clinical experience',
    'medication administration', 'vital signs', 'ward care', 'registered nurse', 'rn',

    # --- Education ---
    'teaching', 'curriculum development', 'lesson planning', 'classroom management',
    'grading', 'student assessment', 'special education', 'early childhood education',
    'secondary education', 'primary education', 'parent engagement', 'pedagogy',

    # --- Design & Creative ---
    'graphic design', 'adobe photoshop', 'adobe illustrator', 'figma', 'canva',
    'ui design', 'ux design', 'typography', 'brand identity', 'logo design',
    'print design', 'digital illustration', 'wireframing', 'prototyping',

    # --- Engineering & Construction ---
    'civil engineering', 'structural design', 'autocad', 'revit', 'staad pro',
    'construction management', 'site supervision', 'quantity surveying',
    'building codes', 'project planning', 'infrastructure', 'road design',
    'water supply', 'sanitation', 'feasibility studies', 'technical drawing',

    # --- Customer Service & Admin ---
    'customer service', 'call center', 'ticketing systems', 'zendesk', 'helpdesk',
    'data entry', 'scheduling', 'appointment setting', 'client communication',
    'problem resolution', 'multitasking', 'phone support', 'email support',

    # --- Soft Skills (universal) ---
    'communication', 'teamwork', 'leadership', 'problem solving', 'time management',
    'critical thinking', 'adaptability', 'attention to detail', 'interpersonal skills',
    'collaboration', 'organization', 'initiative', 'professionalism'
]

# Normalize: all lowercase
GENERAL_SKILLS = [s.lower().strip() for s in GENERAL_SKILLS]