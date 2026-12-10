SELECT current_database() AS database, current_setting('server_version') AS postgres_version, current_setting('transaction_read_only') AS read_only;

SELECT s.created_at, m.city, m.country, s.category, s.source, s.outcome
FROM venue_search_history s
JOIN pilot_markets m ON m.id=s.market
ORDER BY s.created_at DESC, s.id DESC
LIMIT 20;
