import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Base configuration"""
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL')
    SQLALCHEMY_BINDS = {"dw": os.getenv("DATABASE_URL_DW")}
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Identificação da aplicação (exposta no /health)
    APP_VERSION = os.getenv('APP_VERSION', '1.0.0')
    # prod | homol | dev — FLASK_ENV é "production" tanto em prod quanto em homol
    APP_ENVIRONMENT = os.getenv('APP_ENVIRONMENT', 'dev')

    # JWT Configuration
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'jwt-secret-key-change-in-production')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(seconds=int(os.getenv('JWT_ACCESS_TOKEN_EXPIRES', 3600)))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(seconds=int(os.getenv('JWT_REFRESH_TOKEN_EXPIRES', 2592000)))

    # Login por senha de desenvolvimento (nunca ligar em produção)
    ALLOW_PASSWORD_LOGIN = os.getenv('ALLOW_PASSWORD_LOGIN', '0') == '1'

    # iDigital SSO (FIEA)
    IDIGITAL_ISSUER = os.getenv('IDIGITAL_ISSUER', 'https://sso-homo.idigital.sistemafiea.com.br')
    IDIGITAL_CLIENT_ID = os.getenv('IDIGITAL_CLIENT_ID')
    # Host do front cadastrado no iDigital — vira o "aud" do access token.
    IDIGITAL_APPLICATION_HOST = os.getenv('IDIGITAL_APPLICATION_HOST')

    # Power BI Configuration
    POWERBI_CLIENT_ID = os.getenv('POWERBI_CLIENT_ID')
    POWERBI_CLIENT_SECRET = os.getenv('POWERBI_CLIENT_SECRET')
    POWERBI_TENANT_ID = os.getenv('POWERBI_TENANT_ID')
    POWERBI_AUTHORITY_URL = os.getenv('POWERBI_AUTHORITY_URL', 'https://login.microsoftonline.com/organizations')
    POWERBI_SCOPE = os.getenv('POWERBI_SCOPE', 'https://analysis.windows.net/powerbi/api/.default')

    # PPR — mesmas fontes da Plataforma de Gestão. O banco próprio do PPR
    # (mapa de indicadores, pesos, ordens e marcações) só é lido aqui; quem
    # edita é a gestão. A fato vem do dw (DATABASE_URL_DW).
    PPR_DATABASE_URL = os.getenv('DATABASE_URL_PPR')
    PPR_FATO_TABELA = os.getenv('PPR_FATO_TABELA', 'dw.fato_planejamento_indicadores')
    PPR_CACHE_MINUTOS = int(os.getenv('PPR_CACHE_MINUTOS', 10))

    # CORS
    CORS_ORIGINS = os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',')

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    SQLALCHEMY_ECHO = False

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    SQLALCHEMY_ECHO = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
