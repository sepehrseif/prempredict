# using slim version for smaller image size
FROM python:3.12-slim 

# these two environment variables are set to prevent Python from writing .pyc files to disk 
# and to ensure that the logs is sent straight to the terminal.
ENV PYTHONDONTWRITEBYTECODE=1 
ENV PYTHONUNBUFFERED=1


WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . . 

# Expose port 8000 for the Django application
EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
