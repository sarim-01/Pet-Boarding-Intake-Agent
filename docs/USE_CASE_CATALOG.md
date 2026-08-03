# Use Case Catalog — Pet Boarding Intake Assistant

Identifies realistic customer scenarios across every category before any
conversation design. Each entry: what the customer knows, what they don't,
why they're contacting the business, and the expected outcome.

**Status column** shows honest current reality: ✅ Built and tested · 🟡
Partially handled (works incidentally, not deliberately designed for) ·
⬜ Not implemented — real gap.

---

## New Customer

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| NC-1 | Experienced pet owner | Book first stay | Everything (dates, vaccines, breed) | Nothing missing | Needs boarding for a trip | Profile created, booking pending vaccine proof at drop-off | ✅ |
| NC-2 | First-time pet owner | Book first stay | Own name, pet's name, species | Vaccination requirements, boarding process | Wants to board before knowing what's required | Agent explains vaccine requirements naturally, creates profile | 🟡 (profile creation works; proactive requirement-explaining not built) |
| NC-3 | Rescue adopter | Board a pet adopted days ago | Species, maybe not much else | Vaccination history at all | Needs to board soon after adoption | Agent explains this is common, notes vaccine proof needed before/at drop-off | 🟡 |
| NC-4 | Curious visitor | Explore before deciding | Nothing specific | Everything | Comparing options, not ready to book | FAQ answers, no pressure to book | ✅ (FAQ node) |
| NC-5 | Customer relocating to area | Establish as new customer | Their pet's full history from elsewhere | Nothing this business needs | New in town, needs a boarding option | Same as NC-1 | ✅ |

**Gap analysis**: The real gap is NC-2/NC-3 — the agent creates a profile correctly, but doesn't yet *proactively* walk a clearly-new owner through "here's what boarding involves" unless they ask. It reacts well; it doesn't yet lead.

---

## Returning Customer

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| RC-1 | Returning owner, same pet | Book another stay | Pet is on file | — | Needs boarding again | Profile found, confirm-back reuses known details | ✅ |
| RC-2 | Returning owner, new pet | Book for a second pet | Owner exists, new pet doesn't | — | Got a new pet, needs boarding for it | Owner reused, new pet profile created under same owner | 🟡 (create_pet_profile reuses existing owner by name match — works, untested explicitly) |
| RC-3 | Returning customer | Ask what's on file | Nothing specific | What the business has recorded | Wants to verify/update details | "What do you have on file for Max?" | ⬜ not implemented |
| RC-4 | Returning customer | Update pet info | Old info is stale | — | Pet's medical situation changed | Update medical_notes on existing profile | ⬜ no update tool exists |
| RC-5 | Returning customer | Ask before booking | — | — | "Is Max's file still current?" before committing | Same as RC-3 | ⬜ |

**Gap analysis**: This is the **single biggest real gap** in the whole system. Every tool we have creates or reads — nothing *updates* an existing profile. A returning customer whose pet's medical situation changed has no path forward except a brand-new profile-style conversation, which doesn't fit since `lookup_pet_profile` will find the existing one first. Worth flagging explicitly in the written note.

---

## Booking

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| BK-1 | Any | Standard single-pet booking | Full details | — | Needs boarding | Confirmed booking + care sheet | ✅ |
| BK-2 | Owner of two pets | Book both together | Both pets' details | — | Traveling with both | — | ⬜ explicitly out of scope (documented) |
| BK-3 | Any | Book far in advance | Dates months out | — | Planning ahead | Same flow, no date-distance restriction currently | ✅ (untested for very distant dates specifically) |
| BK-4 | Emergency customer | Book same-day | Pet's basics, stressed | May not have vaccine docs handy | Sudden need (family emergency, etc.) | Agent still requires the same checks — no "emergency bypass" | 🟡 (correctly still enforces checks; tone should be extra calm, not yet tuned specifically) |
| BK-5 | Any | Book, then immediately ask a question | — | — | "Book Max March 10-15, also what should I bring?" | Both handled in one exchange | ⬜ mixed-intent-in-one-message not explicitly handled — FAQ/booking routing picks one path per turn |

**Gap analysis**: BK-5 is a real, likely-common pattern (one message, two intents) that the current single-path-per-turn routing doesn't handle gracefully — it'll pick either FAQ or booking, not both.

---

