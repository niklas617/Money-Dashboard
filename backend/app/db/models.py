from typing import Optional
from datetime import datetime, date
from sqlmodel import SQLModel, Field

# --- 1. DATENBANK-TABELLEN (Das, was gespeichert wird) ---

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    email: Optional[str] = Field(default=None, unique=True)
    password_hash: str

class Account(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    currency: str
    # Anfangssaldo (Geld auf dem Konto, bevor Buchungen erfasst wurden).
    # Damit stimmt der echte Kontostand = opening_balance + Summe aller Buchungen –
    # konsistent in Web-App, Flutter-App UND der Netto-Vermögens-Übersicht.
    opening_balance: float = Field(default=0.0)
    # NEU: ondelete="CASCADE" hinzugefügt
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")

class Category(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    # NEU: ondelete="CASCADE" hinzugefügt
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")

class Transaction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    amount: float
    note: str
    date: datetime = Field(default_factory=datetime.utcnow)
    # "Neutrale" Buchung: zaehlt weiterhin in den Kontostand/ins Gesamtvermoegen,
    # wird aber aus den Monats-Statistiken (Cashflow, Kategorie-Auswertung, Budget)
    # ausgeklammert. Fuer Sonderfaelle wie einen grossen Einmalkauf, der das
    # Monats-Ausgabenvolumen nicht verfaelschen soll.
    neutral: bool = Field(default=False)

    # NEU: ondelete="CASCADE" überall hinzugefügt (Löscht Buchungen, wenn Konto/Kategorie/User gelöscht wird)
    account_id: int = Field(foreign_key="account.id", ondelete="CASCADE")
    category_id: int = Field(foreign_key="category.id", ondelete="CASCADE")
    # Optionale Verknuepfung mit einem Vertrag/Abo (Modul "Vertraege & Abos").
    # Bewusst ohne DB-Fremdschluessel (einfache Light-Migration, plattformunabhaengig):
    # beim Loeschen eines Vertrags setzt das Backend diese Spalte wieder auf NULL.
    contract_id: Optional[int] = Field(default=None, index=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class BalanceAdjustment(SQLModel, table=True):
    # Saldo-Korrektur aus einem Bank-Abgleich. KEINE Buchung: zaehlt NICHT in
    # Cashflow, Kategorie-Analyse oder Budgets und erscheint nicht in der
    # Buchungsliste. Sie veraendert aber den Kontostand / das Gesamtvermoegen und
    # wird als datierte Stufe in den Saldo- und Netto-Vermoegens-Kurven gezeichnet.
    id: Optional[int] = Field(default=None, primary_key=True)
    account_id: int = Field(foreign_key="account.id", ondelete="CASCADE")
    amount: float                 # Delta auf den Kontostand (+/-)
    note: str = Field(default="")
    date: datetime = Field(default_factory=datetime.utcnow)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


# --- 2. EINGABE-MODELLE (Das, was das Frontend schickt) ---

class UserCreate(SQLModel):
    username: str
    password: str

class AccountCreate(SQLModel):
    name: str
    currency: str
    opening_balance: float = 0.0

class CategoryCreate(SQLModel):
    name: str

class TransactionCreate(SQLModel):
    amount: float
    note: str
    date: datetime = Field(default_factory=datetime.utcnow)
    account_id: int
    category_id: int
    neutral: bool = False
    contract_id: Optional[int] = None


class BalanceAdjustmentCreate(SQLModel):
    amount: float
    note: str = ""
    date: datetime = Field(default_factory=datetime.utcnow)


# --- PORTFOLIO ---

class Trade(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str = Field(index=True)
    asset_name: str
    asset_type: str   # "stock" | "crypto"
    trade_type: str   # "BUY"  | "SELL"
    quantity: float
    price_per_unit: float
    # CoinGecko-Coin-ID (z. B. "bitcoin"). Nur fuer Krypto relevant – so wird der
    # Kurs unabhaengig von der hartkodierten Symbol-Map geladen (analog zum Aktien-Symbol).
    coin_id: Optional[str] = Field(default=None)
    date: datetime = Field(default_factory=datetime.utcnow)
    # NEU: ondelete="CASCADE" hinzugefügt
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class TradeCreate(SQLModel):
    symbol: str
    asset_name: str
    asset_type: str
    trade_type: str
    quantity: float
    price_per_unit: float
    coin_id: Optional[str] = None
    date: datetime = Field(default_factory=datetime.utcnow)


# --- BUDGETS (monatliches Limit pro Kategorie) ---

class Budget(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    category_id: int = Field(foreign_key="category.id", ondelete="CASCADE")
    monthly_limit: float
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class BudgetSet(SQLModel):
    monthly_limit: float


# --- KURS-ALERTS (serverseitige Liste; Feldnamen passen zur Flutter-App) ---

class PriceAlert(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    symbol: str
    asset_type: str   # "stock" | "crypto"
    target_price: float
    above: bool       # True = ueber Ziel benachrichtigen, False = unter
    enabled: bool = True
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class PriceAlertCreate(SQLModel):
    symbol: str
    asset_type: str = "crypto"
    target_price: float
    above: bool = True


# --- PHYSISCHE WERTE / SACHWERTE (Edelmetalle etc.) ---
# Eine Zeile = EINE Kauf-Position. In der Uebersicht werden Positionen pro Metall
# aggregiert; auf der Detailseite einzeln gelistet. `asset_class` haelt das Modell
# offen fuer spaetere Sachwerte (z. B. "cash", "collectible") ohne Schema-Umbau.

class PhysicalAsset(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    asset_class: str = Field(default="metal")   # "metal" | (spaeter: "cash","collectible")
    metal: str                                  # "XAU","XAG","XPT","XPD","XCU" oder Freitext
    name: str                                   # Anzeigename (Gold, Silber, …)
    quantity: float                             # Menge (in `unit`)
    unit: str = Field(default="g")              # "g" | "kg" | "oz" (Feinunze)
    # Feingehalt in Promille – als Dezimalzahl, damit 4-stellige Feinheiten wie
    # 999,9 ‰ (9999er, z. B. Maple Leaf) verlustfrei speicherbar sind.
    fineness: float = Field(default=999.0)
    purchase_price_eur: float = Field(default=0.0)  # Gesamt-Kaufpreis dieser Position in EUR
    purchase_date: datetime = Field(default_factory=datetime.utcnow)
    storage_location: Optional[str] = Field(default=None)  # Lagerort (optional)
    note: Optional[str] = Field(default=None)              # Notiz (optional)
    # Spotkurs (EUR/g) zum Kaufdatum – fuer das Aufgeld. Wird EINMAL ermittelt
    # (auto beim Speichern, wenn Kauf <=30 Tage her; sonst manuell) und bleibt fix.
    purchase_spot_eur_per_gram: Optional[float] = Field(default=None)
    purchase_spot_source: Optional[str] = Field(default=None)  # "auto" | "manual"
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class PhysicalAssetCreate(SQLModel):
    metal: str
    name: str
    quantity: float
    unit: str = "g"
    fineness: float = 999.0
    purchase_price_eur: float = 0.0
    purchase_date: datetime = Field(default_factory=datetime.utcnow)
    storage_location: Optional[str] = None
    note: Optional[str] = None
    asset_class: str = "metal"
    # Optionaler manueller Spotkurs (EUR/g) zum Kaufdatum (fuer Kaeufe > 30 Tage).
    manual_spot_eur_per_gram: Optional[float] = None


class PhysicalAssetUpdate(SQLModel):
    metal: Optional[str] = None
    name: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    fineness: Optional[float] = None
    purchase_price_eur: Optional[float] = None
    purchase_date: Optional[datetime] = None
    storage_location: Optional[str] = None
    note: Optional[str] = None
    manual_spot_eur_per_gram: Optional[float] = None


# --- KEY/VALUE-CACHE (Kurs-Snapshots + Kontingent-Zaehler fuer externe APIs) ---
# Schont das knappe metals.dev-Kontingent: der Spot-Snapshot wird zwischenge-
# speichert und nur nach Ablauf der TTL (und nicht am Wochenende) neu geholt.

class PriceCache(SQLModel, table=True):
    key: str = Field(primary_key=True)
    data: str                      # JSON-String
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# --- VERTRAEGE & ABOS (Fixkosten, Kuendigungsfristen) ---
# Ein Datensatz = EIN laufender Vertrag / Abo. Betraege als GANZE CENT (int),
# damit keine Rundungsfehler entstehen (erst summieren, dann runden – im Client).
# Datumsfelder als reines Datum (date), Anzeige im Client als TT.MM.JJJJ.

class Contract(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    amount_cents: int                      # Gesamtpreis in ganzen Cent
    rhythm: str                            # "monthly"|"quarterly"|"semiannual"|"annual"

    provider: Optional[str] = Field(default=None)
    category: Optional[str] = Field(default=None)          # Freitext-Kategorie des Vertrags
    contract_number: Optional[str] = Field(default=None)

    start_date: Optional[date] = Field(default=None)
    end_date: Optional[date] = Field(default=None)
    next_charge_date: Optional[date] = Field(default=None)

    # Kuendigungsfrist: Zahl + Einheit ("days"|"weeks"|"months")
    cancellation_period_value: Optional[int] = Field(default=None)
    cancellation_period_unit: Optional[str] = Field(default=None)

    # Verlaengerung: "none" (keine) | "months" (um X Monate) | "open" (unbefristet weiter)
    renewal_type: str = Field(default="none")
    renewal_months: Optional[int] = Field(default=None)

    notes: Optional[str] = Field(default=None)

    contact_name: Optional[str] = Field(default=None)
    contact_phone: Optional[str] = Field(default=None)
    contact_email: Optional[str] = Field(default=None)

    # Status: "active" | "cancelled" (gekuendigt, laeuft bis cancelled_until) | "expired"
    status: str = Field(default="active")
    cancelled_until: Optional[date] = Field(default=None)

    # Probeabo
    is_trial: bool = Field(default=False)
    trial_end_date: Optional[date] = Field(default=None)

    # Geteilter Vertrag: "none" | "amount" (mein Anteil in Cent) | "percent" (mein Anteil in %)
    share_type: str = Field(default="none")
    share_value: Optional[float] = Field(default=None)

    # Preisverlauf als JSON-String: [{"amount_cents": int, "valid_from": "YYYY-MM-DD"}]
    # Der Client pflegt die Liste und schickt sie komplett mit (plattformunabhaengig,
    # kein JSON-Spaltentyp noetig -> laeuft identisch auf SQLite und Postgres).
    price_history: str = Field(default="[]")

    created_at: datetime = Field(default_factory=datetime.utcnow)
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", ondelete="CASCADE")


class ContractCreate(SQLModel):
    name: str
    amount_cents: int
    rhythm: str = "monthly"
    provider: Optional[str] = None
    category: Optional[str] = None
    contract_number: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    next_charge_date: Optional[date] = None
    cancellation_period_value: Optional[int] = None
    cancellation_period_unit: Optional[str] = None
    renewal_type: str = "none"
    renewal_months: Optional[int] = None
    notes: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    status: str = "active"
    cancelled_until: Optional[date] = None
    is_trial: bool = False
    trial_end_date: Optional[date] = None
    share_type: str = "none"
    share_value: Optional[float] = None
    price_history: str = "[]"


class ContractUpdate(SQLModel):
    # Alle Felder optional -> partielles Update.
    name: Optional[str] = None
    amount_cents: Optional[int] = None
    rhythm: Optional[str] = None
    provider: Optional[str] = None
    category: Optional[str] = None
    contract_number: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    next_charge_date: Optional[date] = None
    cancellation_period_value: Optional[int] = None
    cancellation_period_unit: Optional[str] = None
    renewal_type: Optional[str] = None
    renewal_months: Optional[int] = None
    notes: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    contact_email: Optional[str] = None
    status: Optional[str] = None
    cancelled_until: Optional[date] = None
    is_trial: Optional[bool] = None
    trial_end_date: Optional[date] = None
    share_type: Optional[str] = None
    share_value: Optional[float] = None
    price_history: Optional[str] = None

