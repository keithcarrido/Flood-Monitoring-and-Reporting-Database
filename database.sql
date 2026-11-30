-- Revised against Version 4.0 of the schema/narrative hand-off, 29 October 2026.
-- CHECK clauses and standalone KEY/INDEX declarations have been removed.
-- PRIMARY KEY, FOREIGN KEY, UNIQUE, NOT NULL, defaults, ENUMs, data types and
-- relationship restrictions are retained. No index or enforcement workarounds.
-- Original 2025 seed INSERTs and transaction/load-count suffix are unchanged.
-- No credentials or fixture hashes have been regenerated. Demonstration-only
-- credential/security warnings below remain in force.

-- GROUP 05: FLOOD CITIZEN REPORTING AND MONITORING
-- Revised realistic synthetic dataset, January-December 2025.
-- An invented Philippine municipal setting; names, monitoring points and events
-- are synthetic and are not verified records of real people or actual floods.
-- Barangay/street names may coincide with real names, without asserting real geography.
-- No placeholder person labels, generic numbered sites or fabricated telephone numbers.
-- Mobile is NULL because no actual consented contact data is supplied.
-- Household estimates, water depths and occurrence patterns are illustrative.
-- Target: MySQL 8.0.16+; strict SQL mode required; CHECK clauses intentionally omitted.
-- Normalized fifteen-table schema: the six original tables plus barangay, roadloc,
-- resloc and the six category-guidance lookup tables (roletype, loctype,
-- statustype, reviewtype, trendtype, passtype; see NORMALIZATION CHANGES).
-- This is a replacement creation script, NOT an in-place migration.
-- Fresh load only. Existing tables cause errors. Stop on errors; do not use --force.
-- No destructive DROP commands; no explicit character-set declarations.
-- DDL is not transactional; seed INSERTs are one transaction.
-- DEMONSTRATION-ONLY credential: Ulan-Bantay!2025 (all fixture accounts).
-- Hash format: pbkdf2_sha256$600000$base64(16-byte salt)$base64(32-byte key).
-- Application must support this format or replace with framework-generated hashes.
-- Salts are deterministic for reproducibility. Neither credentials nor fixture salts
-- are suitable for deployment. Names are synthetic, even when plausible.

