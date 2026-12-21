# Design assumptions

**Savanna Collection is fictional.** Its camps, internal systems and document formats are
invented for this portfolio project. They are assumptions, not knowledge of any real operator.

| Area | Assumption |
|---|---|
| Portfolio | 6 camps/lodges in northern Tanzania: Kopje (Serengeti), Migration (southern Serengeti, open Dec-Mar), Baobab and Swamp (Tarangire; Swamp closed Apr-May), Crater Lodge (Ngorongoro), River (Mara, closed mid-Mar to May). |
| Seasons | Same calendar for all camps: green season, long rains (low), shoulder, dry season (high), short rains, festive (peak). |
| Rooms | Tented camps: classic tent (2+1), family tent (2+3), suite (2+0); the lodge mirrors this with rooms/cottages. Cots allowed in classic and family units. |
| Activities | Balloon safari min. age 7, walking safari min. age 16, night drive min. age 12; game drives and crater descent without age limit. |
| Sales channels | Direct; travel agent (rack rate minus 20 % commission); DMC (net rate); promotion. |
| Booking flow | Customer emails arrive in a shared inbox; a reservations agent validates every extracted request before anything happens. |
| Operations | Each camp has department mailboxes (`fnb@`, `housekeeping@`, ...) on a `.test` domain; work is tracked as tasks per department and camp. |
| PMS / accounting / payments | Invented formats (CSV drop folder, XLSX/XML, paginated JSON API) introduced in phase 4. |
| Health data | Allergy information is needed by F&B shortly before and during the stay only; housekeeping and activities only need to know that a dietary requirement exists. |
| People data | Every person, email and booking is synthetic (Faker + templates). Email domains use `example.org/.net/.com`. |
