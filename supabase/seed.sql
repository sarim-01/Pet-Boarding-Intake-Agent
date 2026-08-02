-- Seed data for the Pet Boarding Intake Agent
-- Run after schema.sql. Covers exactly the 3 scenarios locked in ENGINEERING_NOTES.md.

-- ============================================================
-- Scenario 1: clean booking (happy path)
-- Max — large dog (not medium; deliberately testing the confirm-back
-- step, since "golden retriever" is commonly mis-assumed as medium).
-- Both vaccines valid well past any test date range.
-- ============================================================
insert into owners (id, name, email, phone, emergency_contact) values
  ('11111111-1111-1111-1111-111111111111', 'John Smith', 'john@example.com', '555-0101', 'Jane Smith, 555-0102');

insert into pets (id, owner_id, name, species, breed, size_category, temperament_notes) values
  ('a1111111-1111-1111-1111-111111111111', '11111111-1111-1111-1111-111111111111',
   'Max', 'dog', 'Golden Retriever', 'large', 'Friendly, no issues');

insert into vaccinations (pet_id, vaccine_type, expiration_date, verified) values
  ('a1111111-1111-1111-1111-111111111111', 'rabies', '2026-12-01', true),
  ('a1111111-1111-1111-1111-111111111111', 'bordetella', '2026-09-01', true);

-- ============================================================
-- Scenario 2: two loop-backs in one conversation
-- Bella — small dog. Bordetella expires June 5, mid-stay for a
-- June 1-10 booking (triggers vaccine loop-back). After that's
-- resolved, small_dog_area is fully booked June 3-5 by 6 filler
-- pets below (triggers capacity loop-back). June 2 and June 6-10
-- remain open, matching the locked demo script.
-- ============================================================
insert into owners (id, name, email, phone, emergency_contact) values
  ('22222222-2222-2222-2222-222222222222', 'Sarah Lee', 'sarah@example.com', '555-0201', 'Tom Lee, 555-0202');

insert into pets (id, owner_id, name, species, breed, size_category, temperament_notes) values
  ('a2222222-2222-2222-2222-222222222222', '22222222-2222-2222-2222-222222222222',
   'Bella', 'dog', 'Beagle', 'small', 'Friendly, good with other dogs');

insert into vaccinations (pet_id, vaccine_type, expiration_date, verified) values
  ('a2222222-2222-2222-2222-222222222222', 'rabies', '2026-10-01', true),
  ('a2222222-2222-2222-2222-222222222222', 'bordetella', '2026-06-05', true);

-- Filler owner + 6 small dogs, each pre-booked June 3-5, to fill
-- small_dog_area's 6 total slots for exactly that window.
insert into owners (id, name) values
  ('44444444-4444-4444-4444-444444444444', 'Filler Boarding Co-op');

insert into pets (id, owner_id, name, species, size_category) values
  ('f1111111-0000-0000-0000-000000000001', '44444444-4444-4444-4444-444444444444', 'Filler-1', 'dog', 'small'),
  ('f1111111-0000-0000-0000-000000000002', '44444444-4444-4444-4444-444444444444', 'Filler-2', 'dog', 'small'),
  ('f1111111-0000-0000-0000-000000000003', '44444444-4444-4444-4444-444444444444', 'Filler-3', 'dog', 'small'),
  ('f1111111-0000-0000-0000-000000000004', '44444444-4444-4444-4444-444444444444', 'Filler-4', 'dog', 'small'),
  ('f1111111-0000-0000-0000-000000000005', '44444444-4444-4444-4444-444444444444', 'Filler-5', 'dog', 'small'),
  ('f1111111-0000-0000-0000-000000000006', '44444444-4444-4444-4444-444444444444', 'Filler-6', 'dog', 'small');

insert into bookings (pet_id, start_date, end_date, status, run_type)
select id, '2026-06-03', '2026-06-05', 'confirmed', 'small_dog_area'
from pets where owner_id = '44444444-4444-4444-4444-444444444444';

-- ============================================================
-- Scenario 3: returning pet with a medical need
-- Luna — diabetic cat, existing profile + booking history, so
-- lookup_pet_profile() has something real to find and the agent
-- doesn't need to re-interview from scratch.
-- ============================================================
insert into owners (id, name, email, phone, emergency_contact) values
  ('33333333-3333-3333-3333-333333333333', 'Maria Ahmed', 'maria@example.com', '555-0301', 'Dr. Ahmed (vet), 555-0142');

insert into pets (id, owner_id, name, species, breed, temperament_notes, medical_notes) values
  ('a3333333-3333-3333-3333-333333333333', '33333333-3333-3333-3333-333333333333',
   'Luna', 'cat', 'Domestic Shorthair', 'Calm, independent',
   'Diabetic — insulin 2 units at 8:00am and 8:00pm. Prescription diabetic diet only. If lethargic or vomiting, call owner and Dr. Ahmed immediately.');

insert into vaccinations (pet_id, vaccine_type, expiration_date, verified) values
  ('a3333333-3333-3333-3333-333333333333', 'fvrcp', '2027-01-01', true),
  ('a3333333-3333-3333-3333-333333333333', 'rabies', '2027-03-15', true);

-- A past, already-completed stay, so this reads as a genuine returning customer.
insert into bookings (pet_id, start_date, end_date, status, run_type) values
  ('a3333333-3333-3333-3333-333333333333', '2025-12-20', '2025-12-27', 'confirmed', 'cat_suite');