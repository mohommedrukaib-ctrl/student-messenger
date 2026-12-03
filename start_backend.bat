@echo off
cd /d "%~dp0backend"
if not exist "venv" (
    echo Creating Python virtual environment...
    python -m venv venv
)
call venv\Scripts\activate
echo Installing requirements...
pip install -r requirements.txt
echo Running migrations...
python manage.py makemigrations core
python manage.py migrate
echo Starting Student Messenger Server on 0.0.0.0:8000...
python manage.py runserver 0.0.0.0:8000
python manage.py collectstatic --noinput
pause