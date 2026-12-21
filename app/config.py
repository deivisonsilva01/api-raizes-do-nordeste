import os
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "API Rede Raízes do Nordeste"
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./raizes.db")
JWT_SECRET = os.getenv("JWT_SECRET", "TROQUE-ESTA-CHAVE-EM-PRODUCAO-RAIZES-2026")
JWT_EXPIRES_MINUTES = int(os.getenv("JWT_EXPIRES_MINUTES", "60"))
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
