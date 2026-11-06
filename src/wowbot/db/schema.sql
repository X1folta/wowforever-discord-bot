CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS entities (
    kind          text NOT NULL,
    id            bigint NOT NULL,
    name_en       text NOT NULL,
    name_de       text,
    data          jsonb NOT NULL,
    mixed_de      boolean NOT NULL,
    content_hash  text NOT NULL,
    source_commit text NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, id)
);
CREATE INDEX IF NOT EXISTS entities_name_en_trgm ON entities USING gin (name_en gin_trgm_ops);
CREATE INDEX IF NOT EXISTS entities_name_de_trgm ON entities USING gin (name_de gin_trgm_ops);

-- Ein Chunk pro Entität und Sprache. 'simple' stemmt nicht, passt also für DE und EN.
CREATE TABLE IF NOT EXISTS chunks (
    kind      text NOT NULL,
    entity_id bigint NOT NULL,
    lang      text NOT NULL,
    content   text NOT NULL,
    embedding vector(1024) NOT NULL,
    fts       tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    PRIMARY KEY (kind, entity_id, lang),
    FOREIGN KEY (kind, entity_id) REFERENCES entities (kind, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_fts ON chunks USING gin (fts);

-- Geprüfte Wiki-Adressen, url bleibt NULL wenn keine passende Seite existiert.
CREATE TABLE IF NOT EXISTS wiki_links (
    kind       text NOT NULL,
    entity_id  bigint NOT NULL,
    name_en    text NOT NULL,
    name_de    text,
    url        text,
    checked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, entity_id)
);

-- Faktenfelder ändern sich ohne Neu-Embedding, die Suchtexte bleiben unberührt.
ALTER TABLE entities ADD COLUMN IF NOT EXISTS facts jsonb NOT NULL DEFAULT '{}';
ALTER TABLE wiki_links ADD COLUMN IF NOT EXISTS title text;
ALTER TABLE wiki_links ADD COLUMN IF NOT EXISTS resolver_version integer NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS zones (
    id   bigint PRIMARY KEY,
    name text NOT NULL
);

-- Gebiete aus dem Spielclient, mit deutschen Namen und Teilgebieten. Nur für die Ortsprüfung.
CREATE TABLE IF NOT EXISTS areas (
    id        bigint PRIMARY KEY,
    name_en   text NOT NULL,
    name_de   text,
    parent_id bigint NOT NULL DEFAULT 0
);
-- Der neuere Client übersetzt mehr, etwa Sturmwind statt Stormwind. Beide Namen gelten.
ALTER TABLE areas ADD COLUMN IF NOT EXISTS name_de_alt text;

-- Text-to-SQL sieht nur diese Views, nie die Basistabellen oder Feedback und Nutzer-IDs.
CREATE SCHEMA IF NOT EXISTS bot_read;

CREATE OR REPLACE VIEW bot_read.quests AS
SELECT e.id, e.name_en, e.name_de,
       (e.data->>'questLevel')::int AS level,
       (e.data->>'requiredLevel')::int AS required_level,
       z.name AS zone,
       (e.data->>'is_new')::boolean AS not_in_era_base,
       coalesce((e.facts->>'experience')::int, (e.facts->'wiki'->>'experience')::int) AS experience,
       (e.facts->'wiki'->>'money_copper')::int AS money_copper,
       coalesce(jsonb_array_length(e.facts->'reward_items'), 0) AS reward_item_count,
       -- Bitmasken aus QuestieDB: Allianz 77, Horde 178, ohne Angabe für beide.
       CASE WHEN coalesce((e.data->>'requiredRaces')::bigint, 0) & 255 = 0 THEN 'both'
            WHEN (e.data->>'requiredRaces')::bigint & 178 = 0 THEN 'alliance'
            WHEN (e.data->>'requiredRaces')::bigint & 77 = 0 THEN 'horde'
            ELSE 'both' END AS faction,
       (e.data->>'preQuestSingle')::text AS required_quests,
       (e.data->>'nextQuestInChain')::bigint AS next_quest_id
FROM entities e
LEFT JOIN zones z ON z.id = (e.data->>'zoneOrSort')::bigint
WHERE e.kind = 'quest';

CREATE OR REPLACE VIEW bot_read.npcs AS
SELECT e.id, e.name_en, e.name_de,
       e.data->>'subName' AS title_en,
       e.data->'deDE'->>'subName' AS title_de,
       (e.data->>'minLevel')::int AS min_level,
       (e.data->>'maxLevel')::int AS max_level,
       e.data->>'friendlyToFaction' AS friendly_to,
       z.name AS zone
FROM entities e
LEFT JOIN zones z ON z.id = (e.data->>'zoneID')::bigint
WHERE e.kind = 'npc';

CREATE OR REPLACE VIEW bot_read.items AS
SELECT e.id, e.name_en, e.name_de,
       (e.data->>'itemLevel')::int AS item_level,
       (e.data->>'requiredLevel')::int AS required_level,
       (e.data->>'startQuest')::bigint AS starts_quest_id,
       CASE WHEN (e.data->>'class')::int = 2 THEN CASE (e.data->>'subClass')::int
           WHEN 0 THEN 'axe_1h' WHEN 1 THEN 'axe_2h' WHEN 2 THEN 'bow' WHEN 3 THEN 'gun'
           WHEN 4 THEN 'mace_1h' WHEN 5 THEN 'mace_2h' WHEN 6 THEN 'polearm'
           WHEN 7 THEN 'sword_1h' WHEN 8 THEN 'sword_2h' WHEN 10 THEN 'staff'
           WHEN 13 THEN 'fist' WHEN 15 THEN 'dagger' WHEN 16 THEN 'thrown'
           WHEN 18 THEN 'crossbow' WHEN 19 THEN 'wand' WHEN 20 THEN 'fishing_pole'
       END END AS weapon_type
FROM entities e
WHERE e.kind = 'item';

CREATE OR REPLACE VIEW bot_read.objects AS
SELECT e.id, e.name_en, e.name_de, z.name AS zone
FROM entities e
LEFT JOIN zones z ON z.id = (e.data->>'zoneID')::bigint
WHERE e.kind = 'object';

CREATE OR REPLACE VIEW bot_read.quest_givers AS
SELECT e.id AS quest_id, giver::bigint AS npc_id
FROM entities e, jsonb_array_elements_text(
    CASE WHEN jsonb_typeof(e.data->'startedBy'->0) = 'array' THEN e.data->'startedBy'->0 ELSE '[]' END
) AS giver
WHERE e.kind = 'quest';

CREATE OR REPLACE VIEW bot_read.quest_rewards AS
SELECT e.id AS quest_id, reward::bigint AS item_id
FROM entities e, jsonb_array_elements_text(coalesce(e.facts->'reward_items', '[]')) AS reward
WHERE e.kind = 'quest';

CREATE OR REPLACE VIEW bot_read.quest_classes AS
SELECT e.id AS quest_id, c.class,
       (e.data->>'requiredClasses')::bigint & 1503 = c.bit AS is_exclusive
FROM entities e
JOIN (VALUES (1, 'warrior'), (2, 'paladin'), (4, 'hunter'), (8, 'rogue'), (16, 'priest'),
             (64, 'shaman'), (128, 'mage'), (256, 'warlock'), (1024, 'druid')) AS c(bit, class)
  ON (e.data->>'requiredClasses')::bigint & c.bit <> 0
WHERE e.kind = 'quest';

CREATE OR REPLACE VIEW bot_read.quest_professions AS
SELECT e.id AS quest_id, p.profession, (e.data->'requiredSkill'->>1)::int AS skill_level
FROM entities e
JOIN (VALUES (129, 'first_aid'), (164, 'blacksmithing'), (165, 'leatherworking'), (171, 'alchemy'),
             (182, 'herbalism'), (185, 'cooking'), (186, 'mining'), (197, 'tailoring'),
             (202, 'engineering'), (333, 'enchanting'), (356, 'fishing'), (393, 'skinning'))
     AS p(skill, profession)
  ON (e.data->'requiredSkill'->>0)::int = p.skill
WHERE e.kind = 'quest' AND jsonb_typeof(e.data->'requiredSkill') = 'array';

-- Fertiger Join, damit das Modell Belohnungsfragen nicht selbst zusammensetzen muss.
CREATE OR REPLACE VIEW bot_read.quest_reward_details AS
SELECT q.id AS quest_id, q.name_en AS quest_name_en, q.name_de AS quest_name_de, q.level, q.zone,
       q.faction, i.id AS item_id, i.name_en AS item_name_en, i.name_de AS item_name_de,
       i.item_level, i.weapon_type
FROM bot_read.quest_rewards r
JOIN bot_read.quests q ON q.id = r.quest_id
JOIN bot_read.items i ON i.id = r.item_id;

CREATE OR REPLACE VIEW bot_read.item_drops AS
SELECT e.id AS item_id, npc::bigint AS npc_id
FROM entities e, jsonb_array_elements_text(
    CASE WHEN jsonb_typeof(e.data->'npcDrops') = 'array' THEN e.data->'npcDrops' ELSE '[]' END
) AS npc
WHERE e.kind = 'item';

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'wowbot_reader') THEN
        CREATE ROLE wowbot_reader NOLOGIN;
    END IF;
