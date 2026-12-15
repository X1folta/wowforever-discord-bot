-- Zeilen der Graph- und Fraktionstabellen, von db_dump.sh graph und db_update_graph.sh ausgegeben.
SELECT 'kg_nodes' AS tabelle, count(*) AS zeilen FROM public.kg_nodes
UNION ALL SELECT 'kg_edges', count(*) FROM public.kg_edges
UNION ALL SELECT 'kg_skipped', count(*) FROM public.kg_skipped
UNION ALL SELECT 'client_faction_templates', count(*) FROM public.client_faction_templates
UNION ALL SELECT 'client_factions', count(*) FROM public.client_factions;
