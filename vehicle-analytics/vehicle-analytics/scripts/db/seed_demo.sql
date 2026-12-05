-- OPTIONAL: fake events so you can test the dashboard without running DeepStream.
-- docker exec -i va-postgres psql -U vision -d vehicle_analytics < db/seed_demo.sql
-- Remove again:  DELETE FROM vehicle_events WHERE session_id = 'demo';
INSERT INTO vehicle_events (session_id, vehicle_id, vehicle_type, color, direction, confidence, frame_number, stream_id, ts)
SELECT 'demo', g, 'car',
       (ARRAY['white','black','silver','gray','red','blue','green','yellow'])[1 + floor(random()*8)::int],
       (ARRAY['in','out'])[1 + floor(random()*2)::int],
       0.5 + random()*0.5, g*30, 'traffic',
       now() - (g || ' seconds')::interval * 6
FROM generate_series(1, 150) g
ON CONFLICT DO NOTHING;