CREATE DATABASE IF NOT EXISTS G05_floodmon;
USE G05_floodmon;
-- NORMALIZATION CHANGES (3NF/BCNF and case-requested shared explanations):
-- roletype, loctype, statustype, reviewtype, trendtype and passtype hold each
-- permitted category label with one shared meaning (eliminating scattered ENUMs).
-- barangay removes the brgycode -> brgyname transitive dependency from location
-- and carries revno for optimistic concurrency on barangay name corrections.
-- roadloc / resloc hold the Road-only and Residential-only details of a location,
-- so location no longer carries inapplicable NULL columns.
CREATE TABLE roletype (
role VARCHAR(10) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE loctype (
loctype VARCHAR(12) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE statustype (
status VARCHAR(10) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE reviewtype (
review VARCHAR(10) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE trendtype (
trend VARCHAR(10) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE passtype (
passable VARCHAR(12) PRIMARY KEY,
meaning VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
CREATE TABLE barangay (
brgycode VARCHAR(8) PRIMARY KEY,
brgyname VARCHAR(80) NOT NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1
) ENGINE=InnoDB;
CREATE TABLE account (
acctno VARCHAR(8) PRIMARY KEY,
username VARCHAR(40) NOT NULL UNIQUE,
passhash VARCHAR(255) NOT NULL,
fullname VARCHAR(100) NOT NULL,
mobile VARCHAR(24) NULL,
regat DATETIME NOT NULL,
role VARCHAR(10) NOT NULL DEFAULT 'Citizen',
active TINYINT UNSIGNED NOT NULL DEFAULT 1,
revno INT UNSIGNED NOT NULL DEFAULT 1,
FOREIGN KEY(role) REFERENCES roletype(role) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE location (
locno VARCHAR(8) PRIMARY KEY,
locname VARCHAR(100) NOT NULL,
brgycode VARCHAR(8) NOT NULL,
landmark VARCHAR(180) NOT NULL,
loctype VARCHAR(12) NOT NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1,
FOREIGN KEY(brgycode) REFERENCES barangay(brgycode) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(loctype) REFERENCES loctype(loctype) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE roadloc (
locno VARCHAR(8) PRIMARY KEY,
roadname VARCHAR(100) NOT NULL,
lanes SMALLINT UNSIGNED NOT NULL,
FOREIGN KEY(locno) REFERENCES location(locno) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE resloc (
locno VARCHAR(8) PRIMARY KEY,
sitename VARCHAR(100) NOT NULL,
hhest INT UNSIGNED NOT NULL,
FOREIGN KEY(locno) REFERENCES location(locno) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE incident (
incno VARCHAR(8) PRIMARY KEY,
locno VARCHAR(8) NOT NULL,
openedat DATETIME NOT NULL,
openedby VARCHAR(8) NOT NULL,
summary VARCHAR(255) NOT NULL,
status VARCHAR(10) NOT NULL DEFAULT 'Open',
closedat DATETIME NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1,
FOREIGN KEY(locno) REFERENCES location(locno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(openedby) REFERENCES account(acctno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(status) REFERENCES statustype(status) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE report (
reportno VARCHAR(8) PRIMARY KEY,
acctno VARCHAR(8) NOT NULL,
locno VARCHAR(8) NOT NULL,
obsat DATETIME NOT NULL,
sentat DATETIME NOT NULL,
spotdesc VARCHAR(180) NOT NULL,
details TEXT NOT NULL,
depthcm DECIMAL(7,2) NULL,
review VARCHAR(10) NOT NULL DEFAULT 'Pending',
reviewby VARCHAR(8) NULL,
reviewat DATETIME NULL,
reviewnt VARCHAR(255) NULL,
incno VARCHAR(8) NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1,
FOREIGN KEY(acctno) REFERENCES account(acctno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(locno) REFERENCES location(locno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(review) REFERENCES reviewtype(review) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(reviewby) REFERENCES account(acctno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(incno) REFERENCES incident(incno) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE monitor (
incno VARCHAR(8) NOT NULL,
monseq SMALLINT UNSIGNED NOT NULL,
obsat DATETIME NOT NULL,
savedat DATETIME NOT NULL,
staffno VARCHAR(8) NOT NULL,
trend VARCHAR(10) NOT NULL,
depthcm DECIMAL(7,2) NULL,
notes TEXT NOT NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1,
PRIMARY KEY(incno,monseq),
FOREIGN KEY(incno) REFERENCES incident(incno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(staffno) REFERENCES account(acctno) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(trend) REFERENCES trendtype(trend) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE roadcheck (
incno VARCHAR(8) NOT NULL,
monseq SMALLINT UNSIGNED NOT NULL,
passable VARCHAR(12) NOT NULL,
`restrict` VARCHAR(255) NULL,
notes VARCHAR(255) NULL,
revno INT UNSIGNED NOT NULL DEFAULT 1,
PRIMARY KEY(incno,monseq),
FOREIGN KEY(incno,monseq) REFERENCES monitor(incno,monseq) ON DELETE RESTRICT ON UPDATE RESTRICT,
FOREIGN KEY(passable) REFERENCES passtype(passable) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;

-- Application rules: enforce role/active eligibility and registration chronology;
-- staff-only review, opening, closing and monitoring; accepted link/location match;
-- atomic review/link corrections; one open incident per location under a location
-- lock; no reopening; closure after observations; Road-only passability records;
-- consistent current barangay descriptions; no future actual observations;
-- safe sequence allocation, revision-checked saves, protected identifiers/history,
-- and authorized confirmed corrections/deletions. These are not all enforced by DDL.
-- Review/status fields retain current disposition, not full historical audit trails.
-- Keep GUI/CLI validation authoritative at save time. Unknown depth remains NULL.
-- Default 2025 report generation script remains compatible, with these sample
-- literal substitutions: B01 -> BG01; I011 -> I0001; Account 01 -> Santos.

-- ADDITIONAL APPLICATION VALIDATION AFTER REMOVING CHECK CLAUSES:
-- active must be 0 or 1; each revno must be >= 1; required text is meaningful.
-- Each Road location has exactly one roadloc row (positive lanes) and no resloc row.
-- Each Residential location has exactly one resloc row and no roadloc row.
-- Open incidents have closedat NULL; Closed incidents require closedat>=openedat.
-- Reports require obsat<=sentat; known report/monitor depthcm must be >= 0.
-- Pending reports have reviewby/reviewat/reviewnt/incno NULL.
-- Accepted reports require reviewer, reviewat>=sentat, and incident link.
-- Rejected reports require reviewer, reviewat>=sentat, nonblank reason and no link.
-- Monitor monseq>0 and savedat>=obsat. Restricted road checks require a nonblank
-- restriction explanation. Preserve all existing cross-record rules below/above.
-- Validate at save time, including coupled corrections and concurrent operations.
-- Retained PK/FK/ENUM/NOT NULL/type rules do not enforce all conditions listed.

START TRANSACTION;

-- roletype: 3 records
INSERT INTO `roletype` (`role`, `meaning`) VALUES
('Citizen', 'May send citizen flood reports.'),
('Staff', 'May review reports, open/close incidents and record monitoring.'),
('Both', 'May do everything a Citizen and a Staff account can do.');

-- loctype: 2 records
INSERT INTO `loctype` (`loctype`, `meaning`) VALUES
('Road', 'A roadway point. Needs a road name and lane count; can receive road-passability assessments.'),
('Residential', 'A residential cluster or sitio. Needs a site name and household estimate; never receives road assessments.');

-- statustype: 2 records
INSERT INTO `statustype` (`status`, `meaning`) VALUES
('Open', 'The flooding occurrence is still being managed.'),
('Closed', 'The occurrence has ended. It is kept as history and is never reopened.');

-- reviewtype: 3 records
INSERT INTO `reviewtype` (`review`, `meaning`) VALUES
('Pending', 'Not yet reviewed by staff.'),
('Accepted', 'Reviewed and linked to exactly one incident at the same point.'),
('Rejected', 'Reviewed and not linked; a reason is recorded.');

-- trendtype: 4 records
INSERT INTO `trendtype` (`trend`, `meaning`) VALUES
('Rising', 'Water level is increasing.'),
('Steady', 'Water level is unchanged.'),
('Receding', 'Water level is decreasing.'),
('Unknown', 'A direction of change could not be established.');

-- passtype: 4 records
INSERT INTO `passtype` (`passable`, `meaning`) VALUES
('Passable', 'No recorded passage restriction at that observation.'),
('Restricted', 'Passage subject to a stated limitation (an explanation is required).'),
('Impassable', 'Passage was recorded as unavailable at that observation.'),
('Unknown', 'The passage condition could not be determined at that observation.');

-- barangay: 6 records
INSERT INTO `barangay` (`brgycode`, `brgyname`, `revno`) VALUES
('BG01', 'San Isidro', 1),
('BG02', 'Santa Cruz', 1),
('BG03', 'San Roque', 1),
('BG04', 'Santo Nino', 1),
('BG05', 'Bagong Silang', 1),
('BG06', 'San Jose', 1);

-- account: 34 records
INSERT INTO `account` (`acctno`, `username`, `passhash`, `fullname`, `mobile`, `regat`, `role`, `active`, `revno`) VALUES
('AC001', 'maricelsantos1', 'pbkdf2_sha256$600000$5fa3UUTOxTYh0gqqP3mL9A==$VzFeHtgF+rl/gWk+pBCL7TwOOuriQ019ujhQ1OUvCjg=', 'Maricel Santos', NULL, '2025-01-02 08:07:00', 'Citizen', 1, 1),
('AC002', 'robertoreyes2', 'pbkdf2_sha256$600000$XuaHgIVReVk08QHUlWd+1w==$TWzh3CbwrMKmdmtzFukPUMbvAxhPwA2kzRelm7usgfU=', 'Roberto Reyes', NULL, '2025-01-02 08:14:00', 'Citizen', 1, 1),
('AC003', 'analourdescruz3', 'pbkdf2_sha256$600000$qJD8s8aqjD94RnV4Yd6eCA==$1qpXng9gr23IEvFqZpUrsmr/6PFSR7IupERA3jAi9bo=', 'Ana Lourdes Cruz', NULL, '2025-01-02 08:21:00', 'Citizen', 1, 1),
('AC004', 'joelmendoza4', 'pbkdf2_sha256$600000$q91SRGL9dS7B+fD4KMKALQ==$T1Wt1dAp8epiOOxmG/iICs+resi273aWwYkcSnRmjGo=', 'Joel Mendoza', NULL, '2025-01-02 08:28:00', 'Citizen', 1, 1),
('AC005', 'catherineramos5', 'pbkdf2_sha256$600000$BXMIEkPJ5x6RN1tT74VQiQ==$b+cvyYs1zmy7ylw2R3GHWQMO9AC0lYjLfr44Rf8NpKY=', 'Catherine Ramos', NULL, '2025-01-02 08:35:00', 'Citizen', 1, 1),
('AC006', 'ernestogarcia6', 'pbkdf2_sha256$600000$0U1IJRfo5e1UnyK6vFgo6Q==$1XgRRKvr6p/dV+LldjKh+rMqCbYND8TLK9/bVWYRqO0=', 'Ernesto Garcia', NULL, '2025-01-02 08:42:00', 'Citizen', 1, 1),
('AC007', 'lizabautista7', 'pbkdf2_sha256$600000$uPW8zDtiBFVKXU2AktByEg==$zq0vuYlQLXOAyVy7YDvVrZD54eDoH32WLUEvrlm+6UM=', 'Liza Bautista', NULL, '2025-01-02 08:49:00', 'Citizen', 1, 1),
('AC008', 'michaeltorres8', 'pbkdf2_sha256$600000$08Y8IIZRgceo8erbDAeq7A==$0xhK3eFCK/b4YnLDonfMETMQZor1tSoh/cLDaiyQMaw=', 'Michael Torres', NULL, '2025-01-02 08:56:00', 'Citizen', 1, 1),
('AC009', 'rosalindaflores9', 'pbkdf2_sha256$600000$E/JIjNklURwecbJUy1OHOA==$YTIjURjZzKJPsQOCPEEAWvO7f0bA/U9dkxiIOIBQ4ck=', 'Rosalinda Flores', NULL, '2025-01-02 09:03:00', 'Citizen', 1, 1),
('AC010', 'carloaquino10', 'pbkdf2_sha256$600000$ve3G+jm7mJJ44gH7u19oUQ==$tHH0D+pWsRuNVIEW5H3tRu/HBn16CYbjxIMbaUfwfno=', 'Carlo Aquino', NULL, '2025-01-02 09:10:00', 'Citizen', 1, 1),
('AC011', 'teresanavarro11', 'pbkdf2_sha256$600000$UE9Bc3wJY4h2UERGs3kAYQ==$ix/IygPuqMxIDkANkmAQumQFOFSQNnw1wQNH0IDEEA0=', 'Teresa Navarro', NULL, '2025-01-02 09:17:00', 'Citizen', 1, 1),
('AC012', 'ronaldcastillo12', 'pbkdf2_sha256$600000$d4TPNANju2qPIycaU8Xozg==$Gplky9A+ZxKmepG0uecacg55kBf+V0OhWgSRTgI3r/k=', 'Ronald Castillo', NULL, '2025-01-02 09:24:00', 'Citizen', 1, 1),
('AC013', 'jennifermercado13', 'pbkdf2_sha256$600000$aJtAjXuFQr5a44/cUm2XLw==$DXADKk+HK2cMxzopebNi2Yn4DXXSq2yfwq9VSWQetXY=', 'Jennifer Mercado', NULL, '2025-01-02 09:31:00', 'Citizen', 1, 1),
('AC014', 'allanvillanueva14', 'pbkdf2_sha256$600000$dSYNkprdKh8kVoITbzT1KA==$hDQct63mAJUI1YE2X2GVBDA5J7jU+nHm24JXT/hhihs=', 'Allan Villanueva', NULL, '2025-01-02 09:38:00', 'Citizen', 1, 1),
('AC015', 'mariaelenasoriano15', 'pbkdf2_sha256$600000$nu/NJJ4qOUCsJ9luHUKxjA==$gdaZBSFJp3l+zzjjhX8l4JQ9QeXXJWHlMXgVxows0tw=', 'Maria Elena Soriano', NULL, '2025-01-02 09:45:00', 'Citizen', 1, 1),
('AC016', 'dennisvaldez16', 'pbkdf2_sha256$600000$9TrJF8HrP4lOIvo5jPrQcg==$v6vxMfZZg6o5zAhf6mjJB2U8cOm+2TAyuC63Em8S3aA=', 'Dennis Valdez', NULL, '2025-01-02 09:52:00', 'Citizen', 1, 1),
('AC017', 'graceaguilar17', 'pbkdf2_sha256$600000$unbefRm3240a87ZbvCN7+g==$gluVX4+4idREhUDsiGjPN31c1AFTgaoyaUwcBcqBpng=', 'Grace Aguilar', NULL, '2025-01-02 09:59:00', 'Citizen', 1, 1),
('AC018', 'edwindomingo18', 'pbkdf2_sha256$600000$sjntSvmxHX+bJB4TyvUZUg==$lYM+d8RJTV/0ICcAgwAAHscV3EDEinLyUP6YTynF43w=', 'Edwin Domingo', NULL, '2025-01-02 10:06:00', 'Citizen', 1, 1),
('AC019', 'rowenafernandez19', 'pbkdf2_sha256$600000$zMJkPoGAHDDw3C6Q/kS/iQ==$rx0cAnBRqk24yJXXHv8ldmEISMCdjccOm7EDbAU7f3U=', 'Rowena Fernandez', NULL, '2025-01-02 10:13:00', 'Citizen', 1, 1),
('AC020', 'paolosantiago20', 'pbkdf2_sha256$600000$XVgvhdRvA/ZsXBlU75Z+yQ==$HIKUK+mPhuTG4QDukiKOpLkvKJgDq/iVqEhaaLhDwfw=', 'Paolo Santiago', NULL, '2025-01-02 10:20:00', 'Citizen', 1, 1),
('AC021', 'imeldadelacruz21', 'pbkdf2_sha256$600000$SG5a7tXe/su4VvYseyhemw==$RfJ3thxE3/+yJ46G+pScRM6Ppr6Gh6jMGIyJZ/7ONig=', 'Imelda Dela Cruz', NULL, '2025-01-02 10:27:00', 'Citizen', 1, 1),
('AC022', 'raymondperez22', 'pbkdf2_sha256$600000$waYz/MPLhQ3Y4Tz+ntmleg==$JTqn4Ok5RLlpqjF1OSea9JYa9cK3OVniI3Q1OI9zMIk=', 'Raymond Perez', NULL, '2025-01-02 10:34:00', 'Citizen', 1, 1),
('AC023', 'cristinagonzales23', 'pbkdf2_sha256$600000$6gV+ChlsFdI/yMZcwD58ng==$7zx8FXRCFQWvwUkN72wvufbQmjpJ/JBjtUf/WGsxNJ8=', 'Cristina Gonzales', NULL, '2025-01-02 10:41:00', 'Citizen', 1, 1),
('AC024', 'noelmanalo24', 'pbkdf2_sha256$600000$68+m3WEzoxTvni/mofOR8g==$xoXl15Yq4sVaucs4pXd5QjXYxAO/7B0aKeFmgX6Z9WM=', 'Noel Manalo', NULL, '2025-01-02 10:48:00', 'Citizen', 1, 1),
('AC025', 'arlenedeleon25', 'pbkdf2_sha256$600000$oMPYBT9YfLmKJ7ZNYPLaxg==$fjltgqOeIUFEnzbDamSj0kj5AcsulFmdPD3uPHrmi/o=', 'Arlene De Leon', NULL, '2025-01-02 10:55:00', 'Citizen', 1, 1),
('AC026', 'victorlim26', 'pbkdf2_sha256$600000$3n5/0WumC58/7RHpHmJQhA==$6SuedOi4SlkftYG+Mb9J41Uqs0vU4Kvh8/6CT6HlCVA=', 'Victor Lim', NULL, '2025-01-02 11:02:00', 'Citizen', 1, 1),
('AC027', 'melissatan27', 'pbkdf2_sha256$600000$gRdziA4/OQSQvgKVw34A6A==$k0uYAxBG/mBSucCEiGgRBe49iX7MmENipKg0UU30cCY=', 'Melissa Tan', NULL, '2025-01-02 11:09:00', 'Citizen', 1, 1),
('AC028', 'ricardosalazar28', 'pbkdf2_sha256$600000$9w6REIMrT0XcT2l81898YQ==$smbaYUmGJ391w86ijJCHzuSnUW9MD5d56CWM/URQdzE=', 'Ricardo Salazar', NULL, '2025-01-02 11:16:00', 'Citizen', 1, 1),
('AC029', 'joyceevangelista29', 'pbkdf2_sha256$600000$rvYIkrHLEWBuBLgEGYk4Sg==$2FX7JuDnhVoxG+yHZCYBtFEU9jHXPf+HmS+AgReOy98=', 'Joyce Evangelista', NULL, '2025-01-02 11:23:00', 'Citizen', 1, 1),
('AC030', 'benjaminfrancisco30', 'pbkdf2_sha256$600000$YBVqwbqckxY6YowbES3Nsg==$FqLQxqijs+bwZ4Sa78gwOTd5FcHnVCjBYCqh0KP63ys=', 'Benjamin Francisco', NULL, '2025-01-02 11:30:00', 'Citizen', 0, 1),
('AC031', 'patriciaalonzo31', 'pbkdf2_sha256$600000$IRz6BeocRtH3gF8YfcjCVg==$4orasTnEYnKZQr050Mp2wRUyMi+trhNUyWgZTkHTXXg=', 'Patricia Alonzo', NULL, '2025-01-02 11:37:00', 'Staff', 1, 1),
('AC032', 'geraldpineda32', 'pbkdf2_sha256$600000$ISOkPr7y5hKWLzt8ZIlg1g==$7e1VGYYsGSoQsxL1tnNFiY1tbdZTz+HxsSN848ERkAw=', 'Gerald Pineda', NULL, '2025-01-02 11:44:00', 'Staff', 1, 1),
('AC033', 'angelacabrera33', 'pbkdf2_sha256$600000$7mz6o0lLC5AZWe8oGDj+jw==$MQMl7Beim68oUSMBtq9qwiHlEx+Fpp38UqRXeCY8i2s=', 'Angela Cabrera', NULL, '2025-01-02 11:51:00', 'Staff', 1, 1),
('AC034', 'rafaelmedina34', 'pbkdf2_sha256$600000$SBf+O5XDpov3aJqFP9AqQg==$E+8CbXHCu2PJpLGT1Cy/ZE0WIlmuMleQBoF+iNw+htU=', 'Rafael Medina', NULL, '2025-01-02 11:58:00', 'Both', 1, 1);

-- location: 13 records
INSERT INTO `location` (`locno`, `locname`, `brgycode`, `landmark`, `loctype`, `revno`) VALUES
('L001', 'Mabini Street drainage crossing', 'BG01', 'Beside the concrete drainage crossing near the public market', 'Road', 1),
('L002', 'Riverside residential cluster', 'BG01', 'Footpath beside the downstream retaining wall', 'Residential', 1),
('L003', 'Rizal Avenue low section', 'BG02', 'Low section opposite the covered court entrance', 'Road', 1),
('L004', 'Sitio Maligaya eastern block', 'BG02', 'Communal water point at the eastern residential block', 'Residential', 1),
('L005', 'Bonifacio Street culvert', 'BG03', 'Culvert at the junction with the barangay access lane', 'Road', 1),
('L006', 'Purok Ilang-Ilang creekside', 'BG03', 'Creekside footbridge beside the neighborhood meeting shed', 'Residential', 1),
('L007', 'Del Pilar Road bridge approach', 'BG04', 'Southern bridge approach beside the roadside drainage outlet', 'Road', 1),
('L008', 'Sitio Pag-asa lower compound', 'BG04', 'Shared access path at the lowest part of the compound', 'Residential', 1),
('L009', 'Luna Street terminal frontage', 'BG05', 'Roadway in front of the tricycle terminal waiting area', 'Road', 1),
('L010', 'Purok Sampaguita inner lanes', 'BG05', 'Intersection of the two inner pedestrian lanes', 'Residential', 1),
('L011', 'Quezon Street school approach', 'BG06', 'Approach to the school gate beside the roadside canal', 'Road', 1),
('L012', 'Sitio Masagana creek bend', 'BG06', 'Communal access path along the outer creek bend', 'Residential', 1),
('L013', 'Purok Acacia upper block', 'BG06', 'Raised access path near the neighborhood chapel', 'Residential', 1);

-- roadloc: 6 records
INSERT INTO `roadloc` (`locno`, `roadname`, `lanes`) VALUES
('L001', 'Mabini Street', 2),
('L003', 'Rizal Avenue', 2),
('L005', 'Bonifacio Street', 2),
('L007', 'Del Pilar Road', 2),
('L009', 'Luna Street', 2),
('L011', 'Quezon Street', 2);

-- resloc: 7 records
INSERT INTO `resloc` (`locno`, `sitename`, `hhest`) VALUES
('L002', 'Riverside', 86),
('L004', 'Sitio Maligaya', 64),
('L006', 'Purok Ilang-Ilang', 52),
('L008', 'Sitio Pag-asa', 73),
('L010', 'Purok Sampaguita', 95),
('L012', 'Sitio Masagana', 58),
('L013', 'Purok Acacia', 47);

-- incident: 24 records
INSERT INTO `incident` (`incno`, `locno`, `openedat`, `openedby`, `summary`, `status`, `closedat`, `revno`) VALUES
('I0001', 'L004', '2025-01-05 07:15:00', 'AC032', 'Flooding reported at sitio maligaya eastern block; field observations requested.', 'Closed', '2025-01-07 00:15:00', 1),
('I0002', 'L007', '2025-02-05 07:15:00', 'AC033', 'Flooding reported at del pilar road bridge approach; field observations requested.', 'Closed', '2025-02-06 17:15:00', 1),
('I0003', 'L010', '2025-03-05 07:15:00', 'AC031', 'Flooding reported at purok sampaguita inner lanes; field observations requested.', 'Closed', '2025-03-06 16:15:00', 1),
('I0004', 'L001', '2025-04-05 07:15:00', 'AC032', 'Flooding reported at mabini street drainage crossing; field observations requested.', 'Closed', '2025-04-06 21:15:00', 1),
('I0005', 'L004', '2025-05-05 07:15:00', 'AC033', 'Flooding reported at sitio maligaya eastern block; field observations requested.', 'Closed', '2025-05-06 23:15:00', 1),
('I0006', 'L009', '2025-05-10 08:15:00', 'AC031', 'Flooding reported at luna street terminal frontage; field observations requested.', 'Closed', '2025-05-11 20:15:00', 1),
('I0007', 'L007', '2025-06-05 07:15:00', 'AC031', 'Flooding reported at del pilar road bridge approach; field observations requested.', 'Closed', '2025-06-06 11:15:00', 1),
('I0008', 'L012', '2025-06-10 08:15:00', 'AC032', 'Flooding reported at sitio masagana creek bend; field observations requested.', 'Closed', '2025-06-11 20:15:00', 1),
('I0009', 'L005', '2025-06-15 09:15:00', 'AC033', 'Flooding reported at bonifacio street culvert; field observations requested.', 'Closed', '2025-06-17 00:15:00', 1),
('I0010', 'L010', '2025-07-05 07:15:00', 'AC032', 'Flooding reported at purok sampaguita inner lanes; field observations requested.', 'Closed', '2025-07-06 13:15:00', 1),
('I0011', 'L003', '2025-07-10 08:15:00', 'AC033', 'Flooding reported at rizal avenue low section; field observations requested.', 'Closed', '2025-07-11 14:15:00', 1),
('I0012', 'L008', '2025-07-15 09:15:00', 'AC031', 'Flooding reported at sitio pag-asa lower compound; field observations requested.', 'Closed', '2025-07-16 23:15:00', 1),
('I0013', 'L001', '2025-07-20 10:15:00', 'AC032', 'Flooding reported at mabini street drainage crossing; field observations requested.', 'Closed', '2025-07-22 03:15:00', 1),
('I0014', 'L001', '2025-08-05 07:15:00', 'AC033', 'Flooding reported at mabini street drainage crossing; field observations requested.', 'Closed', '2025-08-06 15:15:00', 1),
('I0015', 'L006', '2025-08-10 08:15:00', 'AC031', 'Flooding reported at purok ilang-ilang creekside; field observations requested.', 'Closed', '2025-08-11 12:15:00', 1),
('I0016', 'L011', '2025-08-15 09:15:00', 'AC032', 'Flooding reported at quezon street school approach; field observations requested.', 'Closed', '2025-08-16 17:15:00', 1),
('I0017', 'L004', '2025-08-20 10:15:00', 'AC033', 'Flooding reported at sitio maligaya eastern block; field observations requested.', 'Closed', '2025-08-21 19:15:00', 1),
('I0018', 'L004', '2025-09-05 07:15:00', 'AC031', 'Flooding reported at sitio maligaya eastern block; field observations requested.', 'Closed', '2025-09-07 00:15:00', 1),
('I0019', 'L009', '2025-09-10 08:15:00', 'AC032', 'Flooding reported at luna street terminal frontage; field observations requested.', 'Closed', '2025-09-11 19:15:00', 1),
('I0020', 'L002', '2025-09-15 09:15:00', 'AC033', 'Flooding reported at riverside residential cluster; field observations requested.', 'Closed', '2025-09-16 15:15:00', 1),
('I0021', 'L007', '2025-10-05 07:15:00', 'AC032', 'Flooding reported at del pilar road bridge approach; field observations requested.', 'Closed', '2025-10-06 23:15:00', 1),
('I0022', 'L012', '2025-10-10 08:15:00', 'AC033', 'Flooding reported at sitio masagana creek bend; field observations requested.', 'Closed', '2025-10-11 14:15:00', 1),
('I0023', 'L010', '2025-11-05 07:15:00', 'AC033', 'Flooding reported at purok sampaguita inner lanes; field observations requested.', 'Closed', '2025-11-06 21:15:00', 1),
('I0024', 'L001', '2025-12-05 07:15:00', 'AC031', 'Flooding reported at mabini street drainage crossing; field observations requested.', 'Open', NULL, 1);

-- report: 96 records
INSERT INTO `report` (`reportno`, `acctno`, `locno`, `obsat`, `sentat`, `spotdesc`, `details`, `depthcm`, `review`, `reviewby`, `reviewat`, `reviewnt`, `incno`, `revno`) VALUES
('RP0001', 'AC005', 'L004', '2025-01-05 05:55:00', '2025-01-05 06:05:00', 'Communal water point at the eastern residential block', 'Water has reached the edge of the access route at sitio maligaya eastern block.', 20, 'Accepted', 'AC032', '2025-01-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0001', 1),
('RP0002', 'AC006', 'L004', '2025-01-05 06:10:00', '2025-01-05 06:23:00', 'Communal water point at the eastern residential block', 'The water near communal water point at the eastern residential block appears to be increasing.', 24, 'Accepted', 'AC032', '2025-01-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0001', 1),
('RP0003', 'AC007', 'L004', '2025-01-05 06:25:00', '2025-01-05 06:41:00', 'Communal water point at the eastern residential block', 'Standing water remains at sitio maligaya eastern block; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-01-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0001', 1),
('RP0004', 'AC003', 'L003', '2025-01-27 16:20:00', '2025-01-27 16:31:00', 'Low section opposite the covered court entrance', 'Standing water reported near rizal avenue low section after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0005', 'AC003', 'L003', '2025-01-27 16:20:00', '2025-01-27 16:31:00', 'Low section opposite the covered court entrance', 'Standing water reported near rizal avenue low section after rain.', NULL, 'Rejected', 'AC032', '2025-01-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0006', 'AC009', 'L007', '2025-02-05 05:55:00', '2025-02-05 06:05:00', 'Southern bridge approach beside the roadside drainage outlet', 'Water has reached the edge of the access route at del pilar road bridge approach.', 24, 'Accepted', 'AC033', '2025-02-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0002', 1),
('RP0007', 'AC010', 'L007', '2025-02-05 06:10:00', '2025-02-05 06:23:00', 'Southern bridge approach beside the roadside drainage outlet', 'The water near southern bridge approach beside the roadside drainage outlet appears to be increasing.', 23, 'Accepted', 'AC033', '2025-02-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0002', 1),
('RP0008', 'AC011', 'L007', '2025-02-05 06:25:00', '2025-02-05 06:41:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water remains at del pilar road bridge approach; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-02-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0002', 1),
('RP0009', 'AC005', 'L005', '2025-02-27 16:20:00', '2025-02-27 16:31:00', 'Culvert at the junction with the barangay access lane', 'Standing water reported near bonifacio street culvert after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0010', 'AC005', 'L005', '2025-02-27 16:20:00', '2025-02-27 16:31:00', 'Culvert at the junction with the barangay access lane', 'Standing water reported near bonifacio street culvert after rain.', NULL, 'Rejected', 'AC032', '2025-02-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0011', 'AC013', 'L010', '2025-03-05 05:55:00', '2025-03-05 06:05:00', 'Intersection of the two inner pedestrian lanes', 'Water has reached the edge of the access route at purok sampaguita inner lanes.', 27, 'Accepted', 'AC031', '2025-03-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0003', 1),
('RP0012', 'AC014', 'L010', '2025-03-05 06:10:00', '2025-03-05 06:23:00', 'Intersection of the two inner pedestrian lanes', 'The water near intersection of the two inner pedestrian lanes appears to be increasing.', 8, 'Accepted', 'AC031', '2025-03-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0003', 1),
('RP0013', 'AC015', 'L010', '2025-03-05 06:25:00', '2025-03-05 06:41:00', 'Intersection of the two inner pedestrian lanes', 'Standing water remains at purok sampaguita inner lanes; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-03-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0003', 1),
('RP0014', 'AC007', 'L007', '2025-03-27 16:20:00', '2025-03-27 16:31:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water reported near del pilar road bridge approach after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0015', 'AC007', 'L007', '2025-03-27 16:20:00', '2025-03-27 16:31:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water reported near del pilar road bridge approach after rain.', NULL, 'Rejected', 'AC032', '2025-03-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0016', 'AC017', 'L001', '2025-04-05 05:55:00', '2025-04-05 06:05:00', 'Beside the concrete drainage crossing near the public market', 'Water has reached the edge of the access route at mabini street drainage crossing.', 27, 'Accepted', 'AC032', '2025-04-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0004', 1),
('RP0017', 'AC018', 'L001', '2025-04-05 06:10:00', '2025-04-05 06:23:00', 'Beside the concrete drainage crossing near the public market', 'The water near beside the concrete drainage crossing near the public market appears to be increasing.', 17, 'Accepted', 'AC032', '2025-04-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0004', 1),
('RP0018', 'AC019', 'L001', '2025-04-05 06:25:00', '2025-04-05 06:41:00', 'Beside the concrete drainage crossing near the public market', 'Standing water remains at mabini street drainage crossing; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-04-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0004', 1),
('RP0019', 'AC009', 'L009', '2025-04-27 16:20:00', '2025-04-27 16:31:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water reported near luna street terminal frontage after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0020', 'AC009', 'L009', '2025-04-27 16:20:00', '2025-04-27 16:31:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water reported near luna street terminal frontage after rain.', NULL, 'Rejected', 'AC032', '2025-04-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0021', 'AC021', 'L004', '2025-05-05 05:55:00', '2025-05-05 06:05:00', 'Communal water point at the eastern residential block', 'Water has reached the edge of the access route at sitio maligaya eastern block.', 19, 'Accepted', 'AC033', '2025-05-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0005', 1),
('RP0022', 'AC022', 'L004', '2025-05-05 06:10:00', '2025-05-05 06:23:00', 'Communal water point at the eastern residential block', 'The water near communal water point at the eastern residential block appears to be increasing.', 24, 'Accepted', 'AC033', '2025-05-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0005', 1),
('RP0023', 'AC023', 'L004', '2025-05-05 06:25:00', '2025-05-05 06:41:00', 'Communal water point at the eastern residential block', 'Standing water remains at sitio maligaya eastern block; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-05-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0005', 1),
('RP0024', 'AC022', 'L009', '2025-05-10 06:55:00', '2025-05-10 07:05:00', 'Roadway in front of the tricycle terminal waiting area', 'Water has reached the edge of the access route at luna street terminal frontage.', 24, 'Accepted', 'AC031', '2025-05-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0006', 1),
('RP0025', 'AC023', 'L009', '2025-05-10 07:10:00', '2025-05-10 07:23:00', 'Roadway in front of the tricycle terminal waiting area', 'The water near roadway in front of the tricycle terminal waiting area appears to be increasing.', 17, 'Accepted', 'AC031', '2025-05-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0006', 1),
('RP0026', 'AC024', 'L009', '2025-05-10 07:25:00', '2025-05-10 07:41:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water remains at luna street terminal frontage; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-05-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0006', 1),
('RP0027', 'AC011', 'L011', '2025-05-27 16:20:00', '2025-05-27 16:31:00', 'Approach to the school gate beside the roadside canal', 'Standing water reported near quezon street school approach after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0028', 'AC011', 'L011', '2025-05-27 16:20:00', '2025-05-27 16:31:00', 'Approach to the school gate beside the roadside canal', 'Standing water reported near quezon street school approach after rain.', NULL, 'Rejected', 'AC032', '2025-05-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0029', 'AC025', 'L007', '2025-06-05 05:55:00', '2025-06-05 06:05:00', 'Southern bridge approach beside the roadside drainage outlet', 'Water has reached the edge of the access route at del pilar road bridge approach.', 14, 'Accepted', 'AC031', '2025-06-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0007', 1),
('RP0030', 'AC026', 'L007', '2025-06-05 06:10:00', '2025-06-05 06:23:00', 'Southern bridge approach beside the roadside drainage outlet', 'The water near southern bridge approach beside the roadside drainage outlet appears to be increasing.', 13, 'Accepted', 'AC031', '2025-06-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0007', 1),
('RP0031', 'AC027', 'L007', '2025-06-05 06:25:00', '2025-06-05 06:41:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water remains at del pilar road bridge approach; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-06-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0007', 1),
('RP0032', 'AC026', 'L012', '2025-06-10 06:55:00', '2025-06-10 07:05:00', 'Communal access path along the outer creek bend', 'Water has reached the edge of the access route at sitio masagana creek bend.', 19, 'Accepted', 'AC032', '2025-06-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0008', 1),
('RP0033', 'AC027', 'L012', '2025-06-10 07:10:00', '2025-06-10 07:23:00', 'Communal access path along the outer creek bend', 'The water near communal access path along the outer creek bend appears to be increasing.', 22, 'Accepted', 'AC032', '2025-06-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0008', 1),
('RP0034', 'AC028', 'L012', '2025-06-10 07:25:00', '2025-06-10 07:41:00', 'Communal access path along the outer creek bend', 'Standing water remains at sitio masagana creek bend; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-06-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0008', 1),
('RP0035', 'AC027', 'L005', '2025-06-15 07:55:00', '2025-06-15 08:05:00', 'Culvert at the junction with the barangay access lane', 'Water has reached the edge of the access route at bonifacio street culvert.', 18, 'Accepted', 'AC033', '2025-06-15 09:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0009', 1),
('RP0036', 'AC028', 'L005', '2025-06-15 08:10:00', '2025-06-15 08:23:00', 'Culvert at the junction with the barangay access lane', 'The water near culvert at the junction with the barangay access lane appears to be increasing.', 15, 'Accepted', 'AC033', '2025-06-15 09:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0009', 1),
('RP0037', 'AC001', 'L005', '2025-06-15 08:25:00', '2025-06-15 08:41:00', 'Culvert at the junction with the barangay access lane', 'Standing water remains at bonifacio street culvert; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-06-15 10:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0009', 1),
('RP0038', 'AC013', 'L001', '2025-06-27 16:20:00', '2025-06-27 16:31:00', 'Beside the concrete drainage crossing near the public market', 'Standing water reported near mabini street drainage crossing after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0039', 'AC013', 'L001', '2025-06-27 16:20:00', '2025-06-27 16:31:00', 'Beside the concrete drainage crossing near the public market', 'Standing water reported near mabini street drainage crossing after rain.', NULL, 'Rejected', 'AC032', '2025-06-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0040', 'AC001', 'L010', '2025-07-05 05:55:00', '2025-07-05 06:05:00', 'Intersection of the two inner pedestrian lanes', 'Water has reached the edge of the access route at purok sampaguita inner lanes.', 18, 'Accepted', 'AC032', '2025-07-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0010', 1),
('RP0041', 'AC002', 'L010', '2025-07-05 06:10:00', '2025-07-05 06:23:00', 'Intersection of the two inner pedestrian lanes', 'The water near intersection of the two inner pedestrian lanes appears to be increasing.', 24, 'Accepted', 'AC032', '2025-07-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0010', 1),
('RP0042', 'AC003', 'L010', '2025-07-05 06:25:00', '2025-07-05 06:41:00', 'Intersection of the two inner pedestrian lanes', 'Standing water remains at purok sampaguita inner lanes; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-07-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0010', 1),
('RP0043', 'AC002', 'L003', '2025-07-10 06:55:00', '2025-07-10 07:05:00', 'Low section opposite the covered court entrance', 'Water has reached the edge of the access route at rizal avenue low section.', 8, 'Accepted', 'AC033', '2025-07-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0011', 1),
('RP0044', 'AC003', 'L003', '2025-07-10 07:10:00', '2025-07-10 07:23:00', 'Low section opposite the covered court entrance', 'The water near low section opposite the covered court entrance appears to be increasing.', 14, 'Accepted', 'AC033', '2025-07-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0011', 1),
('RP0045', 'AC004', 'L003', '2025-07-10 07:25:00', '2025-07-10 07:41:00', 'Low section opposite the covered court entrance', 'Standing water remains at rizal avenue low section; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-07-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0011', 1),
('RP0046', 'AC003', 'L008', '2025-07-15 07:55:00', '2025-07-15 08:05:00', 'Shared access path at the lowest part of the compound', 'Water has reached the edge of the access route at sitio pag-asa lower compound.', 28, 'Accepted', 'AC031', '2025-07-15 09:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0012', 1),
('RP0047', 'AC004', 'L008', '2025-07-15 08:10:00', '2025-07-15 08:23:00', 'Shared access path at the lowest part of the compound', 'The water near shared access path at the lowest part of the compound appears to be increasing.', 26, 'Accepted', 'AC031', '2025-07-15 09:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0012', 1),
('RP0048', 'AC005', 'L008', '2025-07-15 08:25:00', '2025-07-15 08:41:00', 'Shared access path at the lowest part of the compound', 'Standing water remains at sitio pag-asa lower compound; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-07-15 10:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0012', 1),
('RP0049', 'AC004', 'L001', '2025-07-20 08:55:00', '2025-07-20 09:05:00', 'Beside the concrete drainage crossing near the public market', 'Water has reached the edge of the access route at mabini street drainage crossing.', 11, 'Accepted', 'AC032', '2025-07-20 10:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0013', 1),
('RP0050', 'AC005', 'L001', '2025-07-20 09:10:00', '2025-07-20 09:23:00', 'Beside the concrete drainage crossing near the public market', 'The water near beside the concrete drainage crossing near the public market appears to be increasing.', 16, 'Accepted', 'AC032', '2025-07-20 10:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0013', 1),
('RP0051', 'AC006', 'L001', '2025-07-20 09:25:00', '2025-07-20 09:41:00', 'Beside the concrete drainage crossing near the public market', 'Standing water remains at mabini street drainage crossing; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-07-20 11:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0013', 1),
('RP0052', 'AC015', 'L003', '2025-07-27 16:20:00', '2025-07-27 16:31:00', 'Low section opposite the covered court entrance', 'Standing water reported near rizal avenue low section after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0053', 'AC015', 'L003', '2025-07-27 16:20:00', '2025-07-27 16:31:00', 'Low section opposite the covered court entrance', 'Standing water reported near rizal avenue low section after rain.', NULL, 'Rejected', 'AC032', '2025-07-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0054', 'AC005', 'L001', '2025-08-05 05:55:00', '2025-08-05 06:05:00', 'Beside the concrete drainage crossing near the public market', 'Water has reached the edge of the access route at mabini street drainage crossing.', 22, 'Accepted', 'AC033', '2025-08-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0014', 1),
('RP0055', 'AC006', 'L001', '2025-08-05 06:10:00', '2025-08-05 06:23:00', 'Beside the concrete drainage crossing near the public market', 'The water near beside the concrete drainage crossing near the public market appears to be increasing.', 13, 'Accepted', 'AC033', '2025-08-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0014', 1),
('RP0056', 'AC007', 'L001', '2025-08-05 06:25:00', '2025-08-05 06:41:00', 'Beside the concrete drainage crossing near the public market', 'Standing water remains at mabini street drainage crossing; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-08-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0014', 1),
('RP0057', 'AC006', 'L006', '2025-08-10 06:55:00', '2025-08-10 07:05:00', 'Creekside footbridge beside the neighborhood meeting shed', 'Water has reached the edge of the access route at purok ilang-ilang creekside.', 13, 'Accepted', 'AC031', '2025-08-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0015', 1),
('RP0058', 'AC007', 'L006', '2025-08-10 07:10:00', '2025-08-10 07:23:00', 'Creekside footbridge beside the neighborhood meeting shed', 'The water near creekside footbridge beside the neighborhood meeting shed appears to be increasing.', 18, 'Accepted', 'AC031', '2025-08-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0015', 1),
('RP0059', 'AC008', 'L006', '2025-08-10 07:25:00', '2025-08-10 07:41:00', 'Creekside footbridge beside the neighborhood meeting shed', 'Standing water remains at purok ilang-ilang creekside; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-08-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0015', 1),
('RP0060', 'AC007', 'L011', '2025-08-15 07:55:00', '2025-08-15 08:05:00', 'Approach to the school gate beside the roadside canal', 'Water has reached the edge of the access route at quezon street school approach.', 10, 'Accepted', 'AC032', '2025-08-15 09:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0016', 1),
('RP0061', 'AC008', 'L011', '2025-08-15 08:10:00', '2025-08-15 08:23:00', 'Approach to the school gate beside the roadside canal', 'The water near approach to the school gate beside the roadside canal appears to be increasing.', 24, 'Accepted', 'AC032', '2025-08-15 09:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0016', 1),
('RP0062', 'AC009', 'L011', '2025-08-15 08:25:00', '2025-08-15 08:41:00', 'Approach to the school gate beside the roadside canal', 'Standing water remains at quezon street school approach; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-08-15 10:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0016', 1),
('RP0063', 'AC008', 'L004', '2025-08-20 08:55:00', '2025-08-20 09:05:00', 'Communal water point at the eastern residential block', 'Water has reached the edge of the access route at sitio maligaya eastern block.', 19, 'Accepted', 'AC033', '2025-08-20 10:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0017', 1),
('RP0064', 'AC009', 'L004', '2025-08-20 09:10:00', '2025-08-20 09:23:00', 'Communal water point at the eastern residential block', 'The water near communal water point at the eastern residential block appears to be increasing.', 12, 'Accepted', 'AC033', '2025-08-20 10:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0017', 1),
('RP0065', 'AC010', 'L004', '2025-08-20 09:25:00', '2025-08-20 09:41:00', 'Communal water point at the eastern residential block', 'Standing water remains at sitio maligaya eastern block; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-08-20 11:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0017', 1),
('RP0066', 'AC017', 'L005', '2025-08-27 16:20:00', '2025-08-27 16:31:00', 'Culvert at the junction with the barangay access lane', 'Standing water reported near bonifacio street culvert after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0067', 'AC017', 'L005', '2025-08-27 16:20:00', '2025-08-27 16:31:00', 'Culvert at the junction with the barangay access lane', 'Standing water reported near bonifacio street culvert after rain.', NULL, 'Rejected', 'AC032', '2025-08-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0068', 'AC009', 'L004', '2025-09-05 05:55:00', '2025-09-05 06:05:00', 'Communal water point at the eastern residential block', 'Water has reached the edge of the access route at sitio maligaya eastern block.', 28, 'Accepted', 'AC031', '2025-09-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0018', 1),
('RP0069', 'AC010', 'L004', '2025-09-05 06:10:00', '2025-09-05 06:23:00', 'Communal water point at the eastern residential block', 'The water near communal water point at the eastern residential block appears to be increasing.', 11, 'Accepted', 'AC031', '2025-09-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0018', 1),
('RP0070', 'AC011', 'L004', '2025-09-05 06:25:00', '2025-09-05 06:41:00', 'Communal water point at the eastern residential block', 'Standing water remains at sitio maligaya eastern block; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-09-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0018', 1),
('RP0071', 'AC010', 'L009', '2025-09-10 06:55:00', '2025-09-10 07:05:00', 'Roadway in front of the tricycle terminal waiting area', 'Water has reached the edge of the access route at luna street terminal frontage.', 17, 'Accepted', 'AC032', '2025-09-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0019', 1),
('RP0072', 'AC011', 'L009', '2025-09-10 07:10:00', '2025-09-10 07:23:00', 'Roadway in front of the tricycle terminal waiting area', 'The water near roadway in front of the tricycle terminal waiting area appears to be increasing.', 16, 'Accepted', 'AC032', '2025-09-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0019', 1),
('RP0073', 'AC012', 'L009', '2025-09-10 07:25:00', '2025-09-10 07:41:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water remains at luna street terminal frontage; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-09-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0019', 1),
('RP0074', 'AC011', 'L002', '2025-09-15 07:55:00', '2025-09-15 08:05:00', 'Footpath beside the downstream retaining wall', 'Water has reached the edge of the access route at riverside residential cluster.', 14, 'Accepted', 'AC033', '2025-09-15 09:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0020', 1),
('RP0075', 'AC012', 'L002', '2025-09-15 08:10:00', '2025-09-15 08:23:00', 'Footpath beside the downstream retaining wall', 'The water near footpath beside the downstream retaining wall appears to be increasing.', 21, 'Accepted', 'AC033', '2025-09-15 09:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0020', 1),
('RP0076', 'AC013', 'L002', '2025-09-15 08:25:00', '2025-09-15 08:41:00', 'Footpath beside the downstream retaining wall', 'Standing water remains at riverside residential cluster; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-09-15 10:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0020', 1),
('RP0077', 'AC019', 'L007', '2025-09-27 16:20:00', '2025-09-27 16:31:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water reported near del pilar road bridge approach after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0078', 'AC019', 'L007', '2025-09-27 16:20:00', '2025-09-27 16:31:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water reported near del pilar road bridge approach after rain.', NULL, 'Rejected', 'AC032', '2025-09-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0079', 'AC013', 'L007', '2025-10-05 05:55:00', '2025-10-05 06:05:00', 'Southern bridge approach beside the roadside drainage outlet', 'Water has reached the edge of the access route at del pilar road bridge approach.', 22, 'Accepted', 'AC032', '2025-10-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0021', 1),
('RP0080', 'AC014', 'L007', '2025-10-05 06:10:00', '2025-10-05 06:23:00', 'Southern bridge approach beside the roadside drainage outlet', 'The water near southern bridge approach beside the roadside drainage outlet appears to be increasing.', 14, 'Accepted', 'AC032', '2025-10-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0021', 1),
('RP0081', 'AC015', 'L007', '2025-10-05 06:25:00', '2025-10-05 06:41:00', 'Southern bridge approach beside the roadside drainage outlet', 'Standing water remains at del pilar road bridge approach; movement through the area is affected.', NULL, 'Accepted', 'AC032', '2025-10-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0021', 1),
('RP0082', 'AC014', 'L012', '2025-10-10 06:55:00', '2025-10-10 07:05:00', 'Communal access path along the outer creek bend', 'Water has reached the edge of the access route at sitio masagana creek bend.', 28, 'Accepted', 'AC033', '2025-10-10 08:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0022', 1),
('RP0083', 'AC015', 'L012', '2025-10-10 07:10:00', '2025-10-10 07:23:00', 'Communal access path along the outer creek bend', 'The water near communal access path along the outer creek bend appears to be increasing.', 25, 'Accepted', 'AC033', '2025-10-10 08:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0022', 1),
('RP0084', 'AC016', 'L012', '2025-10-10 07:25:00', '2025-10-10 07:41:00', 'Communal access path along the outer creek bend', 'Standing water remains at sitio masagana creek bend; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-10-10 09:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0022', 1),
('RP0085', 'AC021', 'L009', '2025-10-27 16:20:00', '2025-10-27 16:31:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water reported near luna street terminal frontage after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0086', 'AC021', 'L009', '2025-10-27 16:20:00', '2025-10-27 16:31:00', 'Roadway in front of the tricycle terminal waiting area', 'Standing water reported near luna street terminal frontage after rain.', NULL, 'Rejected', 'AC032', '2025-10-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0087', 'AC017', 'L010', '2025-11-05 05:55:00', '2025-11-05 06:05:00', 'Intersection of the two inner pedestrian lanes', 'Water has reached the edge of the access route at purok sampaguita inner lanes.', 17, 'Accepted', 'AC033', '2025-11-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0023', 1),
('RP0088', 'AC018', 'L010', '2025-11-05 06:10:00', '2025-11-05 06:23:00', 'Intersection of the two inner pedestrian lanes', 'The water near intersection of the two inner pedestrian lanes appears to be increasing.', 18, 'Accepted', 'AC033', '2025-11-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0023', 1),
('RP0089', 'AC019', 'L010', '2025-11-05 06:25:00', '2025-11-05 06:41:00', 'Intersection of the two inner pedestrian lanes', 'Standing water remains at purok sampaguita inner lanes; movement through the area is affected.', NULL, 'Accepted', 'AC033', '2025-11-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0023', 1),
('RP0090', 'AC023', 'L011', '2025-11-27 16:20:00', '2025-11-27 16:31:00', 'Approach to the school gate beside the roadside canal', 'Standing water reported near quezon street school approach after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0091', 'AC023', 'L011', '2025-11-27 16:20:00', '2025-11-27 16:31:00', 'Approach to the school gate beside the roadside canal', 'Standing water reported near quezon street school approach after rain.', NULL, 'Rejected', 'AC032', '2025-11-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1),
('RP0092', 'AC021', 'L001', '2025-12-05 05:55:00', '2025-12-05 06:05:00', 'Beside the concrete drainage crossing near the public market', 'Water has reached the edge of the access route at mabini street drainage crossing.', 16, 'Accepted', 'AC031', '2025-12-05 07:40:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0024', 1),
('RP0093', 'AC022', 'L001', '2025-12-05 06:10:00', '2025-12-05 06:23:00', 'Beside the concrete drainage crossing near the public market', 'The water near beside the concrete drainage crossing near the public market appears to be increasing.', 24, 'Accepted', 'AC031', '2025-12-05 07:52:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0024', 1),
('RP0094', 'AC023', 'L001', '2025-12-05 06:25:00', '2025-12-05 06:41:00', 'Beside the concrete drainage crossing near the public market', 'Standing water remains at mabini street drainage crossing; movement through the area is affected.', NULL, 'Accepted', 'AC031', '2025-12-05 08:04:00', 'Location description and timing are consistent with the monitored occurrence.', 'I0024', 1),
('RP0095', 'AC025', 'L001', '2025-12-27 16:20:00', '2025-12-27 16:31:00', 'Beside the concrete drainage crossing near the public market', 'Standing water reported near mabini street drainage crossing after rain.', NULL, 'Pending', NULL, NULL, NULL, NULL, 1),
('RP0096', 'AC025', 'L001', '2025-12-27 16:20:00', '2025-12-27 16:31:00', 'Beside the concrete drainage crossing near the public market', 'Standing water reported near mabini street drainage crossing after rain.', NULL, 'Rejected', 'AC032', '2025-12-27 19:31:00', 'Submitted description conflicts with the selected monitoring point; clarification did not establish a matching location.', NULL, 1);

-- monitor: 72 records
INSERT INTO `monitor` (`incno`, `monseq`, `obsat`, `savedat`, `staffno`, `trend`, `depthcm`, `notes`, `revno`) VALUES
('I0001', 1, '2025-01-05 08:15:00', '2025-01-05 08:38:00', 'AC032', 'Rising', 34, 'Water reaching the lower edge of the marked reference point at sitio maligaya eastern block.', 1),
('I0001', 2, '2025-01-05 17:15:00', '2025-01-05 17:25:00', 'AC032', 'Steady', 27, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0001', 3, '2025-01-06 02:15:00', '2025-01-06 02:38:00', 'AC032', 'Receding', 12, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0002', 1, '2025-02-05 08:15:00', '2025-02-05 08:30:00', 'AC033', 'Rising', 40, 'Water reaching the lower edge of the marked reference point at del pilar road bridge approach.', 1),
('I0002', 2, '2025-02-05 17:15:00', '2025-02-05 17:27:00', 'AC033', 'Steady', 29, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0002', 3, '2025-02-06 02:15:00', '2025-02-06 02:26:00', 'AC033', 'Receding', 20, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0003', 1, '2025-03-05 08:15:00', '2025-03-05 08:34:00', 'AC031', 'Rising', 23, 'Water reaching the lower edge of the marked reference point at purok sampaguita inner lanes.', 1),
('I0003', 2, '2025-03-05 17:15:00', '2025-03-05 17:27:00', 'AC031', 'Steady', 14, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0003', 3, '2025-03-06 02:15:00', '2025-03-06 02:31:00', 'AC031', 'Receding', 3, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0004', 1, '2025-04-05 08:15:00', '2025-04-05 08:34:00', 'AC032', 'Rising', 40, 'Water reaching the lower edge of the marked reference point at mabini street drainage crossing.', 1),
('I0004', 2, '2025-04-05 17:15:00', '2025-04-05 17:35:00', 'AC032', 'Steady', 32, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0004', 3, '2025-04-06 02:15:00', '2025-04-06 02:30:00', 'AC032', 'Receding', 20, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0005', 1, '2025-05-05 08:15:00', '2025-05-05 08:33:00', 'AC033', 'Rising', 44, 'Water reaching the lower edge of the marked reference point at sitio maligaya eastern block.', 1),
('I0005', 2, '2025-05-05 17:15:00', '2025-05-05 17:33:00', 'AC033', 'Steady', NULL, 'Reference point obscured during this visit; no depth reading recorded. Conditions described from the accessible observation position.', 1),
('I0005', 3, '2025-05-06 02:15:00', '2025-05-06 02:36:00', 'AC033', 'Receding', 26, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0006', 1, '2025-05-10 09:15:00', '2025-05-10 09:25:00', 'AC031', 'Rising', 26, 'Water reaching the lower edge of the marked reference point at luna street terminal frontage.', 1),
('I0006', 2, '2025-05-10 18:15:00', '2025-05-10 18:25:00', 'AC031', 'Steady', 17, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0006', 3, '2025-05-11 03:15:00', '2025-05-11 03:30:00', 'AC031', 'Receding', 6, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0007', 1, '2025-06-05 08:15:00', '2025-06-05 08:32:00', 'AC031', 'Rising', 32, 'Water reaching the lower edge of the marked reference point at del pilar road bridge approach.', 1),
('I0007', 2, '2025-06-05 17:15:00', '2025-06-05 17:28:00', 'AC031', 'Steady', 21, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0007', 3, '2025-06-06 02:15:00', '2025-06-06 02:27:00', 'AC031', 'Receding', 10, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0008', 1, '2025-06-10 09:15:00', '2025-06-10 09:34:00', 'AC032', 'Rising', 27, 'Water reaching the lower edge of the marked reference point at sitio masagana creek bend.', 1),
('I0008', 2, '2025-06-10 18:15:00', '2025-06-10 18:32:00', 'AC032', 'Steady', 19, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0008', 3, '2025-06-11 03:15:00', '2025-06-11 03:31:00', 'AC032', 'Receding', 7, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0009', 1, '2025-06-15 10:15:00', '2025-06-15 10:31:00', 'AC033', 'Rising', 22, 'Water reaching the lower edge of the marked reference point at bonifacio street culvert.', 1),
('I0009', 2, '2025-06-15 19:15:00', '2025-06-15 19:36:00', 'AC033', 'Steady', 15, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0009', 3, '2025-06-16 04:15:00', '2025-06-16 04:31:00', 'AC033', 'Receding', 4, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0010', 1, '2025-07-05 08:15:00', '2025-07-05 08:36:00', 'AC032', 'Rising', 22, 'Water reaching the lower edge of the marked reference point at purok sampaguita inner lanes.', 1),
('I0010', 2, '2025-07-05 17:15:00', '2025-07-05 17:34:00', 'AC032', 'Steady', 15, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0010', 3, '2025-07-06 02:15:00', '2025-07-06 02:24:00', 'AC032', 'Receding', 0, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0011', 1, '2025-07-10 09:15:00', '2025-07-10 09:28:00', 'AC033', 'Rising', 23, 'Water reaching the lower edge of the marked reference point at rizal avenue low section.', 1),
('I0011', 2, '2025-07-10 18:15:00', '2025-07-10 18:29:00', 'AC033', 'Steady', 15, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0011', 3, '2025-07-11 03:15:00', '2025-07-11 03:29:00', 'AC033', 'Receding', 5, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0012', 1, '2025-07-15 10:15:00', '2025-07-15 10:33:00', 'AC031', 'Rising', 34, 'Water reaching the lower edge of the marked reference point at sitio pag-asa lower compound.', 1),
('I0012', 2, '2025-07-15 19:15:00', '2025-07-15 19:32:00', 'AC031', 'Steady', 26, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0012', 3, '2025-07-16 04:15:00', '2025-07-16 04:34:00', 'AC031', 'Receding', 20, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0013', 1, '2025-07-20 11:15:00', '2025-07-20 11:31:00', 'AC032', 'Rising', 23, 'Water reaching the lower edge of the marked reference point at mabini street drainage crossing.', 1),
('I0013', 2, '2025-07-20 20:15:00', '2025-07-20 20:27:00', 'AC032', 'Steady', NULL, 'Reference point obscured during this visit; no depth reading recorded. Conditions described from the accessible observation position.', 1),
('I0013', 3, '2025-07-21 05:15:00', '2025-07-21 05:26:00', 'AC032', 'Receding', 3, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0014', 1, '2025-08-05 08:15:00', '2025-08-05 08:31:00', 'AC033', 'Rising', 38, 'Water reaching the lower edge of the marked reference point at mabini street drainage crossing.', 1),
('I0014', 2, '2025-08-05 17:15:00', '2025-08-05 17:38:00', 'AC033', 'Steady', 27, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0014', 3, '2025-08-06 02:15:00', '2025-08-06 02:29:00', 'AC033', 'Receding', 16, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0015', 1, '2025-08-10 09:15:00', '2025-08-10 09:36:00', 'AC031', 'Rising', 26, 'Water reaching the lower edge of the marked reference point at purok ilang-ilang creekside.', 1),
('I0015', 2, '2025-08-10 18:15:00', '2025-08-10 18:31:00', 'AC031', 'Steady', 15, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0015', 3, '2025-08-11 03:15:00', '2025-08-11 03:33:00', 'AC031', 'Receding', 12, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0016', 1, '2025-08-15 10:15:00', '2025-08-15 10:32:00', 'AC032', 'Rising', 41, 'Water reaching the lower edge of the marked reference point at quezon street school approach.', 1),
('I0016', 2, '2025-08-15 19:15:00', '2025-08-15 19:32:00', 'AC032', 'Steady', NULL, 'Reference point obscured during this visit; no depth reading recorded. Conditions described from the accessible observation position.', 1),
('I0016', 3, '2025-08-16 04:15:00', '2025-08-16 04:33:00', 'AC032', 'Receding', 23, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0017', 1, '2025-08-20 11:15:00', '2025-08-20 11:25:00', 'AC033', 'Rising', 32, 'Water reaching the lower edge of the marked reference point at sitio maligaya eastern block.', 1),
('I0017', 2, '2025-08-20 20:15:00', '2025-08-20 20:36:00', 'AC033', 'Steady', 25, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0017', 3, '2025-08-21 05:15:00', '2025-08-21 05:32:00', 'AC033', 'Receding', 14, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0018', 1, '2025-09-05 08:15:00', '2025-09-05 08:32:00', 'AC031', 'Rising', 38, 'Water reaching the lower edge of the marked reference point at sitio maligaya eastern block.', 1),
('I0018', 2, '2025-09-05 17:15:00', '2025-09-05 17:29:00', 'AC031', 'Steady', 29, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0018', 3, '2025-09-06 02:15:00', '2025-09-06 02:25:00', 'AC031', 'Receding', 22, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0019', 1, '2025-09-10 09:15:00', '2025-09-10 09:37:00', 'AC032', 'Rising', 28, 'Water reaching the lower edge of the marked reference point at luna street terminal frontage.', 1),
('I0019', 2, '2025-09-10 18:15:00', '2025-09-10 18:35:00', 'AC032', 'Steady', NULL, 'Reference point obscured during this visit; no depth reading recorded. Conditions described from the accessible observation position.', 1),
('I0019', 3, '2025-09-11 03:15:00', '2025-09-11 03:35:00', 'AC032', 'Receding', 14, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0020', 1, '2025-09-15 10:15:00', '2025-09-15 10:27:00', 'AC033', 'Rising', 38, 'Water reaching the lower edge of the marked reference point at riverside residential cluster.', 1),
('I0020', 2, '2025-09-15 19:15:00', '2025-09-15 19:34:00', 'AC033', 'Steady', 27, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0020', 3, '2025-09-16 04:15:00', '2025-09-16 04:34:00', 'AC033', 'Receding', 16, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0021', 1, '2025-10-05 08:15:00', '2025-10-05 08:37:00', 'AC032', 'Rising', 36, 'Water reaching the lower edge of the marked reference point at del pilar road bridge approach.', 1),
('I0021', 2, '2025-10-05 17:15:00', '2025-10-05 17:30:00', 'AC032', 'Steady', NULL, 'Reference point obscured during this visit; no depth reading recorded. Conditions described from the accessible observation position.', 1),
('I0021', 3, '2025-10-06 02:15:00', '2025-10-06 02:38:00', 'AC032', 'Receding', 20, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0022', 1, '2025-10-10 09:15:00', '2025-10-10 09:27:00', 'AC033', 'Rising', 28, 'Water reaching the lower edge of the marked reference point at sitio masagana creek bend.', 1),
('I0022', 2, '2025-10-10 18:15:00', '2025-10-10 18:25:00', 'AC033', 'Steady', 21, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0022', 3, '2025-10-11 03:15:00', '2025-10-11 03:31:00', 'AC033', 'Receding', 12, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0023', 1, '2025-11-05 08:15:00', '2025-11-05 08:34:00', 'AC033', 'Rising', 24, 'Water reaching the lower edge of the marked reference point at purok sampaguita inner lanes.', 1),
('I0023', 2, '2025-11-05 17:15:00', '2025-11-05 17:28:00', 'AC033', 'Steady', 13, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0023', 3, '2025-11-06 02:15:00', '2025-11-06 02:27:00', 'AC033', 'Receding', 6, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1),
('I0024', 1, '2025-12-05 08:15:00', '2025-12-05 08:38:00', 'AC031', 'Rising', 41, 'Water reaching the lower edge of the marked reference point at mabini street drainage crossing.', 1),
('I0024', 2, '2025-12-05 17:15:00', '2025-12-05 17:34:00', 'AC031', 'Steady', 31, 'Observation repeated at the same reference point; adjacent drainage outlet checked.', 1),
('I0024', 3, '2025-12-06 02:15:00', '2025-12-06 02:37:00', 'AC031', 'Receding', 25, 'Water level lower than the previous observation; standing water remains in the lowest section.', 1);

-- roadcheck: 36 records
INSERT INTO `roadcheck` (`incno`, `monseq`, `passable`, `restrict`, `notes`, `revno`) VALUES
('I0002', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0002', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0002', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0004', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0004', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0004', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0006', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0006', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0006', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0007', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0007', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0007', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0009', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0009', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0009', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0011', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0011', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0011', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0013', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0013', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0013', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0014', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0014', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0014', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0016', 1, 'Impassable', NULL, 'No through movement observed during this check.', 1),
('I0016', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0016', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0019', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0019', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0019', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0021', 1, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0021', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0021', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0024', 1, 'Impassable', NULL, 'No through movement observed during this check.', 1),
('I0024', 2, 'Restricted', 'Standing water limits use of the low lane; observed movement confined to the higher side.', 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1),
('I0024', 3, 'Passable', NULL, 'Passability describes the observed conditions at the recorded time, not a safety assurance.', 1);

COMMIT;

-- Optional row-count verification; not report solutions.
SELECT 'roletype' AS table_label, COUNT(*) AS row_count FROM `roletype`; -- expected 3
SELECT 'loctype' AS table_label, COUNT(*) AS row_count FROM `loctype`; -- expected 2
SELECT 'statustype' AS table_label, COUNT(*) AS row_count FROM `statustype`; -- expected 2
SELECT 'reviewtype' AS table_label, COUNT(*) AS row_count FROM `reviewtype`; -- expected 3
SELECT 'trendtype' AS table_label, COUNT(*) AS row_count FROM `trendtype`; -- expected 4
SELECT 'passtype' AS table_label, COUNT(*) AS row_count FROM `passtype`; -- expected 4
SELECT 'barangay' AS table_label, COUNT(*) AS row_count FROM `barangay`; -- expected 6
SELECT 'account' AS table_label, COUNT(*) AS row_count FROM `account`; -- expected 34
SELECT 'location' AS table_label, COUNT(*) AS row_count FROM `location`; -- expected 13
SELECT 'roadloc' AS table_label, COUNT(*) AS row_count FROM `roadloc`; -- expected 6
SELECT 'resloc' AS table_label, COUNT(*) AS row_count FROM `resloc`; -- expected 7
SELECT 'incident' AS table_label, COUNT(*) AS row_count FROM `incident`; -- expected 24
SELECT 'report' AS table_label, COUNT(*) AS row_count FROM `report`; -- expected 96
SELECT 'monitor' AS table_label, COUNT(*) AS row_count FROM `monitor`; -- expected 72
SELECT 'roadcheck' AS table_label, COUNT(*) AS row_count FROM `roadcheck`; -- expected 36

-- REVISION VERIFICATION NOTES
-- Removed 16 CHECK clauses and 3 standalone INDEX declarations.
-- Normalized schema: 15 PRIMARY KEY, 18 FOREIGN KEY and 1 UNIQUE definitions.
-- Original seed INSERTs and transaction/load-count suffix preserved unchanged,
-- including all original credential hashes and demonstration/security warnings.
-- Baseline and revised scripts loaded into adapted SQLite fixtures with retained
-- keys/references; identical records and four report outputs verified.
-- This is not MySQL execution. ENUM domains separately validated in Python.
-- Additional date/link/role/road-eligibility checks performed on preserved records.
-- Preserved rows: account=34, location=13, incident=24, report=96, monitor=72, roadcheck=36.
-- 2025 report result rows: 31, 13, 24, 12.
