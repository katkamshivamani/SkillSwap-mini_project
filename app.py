"""Application entry point for SkillSwap Campus."""

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
