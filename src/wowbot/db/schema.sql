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

-- Weitere Tabellen aus dem Forever-Client (ingest/client_world.py). Enthalten auch neue Forever-Inhalte.
CREATE TABLE IF NOT EXISTS client_names (
    kind    text   NOT NULL CHECK (kind IN ('spell', 'skill', 'item_set', 'faction', 'family', 'map')),
    id      bigint NOT NULL,
    name_en text   NOT NULL,
    name_de text,
    PRIMARY KEY (kind, id)
);
CREATE TABLE IF NOT EXISTS client_recipes (
    spell_id       bigint PRIMARY KEY,
    skill_id       bigint  NOT NULL,
    skill_yellow   integer NOT NULL,
    skill_grey     integer NOT NULL,
    creates_item   bigint,
    creates_count  integer
);
CREATE TABLE IF NOT EXISTS client_recipe_reagents (
    spell_id bigint  NOT NULL,
    item_id  bigint  NOT NULL,
    count    integer NOT NULL
);
CREATE TABLE IF NOT EXISTS client_mounts (
    spell_id  bigint PRIMARY KEY,
    name_en   text NOT NULL,
    name_de   text,
    source_en text,
    source_de text
);
CREATE TABLE IF NOT EXISTS client_maps (
    id          bigint PRIMARY KEY,
    max_players integer NOT NULL,
    is_raid     boolean NOT NULL
);
-- Fraktionen aus dem Forever-Client (ingest/client_factions.py), Grundlage für die Angreifbarkeit.
CREATE TABLE IF NOT EXISTS client_faction_templates (
    id           bigint PRIMARY KEY,
    faction      bigint   NOT NULL,
    faction_group integer NOT NULL,
    friend_group integer  NOT NULL,
    enemy_group  integer  NOT NULL,
    enemies      bigint[] NOT NULL,
    friends      bigint[] NOT NULL
);
CREATE TABLE IF NOT EXISTS client_factions (
    id               bigint PRIMARY KEY,
    reputation_index integer   NOT NULL,
    race_masks       bigint[]  NOT NULL,
    class_masks      bigint[]  NOT NULL,
    reputation_flags integer[] NOT NULL
);

-- Classic-Werte aus CMaNGOS (ingest/cmangos_world.py), neue Forever-Inhalte fehlen.
CREATE TABLE IF NOT EXISTS cm_npcs (
    npc_id    bigint PRIMARY KEY,
    family_id integer NOT NULL,
    tameable  boolean NOT NULL
);
CREATE TABLE IF NOT EXISTS cm_kill_reputation (
    npc_id       bigint  NOT NULL,
    faction_id   bigint  NOT NULL,
    value        integer NOT NULL,
    max_standing integer NOT NULL
);
CREATE TABLE IF NOT EXISTS cm_trainer_spells (
    npc_id          bigint  NOT NULL,
    spell_id        bigint  NOT NULL,
    spell_name      text    NOT NULL,
    spell_rank      text,
    cost_copper     integer NOT NULL,
    req_skill_id    integer NOT NULL,
    req_skill_value integer NOT NULL,
    req_level       integer NOT NULL,
    trainer_class   text
);
CREATE TABLE IF NOT EXISTS cm_items (
    item_id         bigint PRIMARY KEY,
    item_class      integer NOT NULL,
    quality         integer NOT NULL,
    item_level      integer NOT NULL,
    inventory_type  integer NOT NULL,
    bonding         integer NOT NULL,
    sell_price      bigint  NOT NULL,
    armor           integer NOT NULL,
    strength        integer NOT NULL,
    agility         integer NOT NULL,
    stamina         integer NOT NULL,
    intellect       integer NOT NULL,
    spirit          integer NOT NULL,
    dmg_min         real    NOT NULL,
    dmg_max         real    NOT NULL,
    speed_s         real    NOT NULL,
    fire_res        integer NOT NULL,
    nature_res      integer NOT NULL,
    frost_res       integer NOT NULL,
    shadow_res      integer NOT NULL,
    arcane_res      integer NOT NULL,
    classes         text,
    races           text,
    set_id          bigint,
    req_skill_id    integer,
    req_skill_rank  integer,
    disenchantable  boolean NOT NULL,
    buy_price       bigint  NOT NULL,
    mount_spell_id  bigint,
    mount_speed     integer,
    teaches_spell   bigint
);
-- Rüstungstypen, die eine Klasse tragen darf, ab Stufe. Aus Startzaubern und Lehrern in CMaNGOS.
CREATE TABLE IF NOT EXISTS cm_class_armor (
    class      text    NOT NULL,
    armor_type text    NOT NULL,
    from_level integer NOT NULL,
    PRIMARY KEY (class, armor_type)
);
CREATE TABLE IF NOT EXISTS cm_instances (
    map_id      bigint PRIMARY KEY,
    min_level   integer NOT NULL,
    max_level   integer NOT NULL,
    max_players integer NOT NULL
);

