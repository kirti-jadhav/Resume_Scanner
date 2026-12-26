from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
import PyPDF2
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from datetime import datetime
import os

app = Flask(__name__, template_folder='.')
app.secret_key = "final_year"


os.makedirs(app.instance_path, exist_ok=True)
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(app.instance_path, 'resume_db.sqlite')}"


app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    fullname = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))

class ResumeData(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_email = db.Column(db.String(100))
    file_name = db.Column(db.String(100))
    score = db.Column(db.Integer)
    matched = db.Column(db.String(500))  
    missing = db.Column(db.String(500))  
    date = db.Column(db.DateTime, default=datetime.utcnow)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/signup', methods=['GET','POST'])
def signup():
    if request.method == 'POST':
        name = request.form['fullname']
        email = request.form['email']
        pwd = request.form['password']
        confirm = request.form['confirm_password']
        if pwd != confirm:
            return "Password not match"
        if User.query.filter_by(email=email).first():
            return "Email already exists - Login kara"
        new_user = User(fullname=name, email=email, password=pwd)
        db.session.add(new_user)
        db.session.commit()
        return redirect('/login')
    return render_template('signup.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        pwd = request.form['password']
        user = User.query.filter_by(email=email, password=pwd).first()
        if user:
            session['user'] = email
            return redirect('/dashboard')
        return "Wrong Email/Password"
    return render_template('login.html')



@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/login')
    
    total_users = User.query.count()
    total_resumes = ResumeData.query.count()
    my_resumes = ResumeData.query.filter_by(user_email=session['user']).order_by(ResumeData.score.desc()).all()
    
    # Real stats
    avg_score = 0
    if my_resumes:
        avg_score = sum(r.score for r in my_resumes) / len(my_resumes)
    
    stats = {
        "total": total_users, 
        "avg_exp": f"{int(avg_score)}% Avg", 
        "top_skill": "Fresher", 
        "shortlisted": len(my_resumes)
    }
    skills = {"Python":86, "SQL":72, "Excel":64, "Tableau":51, "R":39, "Power BI":33}
    
    return render_template('dashboard.html', stats=stats, skills=skills, candidates=my_resumes, my_resumes=my_resumes)

JOB_ROLES = {
    "Python Developer": "Python, Flask, Django, SQL, REST API, Git",
    "Data Analyst": "Python, SQL, Excel, Tableau, Power BI",
    "HR Manager": "Recruitment, HR Policies, Communication, Payroll",
    "Java Developer": "Java, Spring Boot, MySQL, Hibernate",
    "AI Engineer": "python, Machine Learning, Deep Learning, TensorFlow, PyTorch, NLP, OpenAI, LLM, Data Science, Keras, Scikit-learn",
    "DevOps Engineer": "AWS, Docker, Kubernetes, Jenkins, CI/CD, Linux, Git, Cloud, Azure",
    "Intern - Fresher": "Python, Java, C++, Communication, Problem Solving, Teamwork, MS Office, Basic SQL, Internship",
}

@app.route('/upload', methods=['GET','POST'])
def upload():
    if 'user' not in session:
        return redirect('/login')
    if request.method == 'POST':
        file = request.files['resume']
        role = request.form.get('job_role', 'Python Developer')
        jd = request.form.get('job_desc') or JOB_ROLES.get(role, "")
        
        resume_text = ""
        reader = PyPDF2.PdfReader(file)
        for page in reader.pages:
            resume_text += page.extract_text() or ""
        
        resume_clean = resume_text.lower()
        jd_clean = jd.lower()
        vectorizer = TfidfVectorizer(stop_words='english')
        try:
             vectors = vectorizer.fit_transform([resume_clean, jd_clean])
             tfidf_score = cosine_similarity(vectors[0:1], vectors[1:2])[0][0]*100
        except:
             tfidf_score = 0
        jd_keywords = [k.strip() for k in jd_clean.split(',')]
        matched = sum(1 for kw in jd_keywords if kw in resume_clean)
        keyword_score = (matched / len(jd_keywords) * 100) if jd_keywords else 0
        score = int((tfidf_score * 0.5 + keyword_score * 0.5))
        if len(resume_clean) > 50 and score < 25:
           score = 35 + matched*3
        if score > 100: score = 95

        matched_list = [kw for kw in jd_keywords if kw in resume_clean]
        missing_list = [kw for kw in jd_keywords if kw not in resume_clean]
        data = ResumeData(user_email=session['user'], file_name=f"{role} - {file.filename}", score=score, matched=", ".join(matched_list), missing=", ".join(missing_list)) 
        db.session.add(data)
        db.session.commit()
        
        return render_template('upload.html', result=score, resume_text=resume_text[:500], roles=JOB_ROLES, selected_role=role)
    
    return render_template('upload.html', roles=JOB_ROLES)



@app.route('/admin')
def admin_panel():
    if 'user' not in session:
        return redirect('/login')
    if session['user'] != 'admin@resume.com':
        return "<h3>Access Denied! Only admin@resume.com can access. <a href='/'>Home</a></h3>"
    all_resumes = ResumeData.query.order_by(ResumeData.score.desc()).all()
    all_users = User.query.all()
    return render_template('admin.html', resumes=all_resumes, users=all_users, total_users=len(all_users))

@app.route('/delete_resume/<int:id>')
def delete_resume(id):
    if 'user' not in session or session['user'] != 'admin@resume.com':
        return redirect('/login')
    r = ResumeData.query.get(id)
    if r:
        db.session.delete(r)
        db.session.commit()
    return redirect('/admin')


@app.route('/result/<int:resume_id>')
def result_page(resume_id):
    print(f"DEBUG ID: {resume_id}")
    all_resumes = ResumeData.query.all()
    print(f"DEBUG All IDs: {[r.id for r in all_resumes]}")
    
    r = ResumeData.query.get(resume_id)
    if not r:
        ids = ", ".join([str(x.id) for x in all_resumes]) or ["Empty DB"]
        return f"<h1>Resume ID {resume_id} not found!</h1><h2>Available IDs in DB: {ids}</h2><br><a href='/admin'>Go to Admin</a> | <a href='/dashboard'>Dashboard</a>"
    
    resume_dict = {
        'id': r.id,
        'file_name': r.file_name,
        'score': r.score,
        'role': r.file_name.split(' - ')[0] if ' - ' in r.file_name else 'Data Analyst',
        'matched_skills': r.matched.split(", ") if r.matched else [],
        'missing_skills': r.missing.split(", ") if r.missing else []
    }
    return render_template('result.html', resume=resume_dict)

@app.route('/profile')
def profile():
    if 'user' not in session:
        return redirect('/login')
    
    email = session['user']
    # kirti11@gmail.com che resume

    my_res = ResumeData.query.filter_by(user_email=email).all()
    total = len(my_res)
    avg = int(sum(r.score for r in my_res)/total) if total>0 else 0
    best = min([r.id for r in my_res]) if total>0 else 0
    
    print(f"PROFILE DEBUG: {email}, Total={total}, Avg={avg}")
    return render_template('profile.html', email=email, total=total, avg=avg, rank=f"#{best}")
       
            
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True, port=8000)
