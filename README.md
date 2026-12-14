# SkillSwap Campus

**SkillSwap Campus** is a campus-focused peer-to-peer skill exchange platform built with **Python, Flask, HTML/CSS/JavaScript, SQLite, and Scikit-learn**. It helps college students list the skills they can teach, specify the skills they want to learn, discover peers with complementary goals via an explainable TF-IDF + cosine similarity matching engine, coordinate accepted exchanges, and leave verified feedback.

## Features

- **Student Authentication:** Registration, login with password hashing (`werkzeug.security`) and brute-force lockout, logout, CSRF protection, and protected routes.
- **Profiles & Separate Skill Lists:** Editable student profile (`name`, `department`, `bio`) with independent **Offered Skills** (including proficiency level) and **Wanted Skills** lists.
- **Canonical Skill Normalization:** Resolves common abbreviations/aliases (e.g. `ML` ↔ `Machine Learning`, `Web Dev` ↔ `Web Development`, `Py` ↔ `Python`, `JS` ↔ `JavaScript`) before vectorization.
- **Explainable Reciprocal Matching:** Computes two-way directional compatibility (`A offers -> B wants` and `B offers -> A wants`) using canonical skill matching + Scikit-learn `TfidfVectorizer` and cosine similarity, ranking reciprocal matches highest with plain-language explanations.
- **Discovery & Search:** Paginated student/skill search by keyword and skill direction (`all`, `offered`, `wanted`).
- **Exchange Requests & Coordination:** Send, accept, decline, or cancel requests (with duplicate prevention), plus participant-only coordination messaging on accepted exchanges.
- **Feedback & Ratings:** Server-validated 1–5 star ratings and comments restricted to participants of accepted exchanges.

## Local Setup

1. Create and activate a virtual environment (Python 3.12 recommended):
   ```powershell
   uv venv --python 3.12 .venv
   .venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   uv pip install -r requirements.txt
   ```
   *(Or `pip install -r requirements.txt` if using standard `venv` + `pip`.)*
3. Configure environment variables:
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and set a strong `SECRET_KEY`.
4. Initialize the database (optional — `app.py` also initializes tables automatically on startup):
   ```powershell
   flask --app app init-db
   ```
5. (Optional) Seed demo students for local testing:
   ```powershell
   python scripts/seed_demo_data.py
   ```
   Demo accounts use password `DemoUser123!` and emails like `aarav.demo@campus.edu` and `meera.demo@campus.edu`.
6. Run the application:
   ```powershell
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

## Running Tests

```powershell
pytest -v
```

## Resetting the Local Database

Stop the server and delete `instance/skillswap.db` (or the path configured in `DATABASE_PATH`), then restart `python app.py` or run `flask --app app init-db`.
