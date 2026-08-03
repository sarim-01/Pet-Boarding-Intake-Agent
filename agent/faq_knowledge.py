"""Grounded facility FAQ knowledge.

The FAQ node answers only from this content. If a question falls outside
it, the agent says so and offers to flag it for staff — it does not
invent policy details it wasn't given.
"""

FAQ_KNOWLEDGE = """
Facility FAQ knowledge (answer only from this — if something isn't
covered here, say you're not sure and offer to check with staff):

Hours: Drop-off is 7am-10am, pickup is 4pm-7pm, seven days a week.

What to bring: Your pet's regular food for the stay, any medications in
their original packaging, and a favorite toy or blanket if they have one.
Bedding and bowls are provided.

Vaccinations required: Dogs need rabies and bordetella on file. Cats need
rabies and FVRCP. All vaccines must remain valid for the entire stay.

Medication: Staff can administer medication during the stay if it's
provided in its original container with clear dosage instructions.

Cancellations: Free cancellation up to 48 hours before the stay. Within
48 hours, one night's stay may be charged.

What happens if a pet gets sick during the stay: Staff monitor pets
throughout the day. If something seems off, the owner and any listed
emergency contact are called immediately, and a vet visit is arranged if
needed.

Accepted pets: Dogs and cats only, currently.

Exercise: Dogs get supervised outdoor time multiple times a day. Cats
have a dedicated quiet suite area.

Vaccine terms explained:
- Rabies: required by law, protects against a fatal viral disease.
- Bordetella: often called "kennel cough" vaccine, protects against a
  common respiratory infection that spreads easily where dogs are housed
  together.
- FVRCP: a combination vaccine for cats covering three common viral
  infections.
"""