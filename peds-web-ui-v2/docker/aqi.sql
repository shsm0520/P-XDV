CREATE DATABASE aqi;
\connect aqi
BEGIN;
CREATE TABLE owned (county varchar, year integer, dayswaqi integer, maqi integer);
CREATE TABLE shared (county varchar, year integer, gdays integer, maqi integer);
INSERT INTO owned VALUES
('Colbert',2021,274,200),('Jackson',2021,366,200),
('Jefferson',2022,348,271),('Autauga',2022,179,177);
INSERT INTO shared VALUES
('Jackson',2021,85,156),('Colbert',2022,66,200),
('Jefferson',2022,66,221),('Colbert',2021,66,168),
('Autauga',2022,122,177);
COMMIT;
