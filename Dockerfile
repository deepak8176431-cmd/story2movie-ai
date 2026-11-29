FROM python:3.11-slim 
RUN apt-get update && apt-get install -y ffmpeg fonts-noto-core && rm -rf /var/lib/apt/lists/* 
WORKDIR /app 
COPY requirements.txt . 
RUN pip install --no-cache-dir -r requirements.txt 
COPY app.py . 
EXPOSE 7860 
CMD ["streamlit", "run", "app.py", "--server.port=7860", "--server.address=0.0.0.0", "--server.maxUploadSize=15360", "--server.maxMessageSize=15360", "--server.fileWatcherType=none", "--browser.gatherUsageStats=false"]
