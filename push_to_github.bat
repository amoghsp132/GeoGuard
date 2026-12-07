@echo off
rem Commits everything in this folder (except files listed in .gitignore) and pushes it to GitHub.
cd /d "%~dp0"
where git >nul 2>nul || (echo Git is not installed. Install it from https://git-scm.com and run this again. & pause & exit /b 1)
echo Files that will be uploaded:
git status --short
echo.
git add -A
git commit -m "Add poster master file, logos and GitHub push script"
git push origin main
if errorlevel 1 (
  echo Push was rejected - getting the latest changes from GitHub first...
  git pull --rebase origin main
  git push origin main
)
if errorlevel 1 (echo. & echo Push failed. Copy the messages above and send them to Claude.) else (echo. & echo Done: https://github.com/amoghsp132/GeoGuard)
pause
