# Browser tests. Keep this version equal to `playwright` in requirements.txt.
FROM mcr.microsoft.com/playwright/python:v1.66.1-noble
WORKDIR /qa
COPY requirements.txt ./
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt
