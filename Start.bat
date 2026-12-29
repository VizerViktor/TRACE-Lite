@echo off
cd /d "%~dp0"
title TRACE Lite
python -c "import networkx, reportlab, pandas, streamlit; assert streamlit.__version__=='1.69.0'" 2>nul
if errorlevel 1 (
  python -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
python -m streamlit run app.py
if errorlevel 1 goto fail
exit /b
:fail
echo Check Python 3.12 and your internet connection.
pause