END $$;
GRANT USAGE ON SCHEMA bot_read TO wowbot_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA bot_read TO wowbot_reader;

CREATE TABLE IF NOT EXISTS answers (
    message_id    bigint PRIMARY KEY,
    channel_id    bigint NOT NULL,
    user_id       bigint NOT NULL,
    question      text NOT NULL,
    answer        text NOT NULL,
    lang          text NOT NULL,
    sources       jsonb NOT NULL,
    input_tokens  integer NOT NULL,
    output_tokens integer NOT NULL,
    latency_ms    integer NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS feedback (
    message_id bigint NOT NULL REFERENCES answers (message_id) ON DELETE CASCADE,
    user_id    bigint NOT NULL,
    value      smallint NOT NULL CHECK (value IN (-1, 1)),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (message_id, user_id)
);

-- Meldungen von Nutzern. Ihr Text erreicht das Modell erst als bestätigter Fakt.
CREATE TABLE IF NOT EXISTS reports (
    id         bigserial PRIMARY KEY,
    text       text NOT NULL,
    embedding  vector(1024) NOT NULL,
    channel_id bigint,
    message_id bigint,
    status     text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'confirmed', 'rejected')),
    decided_by bigint,
    decided_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS report_votes (
    report_id  bigint NOT NULL REFERENCES reports (id) ON DELETE CASCADE,
    user_id    bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (report_id, user_id)
);

