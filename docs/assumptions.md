# Design assumptions

**Southern Cross Collection is fictional.** Its resorts (holiday centres, named *camps* in the code), internal systems and document formats are
invented for this portfolio project. They are assumptions, not knowledge of any real operator.

| Area | Assumption |
|---|---|
| Portfolio | 6 holiday resorts in Australia: Kookaburra Point (New South Wales), Mirrabook Gorge (New South Wales, open Dec-Mar), Boab and Swan Park (Western Australia; Swan Park closed Apr-May), Crater Lakes Resort (Queensland), Riverina (Murray River, closed mid-Mar to May). |
| Seasons | Same calendar for all camps: late summer, autumn (low), early winter, dry season (high), spring, festive (peak). |
| Rooms | Cabin resorts: classic cabin (2+1), family cabin (2+3), suite (2+0); the lakeside resort mirrors this with rooms/cottages. Cots allowed in classic and family units. |
| Activities | Balloon flight min. age 7, guided bushwalk min. age 16, night wildlife tour min. age 12; wildlife tours and the crater lake walk without age limit. |
| Sales channels | Direct; travel agent (rack rate minus 20 % commission); DMC (net rate); promotion. |
| Booking flow | Customer emails arrive in a shared inbox; a reservations agent validates every extracted request before anything happens. |
| Operations | Each camp has department mailboxes (`fnb@`, `housekeeping@`, ...) on a `.test` domain; work is tracked as tasks per department and camp. |
| PMS / accounting / payments | Invented formats (CSV drop folder, XLSX/XML, paginated JSON API) introduced in phase 4. |
| Health data | Allergy information is needed by F&B shortly before and during the stay only; housekeeping and activities only need to know that a dietary requirement exists. |
| People data | Every person, email and booking is synthetic (Faker + templates). Email domains use `example.org/.net/.com`. |
