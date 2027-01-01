import os
from pathlib import Path
from sqlalchemy import create_engine, inspect, text
from sqlmodel import SQLModel
from backend.app.core.settings import settings

# 1. URL holen
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    DATABASE_URL = settings.database_url

# --- SICHERHEITS-REINIGUNG ---
if DATABASE_URL:
    DATABASE_URL = DATABASE_URL.strip('"').strip("'").strip()
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# SQLite Konfiguration
connect_args = {}
if DATABASE_URL and "sqlite" in DATABASE_URL:
    if DATABASE_URL.startswith("sqlite:///./"):
        base_dir = Path(__file__).resolve().parents[3]
        db_file = base_dir / DATABASE_URL.replace("sqlite:///./", "")
        DATABASE_URL = f"sqlite:///{db_file.as_posix()}"
    connect_args = {"check_same_thread": False}

# --- ENGINE KONFIGURATION (Postgres vs SQLite) ---
try:
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL ist leer!")

    # Standard-Argumente
    # echo=False: SQL-Logging aus. Bei True wird jede einzelne Query geloggt –
    # auf Render/Neon extrem laut und spuerbar langsamer. Zum Debuggen per
    # Umgebungsvariable SQL_ECHO=true kurzzeitig aktivierbar.
    engine_args = {"echo": os.getenv("SQL_ECHO", "false").lower() == "true"}

    # Spezielle Einstellungen für PostgreSQL/Neon
    if "postgresql" in DATABASE_URL:
        engine_args.update({
            "pool_pre_ping": True,    # Prueft vor jeder Abfrage: "Ist die DB noch da?"
            "pool_recycle": 300,      # Verbindungen nach 5 Min refreshen
            "pool_size": 10,          # Verbindungen im Pool halten
            "max_overflow": 20,       # Erlaubt kurzzeitige Lastspitzen
            "connect_args": {"sslmode": "require"} # Erzwingt SSL-Verbindung
        })
    else:
        # SQLite Einstellungen
        engine_args["connect_args"] = connect_args

    engine = create_engine(DATABASE_URL, **engine_args)

except Exception as e:
    print(f"❌ FEHLER: Konnte Datenbank nicht verbinden.")
    raise e

def _run_light_migrations() -> None:
    """Minimal-Migrationen fuer additive Spalten (SQLModel.create_all aendert
    bestehende Tabellen nicht). Idempotent: prueft vorhandene Spalten und legt
    fehlende an. Funktioniert auf SQLite und Postgres.
    """
    insp = inspect(engine)
    tables = insp.get_table_names()

    # trade.coin_id (CoinGecko-ID fuer Krypto) nachruesten
    if "trade" in tables:
        cols = {c["name"] for c in insp.get_columns("trade")}
        if "coin_id" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE trade ADD COLUMN coin_id VARCHAR"))

    # account.opening_balance (Anfangssaldo) nachruesten
    if "account" in tables:
        cols = {c["name"] for c in insp.get_columns("account")}
        if "opening_balance" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE account ADD COLUMN opening_balance FLOAT DEFAULT 0"))

    # transaction.neutral (aus Statistiken ausgeklammerte Buchung) nachruesten.
    # Default FALSE, damit alle Bestandsbuchungen wie bisher in die Statistik zaehlen.
    if "transaction" in tables:
        cols = {c["name"] for c in insp.get_columns("transaction")}
        if "neutral" not in cols:
            with engine.begin() as conn:
                if "postgresql" in str(engine.url):
                    conn.execute(text(
                        "ALTER TABLE \"transaction\" ADD COLUMN neutral BOOLEAN NOT NULL DEFAULT FALSE"
                    ))
                else:
                    conn.execute(text(
                        "ALTER TABLE \"transaction\" ADD COLUMN neutral BOOLEAN NOT NULL DEFAULT 0"
                    ))

    # physicalasset.fineness: von INTEGER auf FLOAT/DOUBLE anheben, damit 4-stellige
    # Feinheiten wie 999,9 ‰ verlustfrei speicherbar sind. Nur auf Postgres noetig
    # (SQLite ist dynamisch typisiert). Idempotent: nur wenn Spalte noch integer ist.
    if "physicalasset" in tables and "postgresql" in str(engine.url):
        for col in insp.get_columns("physicalasset"):
            if col["name"] == "fineness" and "int" in str(col["type"]).lower():
                with engine.begin() as conn:
                    conn.execute(text(
                        "ALTER TABLE physicalasset ALTER COLUMN fineness TYPE DOUBLE PRECISION"
                    ))
                break

    # physicalasset: Spot-zum-Kaufdatum (Aufgeld) nachruesten
    if "physicalasset" in tables:
        cols = {c["name"] for c in insp.get_columns("physicalasset")}
        with engine.begin() as conn:
            if "purchase_spot_eur_per_gram" not in cols:
                conn.execute(text("ALTER TABLE physicalasset ADD COLUMN purchase_spot_eur_per_gram FLOAT"))
            if "purchase_spot_source" not in cols:
                conn.execute(text("ALTER TABLE physicalasset ADD COLUMN purchase_spot_source VARCHAR"))

    # transaction.contract_id (Verknuepfung Buchung <-> Vertrag/Abo) nachruesten.
    # Einfache nullbare Spalte ohne DB-Fremdschluessel (plattformunabhaengig).
    if "transaction" in tables:
        cols = {c["name"] for c in insp.get_columns("transaction")}
        if "contract_id" not in cols:
            with engine.begin() as conn:
                conn.execute(text('ALTER TABLE "transaction" ADD COLUMN contract_id INTEGER'))


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    try:
        _run_light_migrations()
    except Exception as e:
        # Migration darf den Start nie verhindern – nur loggen.
        print(f"⚠️  Light-Migration übersprungen: {e}")