-- One row is one price, in rupees per gram, at one moment.
CREATE TABLE IF NOT EXISTS prices (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    metal          text           NOT NULL CHECK (metal IN ('gold_24k', 'gold_22k', 'silver')),
    -- 'live' is a rate from the twice-daily job; 'daily' is a past day's closing price.
    kind           text           NOT NULL CHECK (kind IN ('live', 'daily')),
    price_per_gram numeric(14, 4) NOT NULL CHECK (price_per_gram > 0),
    source         text           NOT NULL,
    price_time     timestamptz    NOT NULL,                -- when the market set this price
    fetched_at     timestamptz    NOT NULL DEFAULT now(),  -- when we last fetched it
    UNIQUE (metal, kind, price_time)
);

-- One row is one news article that can move gold or silver prices.
CREATE TABLE IF NOT EXISTS news (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url          text        NOT NULL UNIQUE,
    title        text        NOT NULL,
    publisher    text        NOT NULL,
    published_at timestamptz NOT NULL,
    topic        text        NOT NULL,
    effect       text        NOT NULL,
    summary      text        NOT NULL,               -- our simple explanation, written by Gemini
    saved_at     timestamptz NOT NULL DEFAULT now()
);
