import os
from dotenv import load_dotenv

load_dotenv()  # .env file se variables load kare

MONGO_URI = os.getenv("MONGO_URI")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-key")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")
