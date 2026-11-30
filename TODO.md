# TODO: Uzupełnienie `group_name` dla `190` mechanik w `mechanics` (pod Koło Mechanik BGG)

W bazie masz `190` mechanik i wszystkie mają `group_name = NULL`. Limit w modelu `backend/app/models/game.py` to `String(50)` — nazwy grup nie mogą przekraczać 50 znaków.

## Co zrobić
1. Stwórz nowy skrypt, np. `backend/app/scripts/seed_mechanic_groups.py`, ze słownikiem/regułami przypisującymi każdą ze `190` mechanik z BGG do jednej z **8–10 czytelnych rodzin** na wykres radarowy, np.:
   - **Worker Placement & Actions** (*Worker Placement...*, *Action Points*, *Action Drafting*, *Action Queue*, *Action Retrieval*, *Rondel*, *Follow*, *Simultaneous Action Selection*)
   - **Cards & Deck Building** (*Hand Management*, *Deck, Bag, and Pool Building*, *Deck Construction*, *Closed Drafting*, *Open Drafting*, *Multi-Use Cards*, *Trick-taking*, *Melding and Splaying*, *Contracts*)
   - **Area Control & Conflict** (*Area Majority / Influence*, *Area Movement*, *Area-Impulse*, *Zone of Control*, *Take That*, *Command Cards*, *Card Play Conflict Resolution*, *King of the Hill*, *Tug of War*)
   - **Economy, Auction & Market** (wszystkie *Auction...*, *Market*, *Trading*, *Income*, *Investment*, *Commodity Speculation*, *Stock Holding*, *Loans*, *Bribery*, *Delayed Purchase*)
   - **Dice, Luck & Push Your Luck** (*Dice Rolling*, *Die Icon Resolution*, *Different Dice Movement*, *Re-rolling and Locking*, *Push Your Luck*, *Random Production*, *Chit-Pull System*, *Stat Check Resolution*, *Critical Hits and Failures*)
   - **Movement, Grid & Tiles** (*Tile Placement*, *Grid Movement*, *Grid Coverage*, *Hexagon Grid*, *Square Grid*, *Modular Board*, *Point to Point Movement*, *Network and Route Building*, *Connections*, *Pick-up and Deliver*, *Race*, *Measurement Movement*)
   - **Engine & Set Collection** (*Set Collection*, *Pattern Building*, *Pattern Recognition*, *Matching*, *Enclosure*, *Tech Trees / Tech Tracks*, *Automatic Resource Growth*, *End Game Bonuses*, *Resource Queue*)
   - **Coop, Solo & Narrative** (*Cooperative Game*, *Semi-Cooperative Game*, *Solo / Solitaire Game*, *Scenario / Mission / Campaign Game*, *Legacy Game*, *Narrative Choice / Paragraph*, *Storytelling*, *Events*, *Role Playing*)
   - **Social, Bluff & Deduction** (*Deduction*, *Hidden Roles*, *Traitor Game*, *Betting and Bluffing*, *Negotiation*, *Voting*, *Player Elimination*, *Communication Limits*, *Hidden Movement*, *Targeted Clues*, *Acting*, *Singing*)
   - **Turn Order, Timing & Dexterity** (wszystkie *Turn Order: ...*, *Variable Player Powers*, *Variable Phase Order*, *Variable Set-up*, *Victory Points as a Resource*, *Catch the Leader*, *Real-Time*, *Flicking*, *Stacking and Balancing*, *Memory*)

## Logika skryptu
- Połącz się przez `AsyncSessionLocal`, pobierz wszystkie rekordy `Mechanic`, dla każdego wyznacz grupę (dokładne dopasowanie z mapy + ewentualnie reguła po prefiksie dla `Auction` i `Turn Order:`), przypisz do `mechanic.group_name` i zapisz przez `commit()`.
- Na końcu skryptu dodaj asercję / wydruk kontrolny: wypisz listę mechanik, którym nic nie dopasowano (cel: **0 nieprzypisanych na 190**!), oraz sprawdź długość nazw grup (`<= 50`).
- Pamiętaj też na przyszłość: przy dynamicznym dodawaniu gry po linku BGG nowa mechanika spoza obecnych `190` powinna dostawać domyślne `"Other"`, żeby nie psuć wykresu.
