@echo off
cd /d C:\Users\MSI\Downloads\smartstock-module1\shop-inventory
.venv\Scripts\python.exe manage.py check_alerts >> alerts.log 2>&1