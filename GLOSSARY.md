## Environment & Tools
Virtual environment (venv) — an isolated folder containing its own Python and packages, separate from your system-wide Python, so different projects don't interfere with each other's dependencies.

PostgreSQL (Postgres) — the actual database software that stores your data on disk and manages reading/writing it safely.
psql — the command-line tool used to talk directly to PostgreSQL — type SQL commands, see results, manage databases.
pgAdmin — a graphical (visual) interface for PostgreSQL, so you can browse tables and data by clicking instead of typing commands.

## Web Framework
FastAPI — a Python framework for building APIs; it lets your code expose URLs that other programs can send requests to and get data back from.

uvicorn — the actual server program that runs your FastAPI app and keeps it "listening" for incoming requests.

Route / endpoint — a specific URL your app responds to (e.g., / or /stocks) paired with a function that runs when someone visits it.

Request — what a client (browser, app) sends to your server, asking for something.

Response — what your server sends back, usually as JSON.

Async / await — a way of writing code so your server can handle other tasks while waiting on something slow (like a database query or external API call), instead of freezing.
Database Layer

SQLAlchemy — a Python library (an ORM) that lets you interact with a database using Python classes instead of writing raw SQL.

ORM (Object-Relational Mapping) — a technique that translates Python classes/objects into database tables and rows, and vice versa.

Engine — the actual connection between your Python code and the PostgreSQL database; it knows the address, credentials, and database name.

Base — a starting template that all your table-defining classes inherit from, so SQLAlchemy knows they represent database tables.

Session — a temporary "conversation" with the database — you open it, run some queries, then close it.

Model — a Python class (like your Stock class) that represents one table's structure — its columns and data types.

Table — the actual structure inside PostgreSQL where rows of data are stored (e.g., stocks).

Column — one field within a table (e.g., symbol, price) — defines what kind of data goes in that slot.

Primary key — a column that uniquely identifies each row in a table (no two rows can share it).

## Data Validation
Pydantic — the library FastAPI uses to define the shape of data going in/out (used for request/response models) and automatically validate it.

.env file — a file where secrets (like database passwords, API keys) are stored separately from your code, so they're never hardcoded or accidentally shared publicly.

## RSI
Your project isn't trying to give investment advice — it's building an alert system. RSI gives you a quantifiable, well-established trigger point ("RSI crossed 70" or "RSI crossed 30") instead of some vague, undefined notion of "this stock looks weird." It's a standardized signal other traders and analysts already recognize, which is exactly why using it (rather than inventing your own arbitrary formula) makes your project's logic legible and defensible — anyone in finance immediately understands what "RSI-based alert" means without you having to explain a custom metric from scratch.


# uvicorn main:app --reload

# psql -U postgres -d marketpulse

in real production systems, you wouldn't just drop tables to add columns — you'd use a migration tool like Alembic to alter tables without losing data. Not needed at your current stage, but worth knowing this is a real limitation of what we just did.

Quick note on **result — this is Python's dictionary unpacking syntax. It takes all the key-value pairs from result and merges them directly into the response dictionary, alongside "symbol", rather than nesting result as a sub-object. So instead of {"symbol": "AAPL", "result": {...}}, you get a flat {"symbol": "AAPL", "today_volume": ..., "is_unusual": ..., ...} — cleaner to read.