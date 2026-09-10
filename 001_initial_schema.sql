BEGIN;

CREATE TABLE sinners (
  id SERIAL PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  wiki_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE identities (
  id SERIAL PRIMARY KEY,
  sinner_id INTEGER NOT NULL REFERENCES sinners(id) ON DELETE CASCADE,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  rarity SMALLINT NOT NULL CHECK (rarity BETWEEN 1 AND 3),
  keyword_tags TEXT[] NOT NULL DEFAULT '{}',
  image_url TEXT,
  wiki_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX identities_sinner_id_idx ON identities(sinner_id);
CREATE INDEX identities_rarity_idx ON identities(rarity);

CREATE TABLE egos (
  id SERIAL PRIMARY KEY,
  sinner_id INTEGER NOT NULL REFERENCES sinners(id) ON DELETE CASCADE,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  rarity TEXT,
  keyword_tags TEXT[] NOT NULL DEFAULT '{}',
  image_url TEXT,
  wiki_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX egos_sinner_id_idx ON egos(sinner_id);

CREATE TABLE ego_gifts (
  id SERIAL PRIMARY KEY,
  slug TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  tier SMALLINT CHECK (tier BETWEEN 1 AND 4),
  keyword_tags TEXT[] NOT NULL DEFAULT '{}',
  description TEXT,
  image_url TEXT,
  wiki_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX ego_gifts_tier_idx ON ego_gifts(tier);

CREATE TABLE builds (
  id BIGSERIAL PRIMARY KEY,
  share_id CHAR(8) NOT NULL UNIQUE CHECK (share_id ~ '^[A-Za-z0-9_-]{8}$'),
  title TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 120),
  description TEXT NOT NULL DEFAULT '',
  formation_code TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX builds_share_id_idx ON builds(share_id);

CREATE TABLE build_slots (
  id BIGSERIAL PRIMARY KEY,
  build_id BIGINT NOT NULL REFERENCES builds(id) ON DELETE CASCADE,
  slot_order SMALLINT NOT NULL CHECK (slot_order BETWEEN 1 AND 12),
  sinner_id INTEGER REFERENCES sinners(id) ON DELETE SET NULL,
  identity_id INTEGER REFERENCES identities(id) ON DELETE SET NULL,
  ego_id INTEGER REFERENCES egos(id) ON DELETE SET NULL,
  gift_id INTEGER REFERENCES ego_gifts(id) ON DELETE SET NULL,
  notes TEXT NOT NULL DEFAULT '',
  CHECK (identity_id IS NOT NULL OR ego_id IS NOT NULL OR gift_id IS NOT NULL),
  UNIQUE (build_id, slot_order)
);
CREATE INDEX build_slots_build_id_idx ON build_slots(build_id);

CREATE TABLE floor_packs (
  id SERIAL PRIMARY KEY,
  floor_number SMALLINT NOT NULL CHECK (floor_number BETWEEN 1 AND 10),
  pack_name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  wiki_url TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (floor_number, pack_name)
);
CREATE INDEX floor_packs_floor_number_idx ON floor_packs(floor_number);

CREATE TABLE keyword_gift_priority (
  id SERIAL PRIMARY KEY,
  keyword TEXT NOT NULL,
  gift_id INTEGER NOT NULL REFERENCES ego_gifts(id) ON DELETE CASCADE,
  priority_rank SMALLINT NOT NULL CHECK (priority_rank > 0),
  rationale TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (keyword, gift_id),
  UNIQUE (keyword, priority_rank)
);
CREATE INDEX keyword_gift_priority_lookup_idx ON keyword_gift_priority(keyword, priority_rank);

COMMIT;
