import asyncio
from collections import Counter

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.game import Mechanic

GROUP_TO_MECHANICS: dict[str, tuple[str, ...]] = {
    "Worker Placement & Actions": (
        "Action / Event",
        "Action Drafting",
        "Action Points",
        "Action Queue",
        "Action Retrieval",
        "Advantage Token",
        "Expiring Actions",
        "Follow",
        "Interrupts",
        "Once-Per-Game Abilities",
        "Passed Action Token",
        "Rondel",
        "Simultaneous Action Selection",
        "Worker Placement",
        "Worker Placement, Different Worker Types",
        "Worker Placement with Dice Workers",
    ),
    "Cards & Deck Building": (
        "Closed Drafting",
        "Command Cards",
        "Contracts",
        "Deck Construction",
        "Deck, Bag, and Pool Building",
        "Drawing",
        "Hand Management",
        "I Cut, You Choose",
        "Ladder Climbing",
        "Matching",
        "Melding and Splaying",
        "Move Through Deck",
        "Multi-Use Cards",
        "Open Drafting",
        "Ordering",
        "Trick-taking",
    ),
    "Area Control & Conflict": (
        "Alliances",
        "Area Majority / Influence",
        "Area Movement",
        "Area-Impulse",
        "Campaign / Battle Card Driven",
        "Card Play Conflict Resolution",
        "Chit-Pull System",
        "Cube Tower",
        "Force Commitment",
        "Kill Steal",
        "King of the Hill",
        "Lane Battler",
        "Line of Sight",
        "Minimap Resolution",
        "Neighbor Scope",
        "Ownership",
        "Physical Removal",
        "Ratio / Combat Results Table",
        "Secret Unit Deployment",
        "Static Capture",
        "Take That",
        "Tug of War",
        "Zone of Control",
    ),
    "Economy, Auction & Market": (
        "Bids As Wagers",
        "Bribery",
        "Closed Economy Auction",
        "Commodity Speculation",
        "Constrained Bidding",
        "Delayed Purchase",
        "Income",
        "Increase Value of Unchosen Resources",
        "Investment",
        "Loans",
        "Market",
        "Predictive Bid",
        "Selection Order Bid",
        "Stock Holding",
        "Trading",
    ),
    "Dice, Luck & Push Your Luck": (
        "Critical Hits and Failures",
        "Dice Rolling",
        "Die Icon Resolution",
        "Different Dice Movement",
        "Push Your Luck",
        "Random Production",
        "Re-rolling and Locking",
        "Rock-Paper-Scissors",
        "Roll / Spin and Move",
        "Stat Check Resolution",
    ),
    "Movement, Grid & Tiles": (
        "Connections",
        "Crayon Rail System",
        "Enclosure",
        "Facing",
        "Grid Coverage",
        "Grid Movement",
        "Hexagon Grid",
        "Impulse Movement",
        "Layering",
        "Line Drawing",
        "Map Addition",
        "Map Deformation",
        "Map Reduction",
        "Measurement Movement",
        "Modular Board",
        "Movement Points",
        "Movement Template",
        "Moving Multiple Units",
        "Multiple Maps",
        "Network and Route Building",
        "Pattern Movement",
        "Pick-up and Deliver",
        "Pieces as Map",
        "Point to Point Movement",
        "Race",
        "Relative Movement",
        "Resource to Move",
        "Square Grid",
        "Three Dimensional Movement",
        "Tile Placement",
        "Track Movement",
    ),
    "Engine & Set Collection": (
        "Algorithmic Resolution",
        "Automatic Resource Growth",
        "Bias",
        "Chaining",
        "Elapsed Real Time Ending",
        "End Game Bonuses",
        "Finale Ending",
        "Highest-Lowest Scoring",
        "Induction",
        "Mancala",
        "Order Counters",
        "Pattern Building",
        "Pattern Recognition",
        "Resource Queue",
        "Score-and-Reset Game",
        "Set Collection",
        "Sudden Death Ending",
        "Tags",
        "Tech Trees / Tech Tracks",
        "Victory Points as a Resource",
    ),
    "Coop, Solo & Narrative": (
        "Cooperative Game",
        "Events",
        "Legacy Game",
        "Narrative Choice / Paragraph",
        "Retirement",
        "Role Playing",
        "Scenario / Mission / Campaign Game",
        "Semi-Cooperative Game",
        "Simulation",
        "Single Loser Game",
        "Single Play",
        "Solo / Solitaire Game",
        "Storytelling",
        "Team-Based Game",
    ),
    "Social, Bluff & Deduction": (
        "Acting",
        "Betting and Bluffing",
        "Bingo",
        "Communication Limits",
        "Deduction",
        "Hidden Movement",
        "Hidden Roles",
        "Hidden Victory Points",
        "Hot Potato",
        "Negotiation",
        "Paper-and-Pencil",
        "Player Elimination",
        "Player Judge",
        "Prisoner's Dilemma",
        "Questions and Answers",
        "Roles with Asymmetric Information",
        "Singing",
        "Targeted Clues",
        "Traitor Game",
        "Visual Restriction",
        "Voting",
    ),
    "Turn Order, Timing & Dexterity": (
        "Action Timer",
        "Catch the Leader",
        "Flicking",
        "Handicaps",
        "Lose a Turn",
        "Memory",
        "Programmed Movement",
        "Real-Time",
        "Slide / Push",
        "Speed Matching",
        "Stacking and Balancing",
        "Spelling",
        "Variable Phase Order",
        "Variable Player Powers",
        "Variable Set-up",
    ),
}

MECHANIC_TO_GROUP: dict[str, str] = {}
for group_name, mechanics in GROUP_TO_MECHANICS.items():
    if len(group_name) > 50:
        raise ValueError(f"Nazwa grupy przekracza 50 znaków: {group_name}")
    for mech_name in mechanics:
        if mech_name in MECHANIC_TO_GROUP:
            raise ValueError(f"Zduplikowana mechanika w mapowaniu: {mech_name}")
        MECHANIC_TO_GROUP[mech_name] = group_name


def resolve_mechanic_group(name: str, default: str | None = None) -> str | None:
    if name in MECHANIC_TO_GROUP:
        return MECHANIC_TO_GROUP[name]
    if name.startswith("Auction"):
        return "Economy, Auction & Market"
    if name.startswith("Turn Order:"):
        return "Turn Order, Timing & Dexterity"
    return default


async def seed_mechanic_groups() -> None:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Mechanic))
        mechanics = result.scalars().all()

        unmatched: list[str] = []
        group_counts: Counter[str] = Counter()

        for mech in mechanics:
            group = resolve_mechanic_group(mech.name)
            if group is None:
                unmatched.append(mech.name)
                continue
            mech.group_name = group
            group_counts[group] += 1

        if unmatched:
            print(f"[BŁĄD] Nieprzypisane mechaniki ({len(unmatched)}): {unmatched}")
            return

        await session.commit()
        print(f"[SUKCES] Zaktualizowano group_name dla {len(mechanics)}/{len(mechanics)} mechanik:")
        for group_name, count in group_counts.most_common():
            print(f"  - {group_name}: {count}")


if __name__ == "__main__":
    asyncio.run(seed_mechanic_groups())