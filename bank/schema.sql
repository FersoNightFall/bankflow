CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE, password TEXT,
    role TEXT NOT NULL CHECK(role IN ('operator','manager'))
);
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT NOT NULL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    balance INTEGER NOT NULL DEFAULT 0 CHECK(typeof(balance)='integer' AND balance BETWEEN 0 AND 999999999999),
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','blocked','closed')),
    opened_at TEXT NOT NULL,
    CHECK (status!='closed' OR balance=0)
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('open','deposit','withdraw','transfer','block','unblock','close')),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    account_id INTEGER REFERENCES accounts(id),
    target_id INTEGER REFERENCES accounts(id),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount BETWEEN 0 AND 999999999999),
    note TEXT NOT NULL DEFAULT '',
    author_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','cancelled')),
    reviewer_id INTEGER REFERENCES users(id),
    resolved_at TEXT,
    reason TEXT NOT NULL DEFAULT '',
    nonce TEXT NOT NULL,
    UNIQUE(author_id,nonce),
    CHECK ((kind='transfer' AND target_id IS NOT NULL AND target_id!=account_id)
           OR (kind!='transfer' AND target_id IS NULL)),
    CHECK ((kind IN ('deposit','withdraw','transfer')) = (amount>0)),
    CHECK (kind='open' OR account_id IS NOT NULL),
    CHECK ((status='pending')=(reviewer_id IS NULL)),
    CHECK ((status='pending')=(resolved_at IS NULL)),
    CHECK (status NOT IN ('approved','rejected') OR author_id!=reviewer_id)
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    account_id INTEGER NOT NULL REFERENCES accounts(id),
    delta INTEGER NOT NULL CHECK(typeof(delta)='integer' AND delta!=0),
    balance_after INTEGER NOT NULL CHECK(balance_after>=0),
    created_at TEXT NOT NULL,
    UNIQUE(request_id,account_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    request_id INTEGER REFERENCES requests(id),
    action TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS clients_accounts ON accounts(client_id);
CREATE INDEX IF NOT EXISTS queue ON requests(status,created_at);
CREATE INDEX IF NOT EXISTS statement ON entries(account_id,id);
CREATE INDEX IF NOT EXISTS history ON events(request_id,id);