-- Text-to-SQL sieht nur diese Views, nie die Basistabellen oder Feedback und Nutzer-IDs.
CREATE SCHEMA IF NOT EXISTS bot_read;

-- Namen ohne Apostroph-Varianten vergleichen, wie wowbot.names.name_key.
CREATE OR REPLACE FUNCTION bot_read.name_key(value text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT translate(lower(value), '''’‘`´ʼ', '') $$;
CREATE INDEX IF NOT EXISTS entities_name_en_key_trgm ON entities USING gin (bot_read.name_key(name_en) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS entities_name_de_key_trgm ON entities USING gin (bot_read.name_key(name_de) gin_trgm_ops);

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
       z.name AS zone,
       CASE (e.data->>'rank')::int WHEN 0 THEN 'normal' WHEN 1 THEN 'elite' WHEN 2 THEN 'rare_elite'
           WHEN 3 THEN 'boss' WHEN 4 THEN 'rare' END AS rank,
       -- npcFlags wie im Classic-Client. Neue Forever-NPCs haben oft keine Flags, dann NULL.
       (e.data->>'npcFlags')::int & 4 <> 0 AS is_vendor,
       (e.data->>'npcFlags')::int & 16 <> 0 AS is_trainer,
       (e.data->>'npcFlags')::int & 8 <> 0 AS is_flight_master,
       (e.data->>'npcFlags')::int & 128 <> 0 AS is_innkeeper,
       (e.data->>'npcFlags')::int & 256 <> 0 AS is_banker,
       (e.data->>'npcFlags')::int & 16384 <> 0 AS is_repair,
       (e.data->>'npcFlags')::int & 8192 <> 0 AS is_stable_master,
       (e.data->>'npcFlags')::int & 4096 <> 0 AS is_auctioneer,
       -- Erster Spawn in der Hauptzone, als Kartenkoordinate 0 bis 100.
       (e.data->'spawns'->(e.data->>'zoneID')->0->>0)::real AS map_x,
       (e.data->'spawns'->(e.data->>'zoneID')->0->>1)::real AS map_y,
       f.name_en AS family_en, f.name_de AS family_de, cn.tameable
FROM entities e
LEFT JOIN zones z ON z.id = (e.data->>'zoneID')::bigint
LEFT JOIN cm_npcs cn ON cn.npc_id = e.id
LEFT JOIN client_names f ON f.kind = 'family' AND f.id = cn.family_id
WHERE e.kind = 'npc';

-- required_level: der grössere Wert aus Questie und Client, CMaNGOS hat bei allen Stichproben denselben
-- wie Questie. quest_required_level: niedrigste Mindeststufe der Quests mit dem Item als Belohnung.
CREATE OR REPLACE VIEW bot_read.items AS
SELECT e.id, e.name_en, e.name_de,
       (e.data->>'itemLevel')::int AS item_level,
       greatest((e.data->>'requiredLevel')::int, ci.required_level) AS required_level,
       (e.data->>'startQuest')::bigint AS starts_quest_id,
       CASE WHEN (e.data->>'class')::int = 2 THEN CASE (e.data->>'subClass')::int
           WHEN 0 THEN 'axe_1h' WHEN 1 THEN 'axe_2h' WHEN 2 THEN 'bow' WHEN 3 THEN 'gun'
           WHEN 4 THEN 'mace_1h' WHEN 5 THEN 'mace_2h' WHEN 6 THEN 'polearm'
           WHEN 7 THEN 'sword_1h' WHEN 8 THEN 'sword_2h' WHEN 10 THEN 'staff'
           WHEN 13 THEN 'fist' WHEN 15 THEN 'dagger' WHEN 16 THEN 'thrown'
           WHEN 18 THEN 'crossbow' WHEN 19 THEN 'wand' WHEN 20 THEN 'fishing_pole'
       END END AS weapon_type,
       CASE WHEN (e.data->>'class')::int = 4 THEN CASE (e.data->>'subClass')::int
           WHEN 1 THEN 'cloth' WHEN 2 THEN 'leather' WHEN 3 THEN 'mail' WHEN 4 THEN 'plate'
           WHEN 6 THEN 'shield'
       END END AS armor_type,
       CASE coalesce(ci.inventory_type, cm.inventory_type) WHEN 1 THEN 'head' WHEN 2 THEN 'neck' WHEN 3 THEN 'shoulder'
           WHEN 4 THEN 'shirt' WHEN 5 THEN 'chest' WHEN 20 THEN 'chest' WHEN 6 THEN 'waist'
           WHEN 7 THEN 'legs' WHEN 8 THEN 'feet' WHEN 9 THEN 'wrist' WHEN 10 THEN 'hands'
           WHEN 11 THEN 'finger' WHEN 12 THEN 'trinket' WHEN 13 THEN 'one_hand' WHEN 14 THEN 'shield'
           WHEN 15 THEN 'ranged' WHEN 16 THEN 'back' WHEN 17 THEN 'two_hand' WHEN 18 THEN 'bag'
           WHEN 19 THEN 'tabard' WHEN 21 THEN 'main_hand' WHEN 22 THEN 'off_hand'
           WHEN 23 THEN 'held_in_off_hand' WHEN 24 THEN 'ammo' WHEN 25 THEN 'thrown'
           WHEN 26 THEN 'ranged' WHEN 28 THEN 'relic'
       END AS slot,
       CASE coalesce(ci.quality, cm.quality) WHEN 0 THEN 'poor' WHEN 1 THEN 'common' WHEN 2 THEN 'uncommon'
           WHEN 3 THEN 'rare' WHEN 4 THEN 'epic' WHEN 5 THEN 'legendary' WHEN 6 THEN 'artifact'
       END AS quality,
       CASE coalesce(ci.bonding, cm.bonding) WHEN 0 THEN 'none' WHEN 1 THEN 'on_pickup' WHEN 2 THEN 'on_equip'
           WHEN 3 THEN 'on_use' WHEN 4 THEN 'quest'
       END AS bonding,
       coalesce(ci.sell_price, cm.sell_price) AS sell_price_copper,
       qr.required_level AS quest_required_level
FROM entities e
LEFT JOIN client_items ci ON ci.id = e.id
-- Der Client kennt nicht alle Classic-Items, CMaNGOS füllt die Lücken.
LEFT JOIN cm_items cm ON cm.item_id = e.id
LEFT JOIN (
    SELECT reward::bigint AS item_id, min((q.data->>'requiredLevel')::int) AS required_level
    FROM entities q, jsonb_array_elements_text(coalesce(q.facts->'reward_items', '[]')) AS reward
    WHERE q.kind = 'quest'
    GROUP BY 1
) qr ON qr.item_id = e.id
WHERE e.kind = 'item';

CREATE OR REPLACE VIEW bot_read.objects AS
SELECT e.id, e.name_en, e.name_de, z.name AS zone
FROM entities e
LEFT JOIN zones z ON z.id = (e.data->>'zoneID')::bigint
WHERE e.kind = 'object';

-- Spawnpunkte pro Objekt und Zone aus Questie. Mögliche Orte, nicht gleichzeitig aktive Vorkommen.
CREATE OR REPLACE VIEW bot_read.object_spawns AS
SELECT e.id AS object_id, e.name_en, e.name_de, z.name AS zone, jsonb_array_length(s.value) AS spawn_points
FROM entities e
CROSS JOIN LATERAL jsonb_each(
    CASE WHEN jsonb_typeof(e.data->'spawns') = 'object' THEN e.data->'spawns' ELSE '{}' END) AS s
JOIN zones z ON z.id = s.key::bigint
WHERE e.kind = 'object' AND jsonb_typeof(s.value) = 'array';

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

CREATE OR REPLACE VIEW bot_read.item_vendors AS
SELECT e.id AS item_id, npc::bigint AS npc_id
FROM entities e, jsonb_array_elements_text(
    CASE WHEN jsonb_typeof(e.data->'vendors') = 'array' THEN e.data->'vendors' ELSE '[]' END
) AS npc
WHERE e.kind = 'item';

-- Itemnamen aus QuestieDB, sonst aus dem Client. Basis für die folgenden Views.
CREATE OR REPLACE VIEW item_names AS
SELECT coalesce(e.id, ci.id) AS id, coalesce(e.name_en, ci.name_en) AS name_en,
       coalesce(e.name_de, ci.name_de) AS name_de
FROM (SELECT id, name_en, name_de FROM entities WHERE kind = 'item') e
FULL JOIN client_items ci ON ci.id = e.id;

CREATE OR REPLACE VIEW bot_read.npc_kill_reputation AS
SELECT r.npc_id, n.name_en AS npc_name_en, n.name_de AS npc_name_de, n.zone,
       f.name_en AS faction_en, f.name_de AS faction_de, r.value AS reputation_per_kill,
       (ARRAY['hated', 'hostile', 'unfriendly', 'neutral', 'friendly', 'honored', 'revered', 'exalted'])
           [r.max_standing + 1] AS up_to_standing
FROM cm_kill_reputation r
JOIN bot_read.npcs n ON n.id = r.npc_id
LEFT JOIN client_names f ON f.kind = 'faction' AND f.id = r.faction_id;

CREATE OR REPLACE VIEW bot_read.trainer_spells AS
SELECT t.npc_id, n.name_en AS npc_name_en, n.name_de AS npc_name_de, n.zone, n.map_x, n.map_y,
       t.spell_id, t.spell_name AS spell_name_en, s.name_de AS spell_name_de, t.spell_rank,
       t.cost_copper, k.name_en AS profession_en, k.name_de AS profession_de,
       t.req_skill_value AS required_skill, t.req_level AS required_level, t.trainer_class
FROM cm_trainer_spells t
JOIN bot_read.npcs n ON n.id = t.npc_id
LEFT JOIN client_names s ON s.kind = 'spell' AND s.id = t.spell_id
LEFT JOIN client_names k ON k.kind = 'skill' AND k.id = t.req_skill_id AND t.req_skill_id > 0;

CREATE OR REPLACE VIEW bot_read.item_stats AS
SELECT c.item_id, i.name_en, i.name_de, c.armor, c.strength, c.agility, c.stamina, c.intellect,
       c.spirit, c.dmg_min, c.dmg_max, c.speed_s,
       CASE WHEN c.speed_s > 0 THEN round(((c.dmg_min + c.dmg_max) / 2 / c.speed_s)::numeric, 1) END AS dps,
       c.fire_res, c.nature_res, c.frost_res, c.shadow_res, c.arcane_res,
       c.classes AS only_for_classes, c.races AS only_for_races,
       st.name_en AS set_name_en, st.name_de AS set_name_de,
       k.name_en AS required_skill_en, k.name_de AS required_skill_de, c.req_skill_rank AS required_skill_rank,
       c.disenchantable,
       c.buy_price AS buy_price_copper
FROM cm_items c
JOIN item_names i ON i.id = c.item_id
LEFT JOIN client_names st ON st.kind = 'item_set' AND st.id = c.set_id
LEFT JOIN client_names k ON k.kind = 'skill' AND k.id = c.req_skill_id;

CREATE OR REPLACE VIEW bot_read.recipes AS
SELECT r.spell_id, s.name_en AS recipe_name_en, s.name_de AS recipe_name_de,
       k.name_en AS profession_en, k.name_de AS profession_de,
       -- Der Client kennt nur gelb und grau, den Mindestwert liefern Lehrer und Rezept-Items aus CMaNGOS.
       coalesce((SELECT max(t.req_skill_value) FROM cm_trainer_spells t WHERE t.spell_id = r.spell_id),
                ri.req_skill_rank) AS required_skill,
       r.skill_yellow, r.skill_grey,
       r.creates_item AS creates_item_id, ci.name_en AS creates_name_en, ci.name_de AS creates_name_de,
       r.creates_count, ri.item_id AS recipe_item_id, rn.name_en AS recipe_item_name_en,
       rn.name_de AS recipe_item_name_de
FROM client_recipes r
LEFT JOIN client_names s ON s.kind = 'spell' AND s.id = r.spell_id
LEFT JOIN client_names k ON k.kind = 'skill' AND k.id = r.skill_id
LEFT JOIN item_names ci ON ci.id = r.creates_item
LEFT JOIN cm_items ri ON ri.teaches_spell = r.spell_id
LEFT JOIN item_names rn ON rn.id = ri.item_id;

CREATE OR REPLACE VIEW bot_read.recipe_reagents AS
SELECT g.spell_id, s.name_en AS recipe_name_en, s.name_de AS recipe_name_de,
       g.item_id AS reagent_item_id, i.name_en AS reagent_name_en, i.name_de AS reagent_name_de, g.count
FROM client_recipe_reagents g
LEFT JOIN client_names s ON s.kind = 'spell' AND s.id = g.spell_id
LEFT JOIN item_names i ON i.id = g.item_id;

CREATE OR REPLACE VIEW bot_read.mounts AS
SELECT m.spell_id, m.name_en, m.name_de, m.source_en, m.source_de, c.item_id,
       i.name_en AS item_name_en, i.name_de AS item_name_de, c.mount_speed AS speed_percent,
       c.req_skill_rank AS required_riding, c.buy_price AS buy_price_copper, c.races AS only_for_races
FROM client_mounts m
-- Nur Items mit Reitvoraussetzung, sonst kommen alte GM- und Testitems mit.
LEFT JOIN cm_items c ON c.mount_spell_id = m.spell_id AND c.req_skill_id = 762
LEFT JOIN item_names i ON i.id = c.item_id;

CREATE OR REPLACE VIEW bot_read.instances AS
SELECT n.name_en, n.name_de, i.min_level, nullif(i.max_level, 0) AS max_level,
       coalesce(m.max_players, i.max_players) AS max_players,
       m.is_raid
FROM cm_instances i
LEFT JOIN client_names n ON n.kind = 'map' AND n.id = i.map_id
JOIN client_maps m ON m.id = i.map_id
WHERE i.min_level > 0;

CREATE OR REPLACE VIEW bot_read.class_armor AS
SELECT class, armor_type, from_level FROM cm_class_armor;

-- Questie teilt manche Instanzen in eigene Zonen ohne Gegenstück im Client, etwa Blackrock Depths
-- Shadowforge City mit allen Bossen. Sie gehören zur Zone, deren Namen sie fortsetzen.
CREATE OR REPLACE VIEW bot_read.zone_family AS
SELECT z.name AS zone, z.name AS member FROM zones z
UNION ALL
SELECT p.name, c.name
FROM zones p
JOIN zones c ON starts_with(c.name, p.name || ' ')
WHERE EXISTS (SELECT FROM areas a WHERE a.id = p.id) AND NOT EXISTS (SELECT FROM areas a WHERE a.id = c.id);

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
    source_kind text NOT NULL CHECK (source_kind IN ('npc', 'object', 'container', 'pickpocket', 'skinning', 'disenchant', 'fishing')),
    source_id   bigint NOT NULL,
    source_name text NOT NULL,
    chance      real NOT NULL,
    quest_only  boolean NOT NULL,
    conditional boolean NOT NULL,
    min_count   integer NOT NULL,
    max_count   integer NOT NULL
);
-- Bestehende Datenbanken bekommen die neuen Quellenarten nachgereicht.
ALTER TABLE drop_chances DROP CONSTRAINT IF EXISTS drop_chances_source_kind_check;
ALTER TABLE drop_chances ADD CONSTRAINT drop_chances_source_kind_check CHECK (source_kind IN ('npc', 'object', 'container', 'pickpocket', 'skinning', 'disenchant', 'fishing'));
CREATE INDEX IF NOT EXISTS drop_chances_item ON drop_chances (item_id);
CREATE INDEX IF NOT EXISTS drop_chances_item_name_trgm ON drop_chances USING gin (item_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS drop_chances_source_name_trgm ON drop_chances USING gin (source_name gin_trgm_ops);

-- Deutsche Namen kommen aus dem Forever-Client und QuestieDB, CMaNGOS kennt nur Englisch.
CREATE OR REPLACE VIEW bot_read.drop_chances AS
SELECT d.item_id, d.item_name AS item_name_en, ci.name_de AS item_name_de,
       d.source_kind, d.source_id, d.source_name AS source_name_en, coalesce(e.name_de, a.name_de) AS source_name_de,
       d.chance AS chance_percent, d.quest_only, d.conditional, d.min_count, d.max_count
FROM drop_chances d
LEFT JOIN item_names ci ON ci.id = d.item_id
LEFT JOIN entities e ON e.id = d.source_id AND d.source_kind <> 'fishing'
 AND e.kind = CASE d.source_kind WHEN 'object' THEN 'object' WHEN 'container' THEN 'item'
                                 WHEN 'disenchant' THEN 'item' ELSE 'npc' END
-- Angelgründe sind Zonen oder Teilgebiete, keine Entitäten.
LEFT JOIN areas a ON a.id = d.source_id AND d.source_kind = 'fishing';
GRANT SELECT ON bot_read.drop_chances TO wowbot_reader;

-- Jede Agent-Ausführung: Fragen, Verwalter-Aufträge und Hintergrundaufgaben, mit Auftraggeber und Kosten.
CREATE TABLE IF NOT EXISTS agent_runs (
    id            bigserial PRIMARY KEY,
    kind          text NOT NULL CHECK (kind IN ('question', 'steward', 'system')),
    requested_by  bigint,
    approved_by   bigint,
    status        text NOT NULL CHECK (status IN ('proposed', 'approved', 'rejected', 'expired', 'executed', 'failed', 'undone',
                                                  'over_budget')),
    action        jsonb NOT NULL DEFAULT '{}',
    result        text,
    input_tokens  integer NOT NULL DEFAULT 0,
    output_tokens integer NOT NULL DEFAULT 0,
    cost_usd      numeric(12, 6) NOT NULL DEFAULT 0,
    -- Fehlversuche beim LLM-Aufruf, auch wenn ein späterer Versuch klappte.
    errors        jsonb NOT NULL DEFAULT '[]',
    created_at    timestamptz NOT NULL DEFAULT now(),
    decided_at    timestamptz,
    executed_at   timestamptz,
    undone_at     timestamptz
);
CREATE INDEX IF NOT EXISTS agent_runs_budget ON agent_runs (requested_by, created_at);
CREATE INDEX IF NOT EXISTS agent_runs_open ON agent_runs (created_at) WHERE status = 'proposed';
ALTER TABLE answers ADD COLUMN IF NOT EXISTS run_id bigint REFERENCES agent_runs (id);
-- Graph-Ergebnis der Antwort für Nachfragen, siehe kg_queries.stored_result.
ALTER TABLE answers ADD COLUMN IF NOT EXISTS graph_result jsonb;
-- Route, Graph-Muster und SQL mit Zeilenzahl pro Frage (graph.run_trace), ohne Discord-IDs.
ALTER TABLE agent_runs ADD COLUMN IF NOT EXISTS trace jsonb;
-- Budget-Absagen als eigener Status statt rejected, das bleibt dem Admin. Alte Absagen ziehen mit um.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_constraint WHERE conrelid = 'agent_runs'::regclass
                   AND conname = 'agent_runs_status_check' AND pg_get_constraintdef(oid) LIKE '%over_budget%') THEN
        ALTER TABLE agent_runs DROP CONSTRAINT IF EXISTS agent_runs_status_check;
        ALTER TABLE agent_runs ADD CONSTRAINT agent_runs_status_check CHECK (status IN (
            'proposed', 'approved', 'rejected', 'expired', 'executed', 'failed', 'undone', 'over_budget'));
        UPDATE agent_runs SET status = 'over_budget' WHERE kind = 'question' AND status = 'rejected';
    END IF;
END
$$;

-- Wissensgraph (kg.py, ingest/graph.py). IDs aus den Spiel-IDs, etwa npc:10200, Herkunft pro Zeile.
CREATE TABLE IF NOT EXISTS kg_nodes (
    id         text PRIMARY KEY,
    type       text NOT NULL,
    name_en    text NOT NULL,
    name_de    text,
    props      jsonb NOT NULL DEFAULT '{}',
    source     text NOT NULL,
    source_ref text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    trust      text NOT NULL
);
CREATE INDEX IF NOT EXISTS kg_nodes_type ON kg_nodes (type);
CREATE INDEX IF NOT EXISTS kg_nodes_name_en_key_trgm ON kg_nodes USING gin (bot_read.name_key(name_en) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS kg_nodes_name_de_key_trgm ON kg_nodes USING gin (bot_read.name_key(name_de) gin_trgm_ops);

-- Dieselbe Kante aus zwei Quellen bleibt zweimal erhalten, die nachrangige wird nicht überschrieben.
-- Der Primärschlüssel dient zugleich als Index für (src, rel).
CREATE TABLE IF NOT EXISTS kg_edges (
    src        text NOT NULL,
    rel        text NOT NULL,
    dst        text NOT NULL,
    props      jsonb NOT NULL DEFAULT '{}',
    source     text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    trust      text NOT NULL,
    PRIMARY KEY (src, rel, dst, source)
);
CREATE INDEX IF NOT EXISTS kg_edges_dst ON kg_edges (dst, rel);

-- Kanten, die der Ingest nicht schreiben konnte, etwa weil ein Endpunkt fehlt. Grundlage für den Abgleich.
CREATE TABLE IF NOT EXISTS kg_skipped (
    src        text NOT NULL,
    rel        text NOT NULL,
    dst        text NOT NULL,
    source     text NOT NULL,
    reason     text NOT NULL CHECK (reason IN ('missing_node', 'nameless_node')),
    missing    text[] NOT NULL,
    ingest_run timestamptz NOT NULL,
    PRIMARY KEY (src, rel, dst, source)
);

-- Prüfwerte getrennt, damit bestehende Tabellen neue Werte bekommen. Ein Test hält sie gleich mit kg.py.
ALTER TABLE kg_nodes DROP CONSTRAINT IF EXISTS kg_nodes_type_check;
ALTER TABLE kg_nodes ADD CONSTRAINT kg_nodes_type_check CHECK (type IN ('npc', 'quest', 'item', 'object', 'zone', 'family', 'spell', 'fact'));
ALTER TABLE kg_nodes DROP CONSTRAINT IF EXISTS kg_nodes_source_check;
ALTER TABLE kg_nodes ADD CONSTRAINT kg_nodes_source_check CHECK (source IN ('confirmed', 'client', 'questie', 'cmangos', 'wiki', 'derived'));
ALTER TABLE kg_nodes DROP CONSTRAINT IF EXISTS kg_nodes_trust_check;
ALTER TABLE kg_nodes ADD CONSTRAINT kg_nodes_trust_check CHECK (trust IN ('confirmed', 'game_data', 'wiki', 'derived'));
ALTER TABLE kg_edges DROP CONSTRAINT IF EXISTS kg_edges_rel_check;
ALTER TABLE kg_edges ADD CONSTRAINT kg_edges_rel_check CHECK (rel IN ('starts_quest', 'ends_quest', 'requires_quest', 'next_quest',
    'objective_of', 'rewards_item', 'drops', 'sold_by', 'reagent_of', 'creates', 'teaches', 'spawns_in',
    'part_of_zone', 'pet_family', 'describes'));
ALTER TABLE kg_edges DROP CONSTRAINT IF EXISTS kg_edges_source_check;
ALTER TABLE kg_edges ADD CONSTRAINT kg_edges_source_check CHECK (source IN ('confirmed', 'client', 'questie', 'cmangos', 'wiki', 'derived'));
-- nameless_node: Ziel steht in QuestieDB nur ohne Namen, missing_node: Ziel fehlt ganz.
ALTER TABLE kg_skipped DROP CONSTRAINT IF EXISTS kg_skipped_reason_check;
ALTER TABLE kg_skipped ADD CONSTRAINT kg_skipped_reason_check CHECK (reason IN ('missing_node', 'nameless_node'));
ALTER TABLE kg_edges DROP CONSTRAINT IF EXISTS kg_edges_trust_check;
ALTER TABLE kg_edges ADD CONSTRAINT kg_edges_trust_check CHECK (trust IN ('confirmed', 'game_data', 'wiki', 'derived'));
ALTER TABLE kg_skipped DROP CONSTRAINT IF EXISTS kg_skipped_source_check;
ALTER TABLE kg_skipped ADD CONSTRAINT kg_skipped_source_check CHECK (source IN ('confirmed', 'client', 'questie', 'cmangos', 'wiki', 'derived'));

-- Version der Quelle pro Zeile, etwa Commit-Hash. Leer, wenn die Quelle keine liefert.
ALTER TABLE kg_nodes ADD COLUMN IF NOT EXISTS source_version text;
ALTER TABLE kg_edges ADD COLUMN IF NOT EXISTS source_version text;

-- Optionaler Bezug auf einen Knoten, etwa npc:10200. Nur Fakten mit Bezug werden Kanten im Graphen.
ALTER TABLE confirmed_facts ADD COLUMN IF NOT EXISTS entity_id text;

-- Lesezugriff auf den Graphen für Bot und MCP-Server über die Leserolle. Text-to-SQL sieht sie nicht.
CREATE OR REPLACE VIEW bot_read.kg_nodes AS
SELECT id, type, name_en, name_de, props, source, source_ref, updated_at, trust, source_version FROM kg_nodes;
CREATE OR REPLACE VIEW bot_read.kg_edges AS
SELECT src, rel, dst, props, source, updated_at, trust, source_version FROM kg_edges;
GRANT SELECT ON bot_read.kg_nodes, bot_read.kg_edges TO wowbot_reader;

-- Graph-Updates (ADR-032)
-- Ein Lauf pro eingespieltem Graph-Dump: geprüft in Schattentabellen, angewendet erst nach Freigabe durch einen Admin.
CREATE TABLE IF NOT EXISTS ingest_runs (
    id              bigserial PRIMARY KEY,
    status          text NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'held', 'approved', 'applied', 'rejected', 'rolled_back', 'failed')),
    started_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    dump            text,
    -- Quellversionen aus dem Manifest des Dumps, vorher aus dem zuletzt angewendeten Lauf.
    versions_before jsonb NOT NULL DEFAULT '{}',
    versions_after  jsonb NOT NULL DEFAULT '{}',
    -- Zeilen und Differenzen pro Tabelle, Ergebnis der Goldset-Prüfung.
    counts          jsonb NOT NULL DEFAULT '{}',
    goldset         jsonb,
    cost_usd        numeric(12, 6) NOT NULL DEFAULT 0,
    -- Discord-ID des Admins, bleibt intern.
    decided_by      bigint,
    decided_at      timestamptz,
    detail          text
);
-- Discord-ID des Admins, der einen angewendeten Lauf zurückgenommen hat.
ALTER TABLE ingest_runs ADD COLUMN IF NOT EXISTS rolled_back_by bigint;
-- Zeitpunkt des Berichts in Discord, offene Läufe ohne Bericht meldet der Bot.
ALTER TABLE ingest_runs ADD COLUMN IF NOT EXISTS reported_at timestamptz;
-- Sperre gegen parallele Läufe: höchstens ein offener Lauf.
CREATE UNIQUE INDEX IF NOT EXISTS ingest_runs_one_open ON ingest_runs ((true))
    WHERE status IN ('running', 'held', 'approved');

CREATE OR REPLACE FUNCTION ingest_runs_check_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'running' THEN
            RAISE EXCEPTION 'Ein Lauf beginnt mit running, nicht mit %', NEW.status;
        END IF;
    ELSIF NEW.status IS DISTINCT FROM OLD.status AND (OLD.status, NEW.status) NOT IN (
            ('running', 'held'), ('running', 'failed'), ('held', 'approved'), ('held', 'rejected'),
            ('approved', 'applied'), ('approved', 'failed'), ('applied', 'rolled_back')) THEN
        RAISE EXCEPTION 'Statuswechsel % -> % nicht erlaubt', OLD.status, NEW.status;
    END IF;
    RETURN NEW;
END
$$;
CREATE OR REPLACE TRIGGER ingest_runs_status BEFORE INSERT OR UPDATE OF status ON ingest_runs
    FOR EACH ROW EXECUTE FUNCTION ingest_runs_check_status();

-- Anzeigename des bestätigenden Admins, wird als owner in den Faktknoten übernommen.
ALTER TABLE confirmed_facts ADD COLUMN IF NOT EXISTS author_name text;

-- Quellversionen der lokalen Ingests, eine Zeile pro Quelle. wago.tools ohne Versionen: Hash der CSVs.
CREATE TABLE IF NOT EXISTS source_versions (
    source     text PRIMARY KEY,
    version    text NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    detail     jsonb NOT NULL DEFAULT '{}'
);

-- Manifest neben jedem Dump (db_dump.sh), der Server übernimmt daraus versions_after.
CREATE OR REPLACE FUNCTION dump_manifest(dump text, sha256 text) RETURNS jsonb LANGUAGE sql STABLE AS $$
    SELECT jsonb_build_object(
        'dump', dump, 'sha256', sha256, 'created_at', now(),
        'sources', coalesce((SELECT jsonb_object_agg(source, jsonb_build_object(
            'version', version, 'fetched_at', fetched_at, 'detail', detail)) FROM source_versions), '{}'::jsonb))
$$;

-- Drift: bestätigte Fakten gegen die neuen Daten eines Laufs. Offen bis ein Admin behält oder zurücknimmt.
CREATE TABLE IF NOT EXISTS kg_drift (
    id         bigserial PRIMARY KEY,
    run_id     bigint NOT NULL REFERENCES ingest_runs (id),
    fact_id    bigint NOT NULL REFERENCES confirmed_facts (id),
    entity_id  text NOT NULL,
    kind       text NOT NULL CHECK (kind IN ('changed', 'missing', 'unchanged')),
    detail     jsonb NOT NULL DEFAULT '{}',
    decision   text CHECK (decision IN ('keep', 'withdraw')),
    decided_by bigint,
    decided_at timestamptz,
    UNIQUE (run_id, fact_id)
);
CREATE INDEX IF NOT EXISTS kg_drift_open ON kg_drift (fact_id) WHERE decision IS NULL AND kind <> 'unchanged';
