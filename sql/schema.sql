-- All records in this case study are generated, not an extract of the source system.
CREATE TABLE accounts (
    account_id INTEGER PRIMARY KEY, role VARCHAR NOT NULL,
    created_at DATE NOT NULL CHECK (role IN ('owner', 'provider'))
);
CREATE TABLE monthly_events (
    month DATE NOT NULL, stage VARCHAR NOT NULL,
    observations INTEGER NOT NULL CHECK (observations >= 0),
    PRIMARY KEY (month, stage)
);
CREATE TABLE conversations (
    conversation_id INTEGER PRIMARY KEY, owner_id INTEGER REFERENCES accounts(account_id),
    provider_id INTEGER REFERENCES accounts(account_id), created_at TIMESTAMP NOT NULL
);
CREATE TABLE messages (
    message_id INTEGER PRIMARY KEY, conversation_id INTEGER REFERENCES conversations(conversation_id),
    sent_at TIMESTAMP NOT NULL, expresses_booking_intent BOOLEAN NOT NULL
);
CREATE TABLE bookings (
    booking_id INTEGER PRIMARY KEY, owner_id INTEGER REFERENCES accounts(account_id),
    provider_id INTEGER REFERENCES accounts(account_id), conversation_id INTEGER UNIQUE REFERENCES conversations(conversation_id),
    created_at TIMESTAMP NOT NULL, service_type VARCHAR NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('paid', 'cancelled', 'created')),
    total_amount DECIMAL(10,2) NOT NULL CHECK (total_amount >= 0),
    fee_amount DECIMAL(10,2) NOT NULL CHECK (fee_amount BETWEEN 0 AND total_amount)
);