CREATE TABLE IF NOT EXISTS confirmed_facts (
    id         bigserial PRIMARY KEY,
    statement  text NOT NULL,
    embedding  vector(1024) NOT NULL,
    author_id  bigint NOT NULL,
    report_id  bigint REFERENCES reports (id),
    active     boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Items direkt aus dem Forever-Client, füllt sich beim ersten Start des Bots von selbst.
CREATE TABLE IF NOT EXISTS client_items (
    id             bigint PRIMARY KEY,
    name_en        text NOT NULL,
    name_de        text,
    description    text,
    description_de text,
    quality        integer NOT NULL,
    item_level     integer NOT NULL,
    required_level integer NOT NULL,
    inventory_type integer NOT NULL,
    delay_ms       integer NOT NULL,
    sell_price     bigint NOT NULL,
    bonding        integer NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_haikus (
    day       date PRIMARY KEY,
    text      text NOT NULL,
    posted_at timestamptz
);

-- Zeitlich begrenzte Aufträge an den Verwalter, überleben dadurch einen Neustart.
CREATE TABLE IF NOT EXISTS timed_actions (
    id         bigserial PRIMARY KEY,
    kind       text NOT NULL,
    guild_id   bigint NOT NULL,
    channel_id bigint,
    user_id    bigint,
    payload    jsonb NOT NULL DEFAULT '{}',
    due_at     timestamptz NOT NULL,
    done       boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS timed_actions_due ON timed_actions (due_at) WHERE NOT done;

-- Dropchancen aus CMaNGOS Classic (GPL-3.0), Prozent pro Plünderung. Forever kann abweichen.
CREATE TABLE IF NOT EXISTS drop_chances (
    item_id     bigint NOT NULL,
    item_name   text NOT NULL,
    source_kind text NOT NULL CHECK (source_kind IN ('npc', 'object', 'container', 'pickpocket', 'skinning')),
    source_id   bigint NOT NULL,
    source_name text NOT NULL,
    chance      real NOT NULL,
    quest_only  boolean NOT NULL,
    conditional boolean NOT NULL,
    min_count   integer NOT NULL,
    max_count   integer NOT NULL
);
CREATE INDEX IF NOT EXISTS drop_chances_item ON drop_chances (item_id);
CREATE INDEX IF NOT EXISTS drop_chances_item_name_trgm ON drop_chances USING gin (item_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS drop_chances_source_name_trgm ON drop_chances USING gin (source_name gin_trgm_ops);

-- Deutsche Namen kommen aus dem Forever-Client und QuestieDB, CMaNGOS kennt nur Englisch.
CREATE OR REPLACE VIEW bot_read.drop_chances AS
SELECT d.item_id, d.item_name AS item_name_en, ci.name_de AS item_name_de,
       d.source_kind, d.source_id, d.source_name AS source_name_en, e.name_de AS source_name_de,
       d.chance AS chance_percent, d.quest_only, d.conditional, d.min_count, d.max_count
FROM drop_chances d
LEFT JOIN client_items ci ON ci.id = d.item_id
LEFT JOIN entities e ON e.id = d.source_id
 AND e.kind = CASE d.source_kind WHEN 'object' THEN 'object' WHEN 'container' THEN 'item' ELSE 'npc' END;
GRANT SELECT ON bot_read.drop_chances TO wowbot_reader;