## Availability

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| AV-1 | Any | Check space before committing | Desired dates | — | Wants to know before deciding | Runs check_capacity, reports honestly | ✅ |
| AV-2 | Any | Check space, no booking intent | Dates | — | Just curious, might book elsewhere too | Same capacity check, doesn't force a booking | 🟡 (capacity check only currently runs inside the booking flow, not standalone) |
| AV-3 | Any | Asks for alternative if full | — | — | First choice unavailable | find_next_available_window offers a real alternative | ✅ |

---

## Pet Information

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| PI-1 | First-time owner | Provide pet info | Name, species | Breed, age, weight | Doesn't know these aren't required | Agent never asks for breed/age/weight — no friction | ✅ (by design — these were never required fields) |
| PI-2 | Any | Doesn't know dog's size category | Species | Small/medium/large | Never measured formally | Defaults to large_dog_area safely, no block | ✅ |
| PI-3 | Rescue adopter | Provide temperament info | Limited history | Full behavioral history | Pet is newly adopted, still learning its personality | Captured if volunteered, not forced | 🟡 (captured opportunistically, not explicitly asked) |
| PI-4 | Talkative owner | Volunteers lots of extra info | Everything, unprompted | — | Wants staff to really know their pet | Agent extracts relevant facts, doesn't choke on extra detail | 🟡 untested with genuinely long rambling input |

---

## Owner Information

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| OI-1 | Any | Provide own name | Own name | — | Standard intake | Captured | ✅ |
| OI-2 | Family member | Booking on behalf of pet's actual owner | Pet's info | Whether their name or the pet owner's name should go on file | Parent booking for a family pet, sibling helping out | Ambiguous — system takes whatever name is given at face value | ⬜ no concept of "booking on behalf of" |
| OI-3 | Any | Provide emergency contact | — | — | — | — | ⬜ not currently collected at all |

**Gap analysis**: Emergency contact exists as a DB column but is never asked for or populated by the agent — a real, silent gap.

---

## Vaccinations

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| VX-1 | Existing customer | Vaccines on file, all valid | — | — | Standard booking | Silent pass, no issue surfaced | ✅ |
| VX-2 | Existing customer | Vaccine expiring mid-stay | — | — | Booking spans an expiry date | Flagged clearly, loop-back | ✅ |
| VX-3 | New customer | No vaccine records exist yet | May know their pet is vaccinated | System has nothing on file | First-time booking | Pending status + drop-off reminder, not a hard block | ✅ |
| VX-4 | First-time owner | Doesn't know what vaccines are required | Nothing about vaccines | Rabies/bordetella/FVRCP requirements | Never boarded before | Agent explains what's required and why | ✅ (FAQ node covers this) |
| VX-5 | Curious owner | Asks what a vaccine term means | — | What "bordetella" means | Saw the term, doesn't recognize it | Plain-language explanation | ✅ (FAQ node) |

---

## Medication

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| MD-1 | Owner of pet on medication | Communicate medication needs | Medication name, schedule | — | Pet needs meds during stay | Captured in medical_notes, appears on care sheet | 🟡 (works if volunteered; no dedicated medication-collection flow) |
| MD-2 | Owner unsure of exact medication name | Communicate as best they can | "A pink pill twice a day" | Actual drug name | Doesn't manage the pet's meds day-to-day | Agent should capture description as-is, flag for staff to confirm | ⬜ no explicit handling — would be captured as free text, not specially flagged |
| MD-3 | Any | Asks if staff can administer medication | — | — | Considering boarding, needs reassurance | FAQ answer | ✅ |

---

## Care Instructions

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| CI-1 | Any | Communicate feeding routine | Routine | — | Wants consistency during stay | Captured in care sheet if volunteered | 🟡 |
| CI-2 | Any | Communicate behavioral quirks | Pet's quirks | — | Wants staff prepared | Captured in temperament_notes if volunteered | 🟡 |
| CI-3 | Nervous owner | Wants reassurance pet will be looked after | — | — | Anxious about leaving pet | Warm, reassuring tone; no specific "reassurance mode" built | 🟡 tone guidance added, not a distinct flow |

---

## Booking Changes

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| BC-1 | Any | Change dates on existing booking | Booking exists | — | Plans changed | — | ⬜ no modify-booking tool exists |
| BC-2 | Any | Add a note to existing booking | — | — | Forgot to mention something | — | ⬜ |
| BC-3 | Any | Change pickup person | — | — | Someone else picking up | — | ⬜ |

**Gap analysis**: This entire category is unbuilt. Every booking is create-only — there's no modify path at all. Real, honest gap; worth naming explicitly.

---

