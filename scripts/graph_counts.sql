-- Zeilen der Tabellen im Graph-Dump, von db_dump.sh graph ausgegeben.
SELECT 'kg_nodes' AS tabelle, count(*) AS zeilen FROM public.kg_nodes
UNION ALL SELECT 'kg_edges', count(*) FROM public.kg_edges
UNION ALL SELECT 'kg_skipped', count(*) FROM public.kg_skipped
UNION ALL SELECT 'client_faction_templates', count(*) FROM public.client_faction_templates
UNION ALL SELECT 'client_factions', count(*) FROM public.client_factions
UNION ALL SELECT 'client_items', count(*) FROM public.client_items
UNION ALL SELECT 'client_names', count(*) FROM public.client_names
UNION ALL SELECT 'client_recipes', count(*) FROM public.client_recipes
UNION ALL SELECT 'client_recipe_reagents', count(*) FROM public.client_recipe_reagents
UNION ALL SELECT 'client_mounts', count(*) FROM public.client_mounts
UNION ALL SELECT 'client_maps', count(*) FROM public.client_maps;
