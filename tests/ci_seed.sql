-- Mindestdaten für die DB-Tests in der CI, die DB ist dort leer. Lokal nicht nötig.
-- test_sql_tools_db ruft name_key und similarity auf der View npcs mit NPC 10200 auf.
INSERT INTO entities (kind, id, name_en, data, mixed_de, content_hash, source_commit)
VALUES ('npc', 10200, 'Rak''shiri', '{}', false, 'ci', 'ci')
ON CONFLICT DO NOTHING;