## Booking Cancellation

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| BX-1 | Any | Cancel a booking | — | — | Trip cancelled | — | ⬜ no cancellation tool exists |
| BX-2 | Any | Ask about cancellation policy first | — | — | Deciding whether to book | FAQ answers the policy question | ✅ (policy explainable; actual cancellation action not) |

---

## Booking Questions (pre-decision)

| ID | Persona | Goal | Knows | Doesn't Know | Why Contacting | Expected Outcome | Status |
|---|---|---|---|---|---|---|---|
| BQ-1 | Comparison shopper | Gathering info across businesses | — | — | Deciding where to book | FAQ answers build confidence, no pressure | ✅ |
| BQ-2 | Any | "What happens if my pet gets sick?" | — | — | Wants reassurance before committing | FAQ answer | ✅ |

---

## FAQs (never become a booking)

| ID | Question type | Status |
|---|---|---|
| FAQ-1 | Hours | ✅ |
| FAQ-2 | What to bring | ✅ |
| FAQ-3 | Cancellation policy | ✅ |
| FAQ-4 | Accepted pets | ✅ |
| FAQ-5 | Exercise/routine | ✅ |
| FAQ-6 | Pricing | ⬜ no pricing information exists in the system at all |

---

## Educational Conversations

| ID | Scenario | Status |
|---|---|---|
| ED-1 | "I've never owned a dog before" | 🟡 tone guidance added; no dedicated onboarding script |
| ED-2 | "What does boarding even involve?" | ✅ FAQ can answer generally |
| ED-3 | "What is bordetella?" | ✅ |
| ED-4 | "What should I bring?" | ✅ |

---

## Special Situations

| ID | Scenario | Status |
|---|---|---|
| SS-1 | Recently adopted pet, no history | 🟡 profile creation works; no special "adoption" framing |
| SS-2 | Elderly pet, may need extra care mentioned | 🟡 captured if volunteered, not asked |
| SS-3 | Multiple owners on one account | ⬜ single owner_name field, no concept of co-owners |
| SS-4 | Pet picked up by someone other than the booking owner | ⬜ not modeled |
| SS-5 | Two pets with the same name (different owners, or same owner) | ✅ handled — see disambiguation fix below |
| SS-6 | Nervous first-time boarder (owner anxiety, not pet's) | 🟡 tone guidance only |

---

## Human Behaviour

| ID | Behavior | Status |
|---|---|---|
| HB-1 | Corrects themselves mid-conversation ("actually, the 15th not the 10th") | 🟡 structurally should work (parse_intake re-parses full history each turn) — not explicitly tested |
| HB-2 | Answers one detail per message across many turns | ✅ — this is exactly what the multi-turn state merging was built and tested for |
| HB-3 | Provides everything in one message | ✅ tested (all 3 core scenarios do this) |
| HB-4 | Sends a huge rambling paragraph | 🟡 untested specifically, likely works since parse_intake uses structured extraction |
| HB-5 | Returns to the conversation after time has passed | ✅ — real Postgres-backed memory, tested with multi-turn scenario |

---

## Unknown Information

| ID | Missing field | System behavior | Status |
|---|---|---|---|
| UI-1 | Breed | Never asked, never required | ✅ by design |
| UI-2 | Age/birthday | Never asked, never required | ✅ by design |
| UI-3 | Size category | Optional, defaults safely | ✅ |
| UI-4 | Vaccination dates (new customer) | Handled via pending status + drop-off reminder | ✅ |
| UI-5 | Veterinarian info | Never collected at all | ⬜ (not in schema) |
| UI-6 | Emergency contact | Column exists, never populated | ⬜ real gap |

---

## Honest Summary — what changed in this pass vs. what's still open

**Built and tested this session**: FAQ/educational capability (grounded, hallucination-resistant), same-name pet disambiguation, natural tone guidance for varying customer styles.

**Real gaps confirmed by this catalog, not yet built** (candidates for "what I'd build next"):
1. **No update path for existing profiles** (RC-3, RC-4) — biggest single gap
2. **No booking modification or cancellation tools** (BC-1–3, BX-1) — entirely unbuilt category
3. **Emergency contact never collected** despite existing in the schema (OI-3, UI-6)
4. **Mixed single-message intent** (booking + question together) not handled (BK-5)
5. **No pricing information anywhere in the system** (FAQ-6)
6. **No "booking on behalf of someone else"** concept (OI-2, SS-3, SS-4)

These six are the honest, specific list for your written note's "what I'd build next" — each one is real, each one is scoped, and none of them were invented for this exercise.