# Throne of Blocks

**AI rulers. Rival dynasties. One endless Minecraft world.**

Throne of Blocks is a Minecraft world where AI-driven rulers build rival dynasties, driven by greed for land and power. They win over villages, raise armies, build castles block by block, make treaties and break them, take hostages, crown heirs, get betrayed, get exiled, and sometimes come back.

> Governments come and go. The world goes on.

This README has two parts:

- **[Part 1: The Project](#part-1-the-project)** explains what the world is and how it plays. No technical knowledge needed.
- **[Part 2: Implementation](#part-2-implementation)** explains how it is built: architecture, hardware budget, data, and roadmap. Future development sessions should treat Part 2, especially the [hard budgets](#13-hard-resource-budgets), as binding.

---

## Table of contents

**Part 1: The Project**
1. [The idea](#1-the-idea)
2. [The people of the world](#2-the-people-of-the-world)
3. [Villages, trust, and followers](#3-villages-trust-and-followers)
4. [Building a kingdom](#4-building-a-kingdom)
5. [Ranks, gear, colors, and banners](#5-ranks-gear-colors-and-banners)
6. [War and politics](#6-war-and-politics)
7. [Thrones: succession, revolution, and comebacks](#7-thrones-succession-revolution-and-comebacks)
8. [Power: the scoreboard](#8-power-the-scoreboard)
9. [Who gets to think](#9-who-gets-to-think)
10. [Keeping the world dramatic](#10-keeping-the-world-dramatic)
11. [The dashboard](#11-the-dashboard)

**Part 2: Implementation**

12. [Target machine](#12-target-machine)
13. [Hard resource budgets](#13-hard-resource-budgets)
14. [Architecture](#14-architecture)
15. [The game side: our Fabric mod](#15-the-game-side-our-fabric-mod)
16. [The brain side: Python](#16-the-brain-side-python)
17. [The model](#17-the-model)
18. [Memory and retrieval](#18-memory-and-retrieval)
19. [Bridge protocol](#19-bridge-protocol)
20. [Data model](#20-data-model)
21. [Tuning values](#21-tuning-values)
22. [Game and client settings](#22-game-and-client-settings)
23. [Repository layout](#23-repository-layout)
24. [Roadmap](#24-roadmap)
25. [To verify on the target machine](#25-to-verify-on-the-target-machine)
26. [Rejected options](#26-rejected-options)
27. [Notes for future development sessions](#27-notes-for-future-development-sessions)

---

# Part 1: The Project

## 1. The idea

Five AI rulers start in the same Minecraft world with nothing. Each wants land and power, and each sees the others as rivals. They explore, find villages, earn the trust of villagers, and turn those villagers into workers, soldiers, and subjects. Over time, settlements grow into kingdoms, kingdoms collide, and the world fills with wars, alliances, betrayals, and collapses.

**What the project shows:** how AI agents behave in positions of power. How do they build and manage a civilization, and how do they handle threats to it on their own?

Some of the questions it answers:

- When a crisis hits, does a ruler **save the dynasty or save their own neck**?
- Does a ruler **name an heir** to secure the dynasty, or stay **heirless** so no ambitious successor betrays them?
- Do strong kingdoms keep getting stronger, or do they overreach and fall?
- Do rulers keep the war rules they write?

**The world never ends.** Dynasties rise and fall; the world itself keeps going. If every dynasty falls, new ones rise from exiled claimants, rebels, or ambitious generals.

**How it starts.** The five founders spawn with nothing in hand, about 200 blocks apart on the corners of a pentagon placed at a random spot in the world (random rotation, corners nudged up to ~30 blocks, moved to the nearest safe land if they land in ocean, lava, or on a cliff). There is no peace rule; the distance and the rulers' own sense make them build first. If two rulers reach the same village, they compete through tactics and manipulation, or ally and build together, and maybe one betrays the other later. If a founder dies before building anything, with no successor and nothing to leave a power vacuum, a fresh character with no memories takes that slot.

**The world:** the Overworld and the Nether are in play (rulers can send miners for netherite); the End is not. Hostile mobs spawn at a normal, balanced rate: enough to feel alive, not enough to lag the game.

**You watch it live** in spectator mode (you never play in the world), and a dashboard shows the full story, including the secrets the rulers keep from each other.

## 2. The people of the world

| Who | What they are |
|---|---|
| **Rulers** | The heads of dynasties. They play Minecraft like real players: explore, mine, craft, trade, fight. They make the big decisions. |
| **Council** | Wise men, generals, partners, and heirs. Always present in the world, doing their duties. When a ruler holds a war council or discusses policy, they speak and argue with their own minds and ambitions. |
| **Knights and soldiers** | The dynasty's armed forces. They guard, patrol, follow commanders, and fight. |
| **Villagers** | Ordinary people. They start neutral. Rulers can win them over, and loyal villagers become workers, farmers, and subjects. |

Every important character has their own **personality, memories, grudges, and ambitions**. A general may be loyal for years and then sell out his king. An heir may get tired of waiting.

**Rulers start from scratch.** No map, no allies, no gear. They know how Minecraft works (crafting, ores, the Nether) the way a new player who read a guide would, and they get better through experience.

**Everyone is competent from minute one.** Every character already knows the unwritten rules of survival: light up tunnels, seal off lava, never dig straight down, watch out for falling gravel, carry food and tools, fight or flee mobs. Characters differ in **skill** (an experienced miner works faster and plans better mines) and **personality** (a reckless general takes risky shortcuts, a cautious one over-prepares), and they learn from their mistakes. Nobody plays like a clueless first-timer.

## 3. Villages, trust, and followers

Each villager has a **trust score** toward each dynasty, from **−100 to +100**. Everyone starts at 0.

| Action | Trust change |
|---|---|
| Protecting a villager from mobs or raiders | +12 |
| Helping build or defend the village | +10 |
| Gift of food | +6 |
| Trade | +4 |
| Theft | −6 |
| Destroying property | −8 |
| Hitting a villager | −10 |
| Killing a villager | −25 for witnesses, −10 for the whole village |

| Trust level | What happens |
|---|---|
| **+30** | The villager **follows** the ruler and becomes a worker or subject |
| **+60** | **Loyal:** works harder, defends the dynasty |
| **−25** | **Unhappy:** slacks off, may steal from the stockpile or desert |
| **Region average below −50** | **Revolt risk** |

**Mistakes are forgivable.** Trust slowly drifts back toward 0 (about 2 points per Minecraft day), so old crimes fade. A single theft can be made up with one or two good acts. **Patterns are punished:** repeat offenses within a few days hit twice as hard.

**Workers work on their own.** A ruler gives an aim once ("20 workers, mine stone in the east quarry until we have 4,000"), and the workers go: walk to the quarry, mine, carry stone to the stockpile, eat when hungry, shelter at night, flee or fight if attacked. They report back only when something happens: the aim is done, the quarry is raided, someone died.

**Workers go out prepared, and carry what they can.** Before a job, each worker takes food, the right tools (with spares for long jobs), torches, a few blocks for sealing lava or bridging gaps, and armor if the area is dangerous. All of it really comes out of the dynasty's stockpile; no stock, no expedition. Workers have a full player-sized inventory. At a mine, miners dump everything into one large **mine chest** (a storage block of many chests). When a miner walks back depends on the situation: how far the walk is, how full its inventory is, and how long haulers are waiting. **Haulers** carry from the mine chest to wherever material is needed. At a build site, chests sit **next to the part being built right now** and move along as the work moves, so builders never walk far. Not everything passes through one place; only surplus goes to long-term storage.

**Logistics upgrade over time:** haulers on foot → haulers on animals (horses, donkeys, mules, llamas) → rails → powered rails → multi-lane rail networks, or anything else a dynasty comes up with. Distance and transport decide how productive a mine really is.

**Kingdoms feel huge without melting the laptop.** Only villagers near rulers or the human player exist as real characters. Far-away villagers are kept as records (name, trust, job, loyalty) and reappear exactly as they were when someone comes close.

**Populations grow, if the ruler plans for it.** Won-over and conquered villagers breed and raise children. Every birth needs a **free bed**, a **food surplus**, and **room** in the town. **If the dynasty wants to grow but lacks workers** for its planned jobs, growth is boosted: **every couple has a baby about every 5 minutes** (while trust is high), so growth **compounds** (10 couples, 10 babies per 5 minutes); otherwise it is normal (about 60 minutes per couple). Children take about 20 minutes to grow up, so a population roughly doubles every 15–20 minutes while beds, food, and room allow, and 20 villagers can become 1,000 in about two hours. **Jobs decide the speed; beds, food, and room set the ceiling.** War deaths open a worker gap and free beds, so a dynasty that still has food recovers quickly; one that also lost farms and homes recovers slowly. When a dynasty needs workers but lacks the resources, the ruler gets a clear report and decides: build housing and farms first, push on understaffed, trade or raid for food, or capture villagers. The code never decides for them.

**No population black holes.** Beds and room are hard gates, and when a town gets crowded, new villagers settle a hamlet or a new settlement on the dynasty's land instead of piling up. Every Minecraft day the ruler sees a short population report and sets a policy:

- **Grow:** build housing, expand food production, add beds
- **Stable:** keep beds and food matched to the current population
- **Limit:** stop adding beds and put workers on other jobs

Bad planning has consequences: neglected basics (a food deficit or villagers without beds) make trust drift down slowly (−1 per Minecraft day for affected villagers) until fixed; this never triggers a revolt on its own. More people than food means hunger, unrest, and revolt risk; overcrowding raises the chance of plague; too few people means slow building and a weak army; idle workers grow unhappy.

## 4. Building a kingdom

Nothing appears by magic. Building takes time, materials, and labor, like real construction:

1. **Plan.** A ruler (or a council architect) decides what to build and where: "a castle on the hill, walls along the river."
2. **Gather.** The plan has a material bill (for example 4,000 stone bricks, 800 spruce logs). Workers mine, chop, and haul until the stockpile covers it.
3. **Build.** Workers place the structure block by block from the stockpile. If materials run out, building stops. If raiders burn the lumber yard, the castle stalls.

A dynasty with more loyal workers builds faster. A revolt halts construction. Kingdoms visibly grow over days, which makes for great timelapses.

**One honest speed.** Every worker mines or places about **one block every 2 seconds**, whether you are watching or not. There are no hidden speed multipliers. With a few hundred workers that is fast enough: a dynasty with around 300 workers can raise a big walled city in roughly **8–10 hours** of running. Ores are slow to collect only because they are rare.

**Thousands of civilians build together.** Workers near a ruler or the human player are visible, mining and placing blocks in front of you. Workers far away keep working at the same pace, and when you return to a far-off site you see everything they built while you were gone.

**The world always matches the books.** Every job has a real place: a quarry is a specific area of real blocks, a construction site is a specific plan. Workers mine real blocks with Minecraft's real rules: stone drops cobblestone, iron needs a stone pickaxe or better, and dirt never turns into stone. Every block is checked right before it is mined, in case something changed. Mine a million stone and there is a real million-block hole in the world. If a dynasty's chest holds 50 stacks of stone from a quarry, that quarry really is hollowed out. Nothing is wasted: every mined block ends up in an inventory, a chest, the stockpile, or a spoil heap.

**Resources come from where they really are.** Workers use the nearest real source first and travel when they have to: deepslate means digging deep, glass means a trip to the sand. A dynasty in a dirt-and-forest region digs down, expands, trades, or builds with wood and mud brick, which is also how local cultures get their character. **Taking resources from another dynasty's land is allowed**, and a natural reason for war.

**Processing and farms.** Castles are not built from raw cobblestone. Dynasties build furnace rows, smokers, and workshops to turn raw material into stone bricks, glass, planks, and more, fuelled by whatever they choose: coal, charcoal, lava, dried kelp, bamboo. They can build farms for anything (trees, crops, sugar cane, bamboo, kelp, animals, and later even mob farms). **Farms are optional.** A trading nation might farm heavily and sell, a warlike one might raid instead, and a careless one might starve. It is their call.

**One castle that grows.** A dynasty doesn't tear down its castle at every stage. It starts with a **planned core** (a hall, a small tower, a palisade) placed with room to grow, then adds to it: more towers, stone walls replacing the palisade section by section, a gatehouse, new wings, a chapel, barracks, an outer ring. Old and new parts mix, so you can read a castle's history in its layers. At a big moment (great wealth, a major victory, a new ruler wanting a legacy), a dynasty can undertake **one grand renovation**: a huge central keep, a cathedral hall, a remade facade. That is the big visual leap, and a landmark in the dynasty's story.

**There is no upper limit, at any stage, anywhere.** If the agents can build a dynasty of 100 million blocks or more, they are allowed to; nothing in the code stops, rejects, or slows a build for being too big. The numbers below are only **typical pacing hints**, not caps, and they are set high: the inspiration pictures show whole mountain cities more than a thousand blocks across. Height counts as scale too: mountain cities and tall keeps can rise 100+ blocks, with spires above that.

**The only limits are floors**, set per building type, so nobody builds a 2×2 stone house and calls it a palace. A palace or keep needs a minimum footprint, height, and features (walls, towers, a roof, a throne hall). A house is never smaller than a real room with a door, a bed, and a window. A city needs a minimum number of buildings, streets, and walls before it counts as one. The quality pass (the box detector) enforces these floors and sends anything below them back to be regenerated. The exact floor sizes are set during M3 and confirmed with the owner.

| Stage (typical, not enforced) | Castle | Whole settlement |
|---|---|---|
| Founding | 2k–5k blocks, about 20×20 | 5k–10k blocks, about 50×50 |
| Early | 25k–60k, about 60×60 | 100k–250k, about 200×200 |
| Middle | 150k–400k, about 100×100 | 500k–1.5M, about 400×400 |
| Late | 500k–1.5M, about 150×150 | 2M–5M, about 800×800 |
| Grand renovation | +300k–1M and beyond, about 200×200 and beyond | 8M–20M, about 1,500×1,500, and with no upper end (100M+ is allowed) |

The real limits on huge builds are not rules but resources. 100M blocks is about 55,000 worker-hours: roughly 18 hours with 3,000 workers, or 5–6 hours with 10,000. Quarries must hollow out real land to supply it, rivals may object, and the laptop (world file size, frame rate) is measured in M0, not capped by design. The top tiers take 20+ hours at 300 workers, so those dynasties need **1,000 or more workers**. That is reachable: population compounds, and rulers can also recruit, conquer, or capture people. A city 1,500 blocks wide is wider than the render distance, so you fly over it to see all of it.

**Watch it happen.** Fly over any construction site in spectator mode and watch the workers build it live.

### Architecture and culture

The goal is magnificent, living settlements: castles, towns, and whole civilizations with real style. **Never a giant wooden box called a castle.**

**Every dynasty has its own architectural culture.** There are no fixed presets. At founding, each dynasty's style is drawn from its ruler's personality, its home biome, and chance: wall materials, textures, roof shapes and colors, tower shapes, window styles, ornament, how buildings cluster, and how they use the landscape. A proud, cruel king might build cold dark-stone fortresses with copper spires; a merchant king might build warm timber towns with red roofs and busy harbors. Each dynasty names its own style.

Seven starting culture families seed the styles, but they are **a starting point, not a limit**. Dynasties mix them freely (Nordic halls behind Mediterranean walls, dwarven stonework crowned with elven spires), and **new styles are invented** by borrowing from each other and combining ideas into something no family had. A new style gets its own name and can spread to allies, trade partners, and conquered lands:

| Family | Typical materials | Signature pieces |
|---|---|---|
| Desert | sandstone, smooth sandstone, gold accents | domes, minarets, arched courtyards, flat terraces |
| East Asian | dark wood, stone platforms, deepslate tiles, cherry trees | tiered curved roofs, gates, gardens |
| Nordic | spruce, dark oak, cobblestone, palisades | longhouses, steep layered roofs, carved gables |
| Dwarven | deepslate, stone, lanterns | fortresses carved into mountains, huge gates, rock terraces |
| Elven | pale stone, moss, vines, giant trees | slender spires, organic shapes, buildings woven into forest |
| Mediterranean | white blocks, terracotta roofs | clustered white towers, sea walls, harbors and docks |
| Nether | blackstone, basalt, crimson, lava | jagged spires, lava moats, glowing windows |

**Culture evolves:**
- Architects invent new features over time.
- Allies and trading partners borrow ideas from each other.
- Conquerors can reuse, repair, or rebuild the remains of fallen dynasties, so cities become layered with history.
- Wealth upgrades materials: early halls in wood and cobble, later keeps in fine stone, copper, and stained glass.

**Settlements, not just castles.** Dynasties grow whole places: a castle and walls, a dense town with varied houses climbing the terrain, markets and workshops, roads out to farms and windmills, bridges, moats, outposts, and watchtowers. Places get names, victories get monuments, and dynasties build sites for their ceremonies.

**Interiors come later:** throne rooms for coronations, great halls for feasts, war rooms for councils, dungeons and real jail cells for captives, libraries.

**Inspiration.** The quality target comes from builds the owner chose as references: a Gothic cliff-top castle with dark spires and lit curtain walls, a half-timbered hilltop castle with red roofs and terraced farms, a dense stone-and-timber city climbing a hillside, a walled town with towers and banners surrounded by roads and fields, and a moated castle with an arched stone bridge, plus concept boards covering the seven culture families, castle parts, growth stages, and interiors. These are **not copied** and are not templates. They are the vocabulary and the bar for style, scale, and life. Three later references raised the bar for scale and quality: a green-roofed keep on a rocky hilltop with terraced town walls and a long arched bridge across a valley, a pale-stone city climbing a snowy mountain with golden spires, a very long outer wall with gatehouses, and terraced farmland below, and a painted fantasy castle with a crowned emblem over the gate, banners down the walls, and a waterfall under the cliff.

## 5. Ranks, gear, colors, and banners

**Rank shows in the armor:**

| Rank | Armor |
|---|---|
| Ruler | Full netherite with dynasty-colored trims |
| Wise men and council | Plain netherite or diamond |
| Knights | Iron |
| Soldiers | Chainmail or iron |
| Workers | None or leather |

**Everything is earned, nothing is handed out.** Armor is crafted from what the dynasty actually mined. A newly knighted soldier wears chainmail until the forge can make him iron. A poor dynasty's king may fight in diamond. Fallen soldiers drop their gear, so the winners loot it and the losers re-arm from scratch. You can tell how a dynasty is doing just by looking at its army.

**Trims are earned too.** Rulers know trims exist and how they work, but they have to find the smithing templates in the world, gather the materials, and forge the armor themselves. Wearing your colors becomes a sign that your dynasty has made it.

**Each dynasty has a color**, chosen at founding from Minecraft's real trim materials:

| Trim material | Color |
|---|---|
| Netherite | Dark gray |
| Diamond | Cyan |
| Emerald | Green |
| Gold | Yellow |
| Iron | Light gray |
| Copper | Orange |
| Redstone | Red |
| Lapis | Blue |
| Amethyst | Purple |
| Quartz | White |
| Resin | Orange-brown |

**No two dynasties share a color.** When a dynasty falls, its color becomes free for new dynasties.

**Each dynasty designs its own banner**, crafted in-game from real dyes and wool. **No two dynasties share a banner design.** Banners are planted on castles, borders, and captured land. When land changes hands, the conqueror's banner replaces the old one, on the map and in the world.

## 6. War and politics

**Wars are not decided by numbers alone.** If they were, the strongest dynasty would win forever. Battles are decided by:

- **Tactics:** flanking, ambushes, sieges, feigned retreats, night raids
- **Terrain:** walls, hills, rivers, and mountain passes favor defenders
- **Morale:** unloyal soldiers break early; losing a commander can rout an army
- **Surprise:** an unscouted attack hits hard
- **Supply:** armies eat; burn the enemy's food and you win without a fight
- **Intelligence:** spies, scouts, and leaks; wrong intel leads to bad decisions
- **Alliances:** two weak dynasties together can topple the strongest
- **Betrayal:** a bribed general can switch sides mid-battle

**Brakes on the strongest:**

- **Overextension:** more land means longer borders and slower orders
- **Conquered people revolt** if ruled harshly
- **Everyone fears the giant:** rival rulers unite against whoever is dominant

**Rulers only know what they have seen or heard.** They judge rivals the way real kings do: from what they saw, what spies report, and rumors. A secret attack plan stays secret unless there is a spy or a leak. Misjudging a rival is how bad wars start. **Spies and rumors arrive as random events**, triggered by auxiliary agents and the supervisor to add uncertainty.

**Battles match reality on and off screen.** Near a player or ruler they play out in real Minecraft; far away they are resolved off screen, and the results (casualties, broken walls, loot, captured land) really appear in the world.

**Diplomacy is physical**, like old kings: envoys and rulers travel in person to negotiate.

**What rulers can do to each other, entirely their own choice:**

- Raid villages and steal resources
- **Capture** rulers and important people
- Hold them as **hostages** for ransom or demands
- **Jail** them in cells the dynasty built (escapes are possible)
- **Exile** them from their territory (guards attack on sight if they return)
- **Execute** them
- **Enslave** captured villagers and soldiers and put them to work

**Slavery is allowed, with consequences.** Captives work, but their trust stays under a low ceiling, and they try to **escape** when guards are few. Free villagers see it, so trust in the ruler drops among them and revolt risk rises. A **slave revolt** is a rare but real event that can topple a dynasty built on forced labor. A ruler can also free slaves as a political move to win loyalty. Fast labor now, instability later: it is the ruler's choice.

**War rules exist, and get broken.** Rulers can draft treaties and rules of war ("no civilians killed"). Whether they keep them is up to them, like real leaders.

**Ceremonies are physical and only for the important:** coronations of rulers and senior staff, and funerals of kings, queens, and wise men. A grand stage fitting the event is built at normal speed but as fast as possible (many workers at once, minutes, not hours), and the characters gather there in the world.

**New dynasties** arise from random events (rebels, generals, claimants), not fixed conditions.

**Content line:** the AI minds have **no restrictions** on how far they go. They can plan and do anything the game's mechanics allow, and they may reach for the extremes of humanity: war, massacres, executions, hostage-taking, slavery, tyranny, betrayal. Nothing in the code tells them to be nice. The one exclusion is sexual violence, which is excluded entirely.

### Trade and economy

Dynasties trade with each other, even with ones they hate.

- **Deals are negotiated** by rulers or envoys in conversation ("200 iron for 500 wheat"). Both sides have to agree.
- **Goods really move.** Caravans carry them between stockpiles, later by cart or boat. **Caravans can be raided**, a classic cause of war.
- **Trade agreements** can be recurring ("50 coal every day") and can be broken.
- **Embargoes and trade wars:** a dynasty can refuse to trade or block a rival's routes.
- **Trading posts and markets** can be built at borders and in cities.
- **Rulers can also trade with ordinary villagers**, the normal Minecraft way.

**The economy emerges; nothing is priced in advance.**

- **Scarcity sets value.** A dynasty with no iron pays dearly for it.
- **Rulers decide what things are worth** in every deal, based on their needs and their memories ("Kade overcharged me last time").
- **Money can emerge.** Emeralds work naturally, or a dynasty can declare gold (or anything else) its currency, and others may or may not accept it.
- **Specialization:** a sea dynasty sells fish and kelp, a mountain dynasty sells stone and ore, and trade routes form between them.
- **Debts and tribute:** defeated dynasties can be forced to pay tribute; loans can be taken and defaulted on.
- **A rich trading nation can rival a military one**, since wealth counts heavily toward power.

## 7. Thrones: succession, revolution, and comebacks

**When a ruler dies:**

- If there is a named **heir**, the heir takes the throne, with their own personality and ambitions.
- If there is no heir, a **power vacuum** opens. Generals, partners, and council members may fight to the death, or negotiate and split the kingdom.
- If a dynasty is conquered with no one to continue it, it **falls**. Its land and people go to the conqueror or scatter, and its color is freed.

**Revolutions:** when trust in a region drops far enough, a revolt can break out. Its leader gets a mind of their own. A revolution **can succeed or fail.** If it succeeds, its leader may found a new dynasty.

**Internal betrayal:** council members are not furniture. Generals, heirs, and partners have their own ambitions and can plot, sell out their ruler, or seize the throne.

**Deposed rulers strike back.** A captured or exiled ruler becomes a **claimant**: they keep their memories, grudges, and dynasty identity. They can escape, bribe guards, rally old loyalists, unhappy villagers, and enemy dynasties ("help me retake my throne and the eastern lands are yours"), and march home. Soldiers of a disliked new ruler may defect to the returning king on sight. Like Napoleon returning from Elba, and like Waterloo, the comeback can also fail.

**Promotions are seamless.** When a council member becomes a ruler (an heir crowned, a general seizing power, a rebel founding a dynasty), they stay the same character with the same memories and grudges. They simply gain a ruler's full abilities, usually at a fitting moment like the coronation.

## 8. Power: the scoreboard

Every dynasty has a **power score**, recalculated every Minecraft day and after big events. It has **no cap**.

| Factor | Weight | What it counts |
|---|---|---|
| **Military** | 30% | Soldiers weighted by gear (netherite 4, diamond 3, iron 2, chainmail 1, none 0.5), knights, battle experience |
| **Wealth** | 25% | Stockpile value: netherite, diamonds, gold, iron, emeralds, food, rare items like trim templates and enchanted gear |
| **Territory** | 20% | Land controlled, with extra for resource-rich and strategic land |
| **Population** | 10% | Followers and subjects, with extra for skilled workers |
| **Fortifications** | 5% | Castles, walls, towers, gates |
| **Alliances** | 5% | A share of active allies' power, lost the moment the alliance breaks |
| **Loyalty and stability** | 5% | Average trust, no active revolts, a named heir, a loyal council |

Loyalty counts for little in the score, but it matters a lot indirectly: low trust brings revolts, deserters, and slacking workers, which drag down military, wealth, and population. An unloved king looks strong until he isn't.

**Power never decides a battle.** It is used to decide who gets a mind (next section), for priority, and for the dashboard's charts. **Rulers never see the scores.**

## 9. Who gets to think

AI "thinking time" is limited on a laptop, so it is shared out like this:

- The **top 6 dynasties by power** each have a ruler with a full mind: 5 founders plus 1 buffer for the first major new dynasty.
- **Council members are always present** in the world, doing their duties. When a ruler calls a war council or a policy talk, the council members in that scene think and speak with their own minds, then return to their routines.
- **Dynasty 7 and beyond** borrow a mind when one is free. When it leaves, it writes the dynasty a **standing policy** ("defend the walls, keep trading with Varn, attack anyone who raids the farms"), which the dynasty follows until it gets thinking time again.
- **Policies expire after 1 Minecraft day.** After that, the dynasty plays safe (defend, gather, avoid war).
- **No mind is taken away mid-crisis.** A dynasty at war keeps its mind until the crisis settles.
- **Nobody ever disappears.** Thinking time affects how often a character makes fresh decisions, never whether they exist. A general never walks away from his army because thinking time ran out.
- Every change of who holds a mind is recorded for the dashboard.

## 10. Keeping the world dramatic

AI models tend to be agreeable and peaceful. The world is designed so that peace, when it happens, is short, tense, and fragile.

- **Varied personalities:** each ruler draws a random mix of traits (ambition, greed, pride, paranoia, vengefulness, cruelty, jealousy, impatience, cunning, honor, fear, caution, mercy, and more). One is a schemer, one a hothead, one a cautious builder who gets dragged into war.
- **Live emotions:** anger, fear, humiliation, envy, grief, and pride rise with events and fade over time. Strong emotions force a decision: retaliate, demand payment, or swallow it.
- **Real reasons to fight:** resources near home run out, good land is limited, every ruler has a long-term ambition, and a growing neighbor is a threat even if it is friendly.
- **Internal pressure:** a passive ruler looks weak, and weakness invites betrayal.
- **Characters, not assistants:** rulers are written as people with wants and grudges, with explicit permission to lie, refuse, betray, and attack. They choose from a fixed list of actions, with no free "let's all be friends" option.
- **Instant reflexes:** if a zombie attacks or someone hits a ruler, the ruler fights back or flees immediately. Nobody greets a zombie, and nobody answers a punch with an offer of tea.
- **Random events:** famine, plague, droughts, mob raids, fires, rich ore found on contested land, assassination attempts.
- **The supervisor's daily check:** at the end of every Minecraft day, an outside supervisor reviews what happened. If nothing significant did, it adds a critical event, or sends a **provocateur** (a spy, an agitator, a false messenger) into a dynasty to stir unrest or tension between two dynasties. Provocateurs are real characters: they can be caught, jailed, executed, or believed. The supervisor escalates gently, rotates its targets so it doesn't pick on one dynasty, and **every intervention is labeled** so the story can separate "the rulers started this war" from "the supervisor lit the fuse."

**Things move fast:** conversations end after at most 6 turns with a decision, crops grow faster, small dynasties grow their population quickly, and dynasties start close enough that their borders meet early.

## 11. The dashboard

A web dashboard shows everything, including secrets the rulers don't know. It never affects the world.

```mermaid
flowchart LR
    D[Dashboard] --> T1[1 Tech]
    D --> T2[2 Server logs]
    D --> T3[3 LLM]
    D --> T4[4 Inspector + map]
    D --> T5[5 Thoughts]
    T1 --> T1a[RAM, CPU, game speed,<br/>loaded characters and chunks]
    T2 --> T2a[Story feed:<br/>plans, wars, revolts, castles,<br/>who knows what]
    T3 --> T3a[Who holds a mind,<br/>thinking calls per character,<br/>share of thinking time]
    T4 --> T4a[Click a character: plan, mood,<br/>memories, grudges<br/>Click a region: owner, banner,<br/>history, battles fought there]
    T5 --> T5a[Live feed of every mind's<br/>thought, action, and spoken line]
```

**Camera:** a **watch** button jumps your spectator view to any character, and an **auto-focus** mode follows whatever is most dramatic right now.

1. **Tech:** RAM, CPU, game speed, number of loaded characters and chunks.
2. **Server logs:** a readable story feed, for example *"Dynasty A started a takeover plan against B, with help from C"*, *"Dynasty D started building its castle"*, *"Dynasty E: internal revolt brewing."* Secret events show **who knows** about them. Random and supervisor events are labeled.
3. **LLM:** the full prompt and full answer of every call (what the character saw, which memories were pulled up, the action menu, the reply), which characters hold a mind, how often each one thinks (for example "Ruler A: 20 decisions in the last Minecraft day"), a pie chart of thinking time, and speed and reliability stats.
4. **Agent inspector + mini map:** click any ruler or council member to see their current plan, mood, memories, grudges, and relationships, and their **private thoughts** next to what they said aloud. Click any region of the map to see who owns it, its banner, who explored it first, who captured it from whom, and battles fought there (*"Battle of Bellingham, day 42"*). Rulers can name places themselves.
5. **Thoughts (a clean tab of its own):** the core view of the project, the thought process of the AI agents. A live feed of every **agentic mind's** thoughts as they happen: rulers, plus council members and knights whenever they get an AI scene. Code-run characters (soldiers, workers, routine villagers) are not shown. Each entry shows the day, the character and dynasty, the private `thought`, the `action` taken, and the `line` said aloud, newest first, so you can see a lie next to the thought behind it. The feed is **filterable by character, dynasty, or keyword** (for example everything mentioning "betray"). Every thought is stored forever in the database, nothing is dropped, and each one is linked to the decision it led to and the log events around it. The thought is the short version (about 50–100 tokens), not a structured essay. Thoughts exist only when a mind is called, so there is no stream between decisions.

**Logs and thoughts come from two sources.** The raw event log is written by code (always complete and accurate); the supervisor summarizes it into the story feed at the end of each Minecraft day. If the summary ever misses or garbles something, the raw log is the source of truth.

---

# Part 2: Implementation

## 12. Target machine

| Item | Value |
|---|---|
| CPU | Intel Core i5-13420H, 8 cores (4P + 4E), 12 threads |
| RAM | 16 GB (about 15.7 GB usable) |
| GPU | Intel UHD integrated. No usable acceleration for the model; uses shared system RAM for graphics |
| OS | Windows |
| Budget | ₹0. Everything is local and runs offline after setup |
| Concurrent use | The owner keeps Chrome, WhatsApp, file explorer, and **VS Code** open while the world runs, and **the Minecraft client stays open** to watch |

## 13. Hard resource budgets

**These caps are binding.** Every feature must fit inside its component's budget. If a feature cannot fit, it is redesigned (move work to code, store as data, load lazily) rather than raising the cap. Measure with Task Manager and the dashboard Tech tab.

**Assumed baseline outside the project:** about **11 GB** (Windows, Chrome, WhatsApp, folders: ~9.5 GB; VS Code: ~1–1.5 GB). This is the owner's normal workload and is **not** to be reduced.

| Component | Hard cap | Typical | Notes |
|---|---|---|---|
| Minecraft process (client + integrated server + all mods + NPCs + fake-player rulers) | **2.8 GB** total, with `-Xmx2560M` | 2.0–2.5 GB | Includes shared GPU memory pressure from textures |
| Model runner (one model loaded at a time, context ≤ 3,072, q8 KV cache) | **1.3 GB** | Ternary 1.7B (default): 0.7–0.75 GB. Bonsai 4B (optional): 1.35–1.45 GB, so it only fits with `--no-repack` (0.86–0.90 GB, about 25% slower) | Measured in M0, see [section 17](#17-the-model) |
| Python brain (gateway, scheduler, supervisor, RAG, SQLite, dashboard API) | **0.5 GB** | 0.2–0.4 GB | One process. No PyTorch, LangChain, or similar |
| Dashboard frontend | 0 extra | — | One tab inside the owner's existing browser |
| **Project total** | **4.6 GB** | 3.1–4.1 GB | |
| **Machine total** (baseline + project) | **≈ 15.6 GB** | 14.1–15.1 GB | |

**CPU budget:**

- Model runner: at most **6 threads**.
- The game must keep running at or near 20 TPS while the model thinks.
- Any per-tick work in the mod must be bounded: villagers and NPCs process orders in small batches per tick.

**Entity budget (loaded at once):** about 100–300 villagers and NPCs. **No hard caps on villagers or soldiers**; the budget is met by nearby-only loading, not by deleting characters.

**Call budget for the model:**

- Measured speed (M0, realistic prompts, cold cache): Ternary 1.7B about **14 s per decision** (about 60% of a 20-minute Minecraft day at 50 decisions). Bonsai 4B about **33 s** (about 138%, over budget if used for everything).
- Expected demand: about 50 per Minecraft day for 5–6 rulers plus council and supervisor.
- Prompt target: about 900–1,000 tokens (measured 880–1,000), output about 120–150 tokens.
- **Speed governor** (see [section 17](#17-the-model)): model busy time is capped at a share of wall time so the laptop stays cool and the game stays at about 20 TPS. Proposed defaults, configurable.

## 14. Architecture

Two programs plus a model runner, all on `localhost`:

```mermaid
flowchart LR
    subgraph MC["Minecraft process (Java, Fabric)"]
        W[Integrated server<br/>singleplayer world]
        MOD[Throne of Blocks mod]
        FP[Fake-player rulers]
        NPC[Council, knights, soldiers<br/>NPC entities]
        V[Controlled villagers<br/>and workers]
        CL[Client: owner watches and plays]
        W --- MOD
        MOD --> FP
        MOD --> NPC
        MOD --> V
        CL --- W
    end

    subgraph BR["Brain (Python, one async process)"]
        GW[LLM gateway]
        SCH[Scheduler<br/>brain slots + queue]
        AG[Characters:<br/>personality, emotions,<br/>relationships, plans]
        MEM[Memory + RAG]
        SUP[Supervisor]
        DB[(SQLite)]
        API[Dashboard API]
    end

    LLM[Model runner<br/>Ternary 1.7B default,<br/>Bonsai 4B optional]
    DASH[Dashboard<br/>browser tab]

    MOD <-->|WebSocket JSON| AG
    AG --> SCH
    SCH --> GW
    SUP --> GW
    GW <-->|HTTP| LLM
    AG <--> MEM
    MEM <--> DB
    AG <--> DB
    SUP <--> DB
    DB --> API
    API --> DASH
```

**Division of labor:**

- **The mod** is the hands and the world rules. It never calls the model.
- **The brain** decides. It never touches blocks directly.
- **The model** only receives prompts from the gateway and returns JSON.

**One decision, end to end:**

```mermaid
sequenceDiagram
    participant G as Game (mod)
    participant B as Brain
    participant M as Model
    G->>B: event: Kade's soldiers raided Varn's farm
    B->>B: update emotions and memory, check slot and priority
    B->>B: build prompt: character, situation, top memories, action menu
    B->>M: prompt (~1,200 tokens)
    M-->>B: JSON: {action: declare_war, target: kade, line: "..."}
    B->>B: validate against schema, retry once or fall back to policy
    B->>G: orders: general musters army, workers to walls
    G->>G: assigns goals to NPCs and villagers, Minecraft moves them
    G-->>B: events as things happen
```

**Reflexes never wait for the model.** Fighting back, fleeing, and eating are handled by code in the mod immediately; the model is consulted afterward ("Kade attacked you. What now?").

## 15. The game side: our Fabric mod

The mod adds behavior, characters, and rules on top of Minecraft. It does **not** rewrite Minecraft's physics, pathfinding, combat, rendering, crafting, or saving; it reuses all of them.

**How it controls characters:** Minecraft mobs pick actions from prioritized **goals** each tick (villagers use the more detailed brain/activity system). The mod removes the vanilla goals on characters it controls and gives them its own goals (go to a block, mine it, haul to a chest, place a block, follow a ruler, guard an area, attack a dynasty, flee below a health threshold). Movement uses Minecraft's own pathfinding. Villagers cannot normally mine or build, so the mod's goals do it: the character walks next to the block, swings for a few seconds, and the mod breaks or places the block and updates the stockpile.

**Body types:**

| Body | Used for | Why |
|---|---|---|
| **Fake player** (server-side player entity with no network connection, created by our mod) | Rulers (up to 6), and any character promoted to ruler | Rulers must play real Minecraft: full inventory, crafting tables, furnaces, smithing, hunger, enchanting, beds, villager trading, portals. The game provides all of that to player entities |
| **NPC entity** (custom player-looking entity) | Council, knights, soldiers, provocateurs | Always present and cheap. They need routines, following, guarding, and fighting, not crafting |
| **Controlled villager** | Workers and subjects | Vanilla villagers with the mod's goals replacing their routine |

**Identity is separate from the body.** Who someone is (memories, traits, relationships, rank) lives in the brain's database. The body is swappable:

```mermaid
flowchart TD
    E[Promotion event:<br/>heir crowned, general seizes power,<br/>rebel founds a dynasty] --> C{In combat?}
    C -->|yes| W[Wait for a safe moment]
    W --> C
    C -->|no| S[Mod removes NPC body]
    S --> P[Mod spawns fake player at same spot:<br/>same name, skin, health, armor]
    P --> I[NPC gear moved into real inventory]
    I --> L[Brain re-links character record<br/>to the new body]
    L --> R[Same character, now with<br/>full player abilities]
```

The reverse (fake player → NPC) is used when a former ruler loses all importance. A captured or exiled ruler keeps the fake-player body.

**Mod responsibilities:**

1. **Bridge:** local WebSocket on a background thread. Orders are queued and applied on the next game tick.
2. **Villagers:** trust per dynasty, follower status, worker goals, nearby-only loading (spawn from record when someone approaches, save back to record and despawn when everyone leaves).
3. **Characters:** fake-player rulers and NPC entities, default code routines, and body swaps.
4. **Building:** the design generator (see [below](#design-system)), material bills, block-by-block placement from stockpiles, off-screen progress and background sync (see [below](#off-screen-work)).
5. **Economy:** per-dynasty stockpiles, armory, treasury; gear crafted from stockpiles.
6. **War:** army records, visible soldiers spawned near battles, an off-screen battle resolution whose results (casualties, damage, loot, captured land) are applied to the real world at sync, so on- and off-screen battles agree.
7. **Capture, jail, exile, forced labor:** escort and hold captives, set captives to work with escape and revolt behavior, restrict jailed characters to cells, allow escapes, enforce exile zones, claimant status.
8. **Dynasties and territory:** color registry, banner registry (rejects duplicate designs), region ownership, planted banners.
9. **Events:** random events (including spies, rumors, and new-dynasty triggers), provocateur spawning on the supervisor's request, ceremonies with quickly built stages.
12. **Start and respawn:** pentagon spawn of the founders; a fresh memoryless character for a founder slot lost before founding.
13. **Camera:** spectator teleport for the dashboard's watch button and auto-focus.
14. **Saves:** normal Minecraft autosave; if the brain or model crashes, characters keep running on code policies until it reconnects.
10. **World tweaks:** dropped items merge into stacks and stuck arrows despawn sooner (characters are **never** removed or capped), faster crop growth, optional tick freeze while a crucial decision is pending.
11. **Dashboard feed:** positions, territories, populations, and game stats sent to the brain.

**Game event hooks** (entity damaged or killed, block broken or placed, item picked up, entering a region) drive trust changes, memory events, and reports to the brain.

### Design system

The model cannot design buildings block by block. It writes a short design brief in a fixed JSON format; the mod's generator turns it into blocks.

```json
{ "type": "keep", "size": "large", "floors": 3,
  "features": ["corner_turrets_4", "battlements", "gatehouse_south", "moat"],
  "site": "hill_north", "reuse": null }
```

```mermaid
flowchart LR
    ST[Dynasty style grammar<br/>drawn at founding,<br/>evolves over time] --> GEN
    BR[Design brief from<br/>ruler or architect] --> GEN[Generator:<br/>modules + variation]
    PL[City planner:<br/>rings, roads, plots,<br/>terraces, water] --> GEN
    GEN --> QC{Quality pass}
    QC -->|too plain| GEN
    QC -->|passes| BILL[Block plan +<br/>material bill]
    BILL --> WK[Workers build<br/>from stockpile]
```

- **Style grammar per dynasty:** independent parameters (wall material set, texture blend, roof form and color, tower shape, window style, massing, ornament, landscape preferences), drawn at founding from ruler traits, biome, and a seeded random draw. The model writes the style's name and description. The grammar mutates through architect innovation, borrowing from allies and trade partners, and conquest.
- **Module library:** house, townhouse, hall, tower, turret, keep, wall segment, gatehouse, bridge, market, forge, barracks, chapel, farm, windmill, watchtower, harbor, monument. Every module is parameterized (size, height, roof, details) and rendered in the dynasty's grammar.
- **City planner:** turns city-level intent ("walled town around the castle, farms east, road to the river") into rings (keep → walled core → outer town → farms → hamlets and outposts), roads, plots, terraces on slopes, and moats or bridges where there is water.
- **Variation rules:** neighboring buildings vary in width, height, and roof direction so streets never look copy-pasted.
- **Quality pass (the "box detector"):** rejects and regenerates designs that break the rules: flat walls without depth, pillars, beams, or recessed windows; missing roof pitch, overhang, or ridge trim; bad proportions (towers must be taller than walls, keeps taller than towers); single-block textures (walls blend 2–4 related blocks); missing lighting.
- **Reuse of ruins:** a brief can reference an existing structure to repair, extend, or demolish. Demolition returns materials to the stockpile.
- **Growth by add-ons:** castles grow by adding wings, towers, and walls, with one grand renovation late on. Earlier parts are kept, not rebuilt.
- **No upper size limits at any stage** (100M+ blocks is allowed): only floors per building type (a palace is never 2×2, a keep never 5×5), enforced by the box detector. Stage block counts are typical pacing hints.
- **Culture families:** desert, East Asian, Nordic, dwarven, elven, Mediterranean, Nether as seeds only, never a cap. Styles mix, mutate, and new named styles are invented by borrowing and combining; the grammar stores each as its own parameter set.
- **Interiors:** a later milestone.
- **No downloaded schematics** as templates; everything is generated.

### Off-screen work

Far-away workers are records, not entities, but their work is real and bound to the world:

1. **Every job has a real region.** When a quarry, felling, farming, or construction job is assigned, the mod scans its region once and records what is actually there.
2. **Paper work cannot invent material.** Off-screen workers can only take what the scan found. When the region is exhausted, the job ends and the ruler is told.
3. **A fixed work order.** Mining proceeds layer by layer in a set order; construction follows the block plan in a set order. The mod records exactly which blocks are done.
4. **Background sync.** Every few minutes, the mod briefly loads pending regions and applies completed changes (removes mined blocks, places built blocks, fells trees, harvests and replants crops), capped per tick to avoid lag, then lets the chunks unload. Regions are also synced immediately when a player or ruler comes near.
5. **Stockpile and world always agree.** Stockpile changes are committed together with the world changes they correspond to.

6. **Per-block re-check.** Each block is checked again at the moment it is mined. If it changed (someone else took it, lava flowed in), the worker skips it.
7. **Provisional credit.** Off-screen output counts as provisional until the next sync (every ~3 min, at most 300 block changes per tick) verifies it in the world.
8. **Real rules.** Minecraft's own drop and tool rules apply (stone gives cobblestone, iron needs a stone pickaxe, tools wear out). Inventory limits and hauling apply off screen exactly as on screen.

**One speed everywhere:** every worker acts at 1 block per 2 seconds, watched or not. There are no multipliers. The global tick rate stays at 20; raising it would double CPU load and halve rulers' thinking time per Minecraft day. A big city (~300 workers) takes about 8–10 hours.

### Worker behavior and survival

- **Loadout:** before a job, a worker takes food, tools, torches, sealing blocks, and armor (if available) from the stockpile.
- **Carrying and hauling:** workers get a full player-sized inventory (36 slots), not the vanilla villager's 8. Miners dump into a large mine chest; when to walk back depends on distance, fullness, and hauler waiting time. Haulers carry to where material is needed; build-site chests follow the section under construction. Transport upgrades: foot → animals → rails → powered rails → multi-lane. Nothing is mined and left behind.
- **Survival skill set (code, every character):** light dark areas, seal or avoid lava, block water, handle falling gravel and sand, dig staircases (never straight down), avoid fall damage, fight or flee mobs, shelter at night, eat when hungry, replace broken tools, avoid suffocation and hazards, get unstuck, leave support pillars in big quarries.
- **Processing:** furnaces smelt with fuel each dynasty chooses (coal, charcoal, wood, lava). Farms are optional.
- **Population (mod):** villagers breed when there are free beds, a food surplus, and room. Growth is boosted (each couple has a baby about every 5 min, compounding; children mature in ~20 min) when the dynasty lacks workers for planned jobs and trust is high, otherwise normal (~60 min per couple). Jobs set the speed; beds, food, and room are hard gates. Crowded towns overflow into hamlets. Neglected basics cost −1 trust per day. The ruler sets a grow / stable / limit policy.
- **Trade caravans (mod):** physical carriers moving goods between stockpiles; they can be raided.

**Persistence:** per-character data is attached to entities; world-level data (dynasties, colors, banners, territories, stockpiles, armies, villager records) is stored in the world's saved data. Both save and load with the normal world save.

## 16. The brain side: Python

**One async process** (`asyncio`) holding the gateway, scheduler, characters, memory, supervisor, and dashboard API (FastAPI + uvicorn). Dependencies stay light: `httpx`, `pydantic`, `fastapi`, `uvicorn`, `websockets`, and the standard `sqlite3`. No PyTorch, LangChain, LlamaIndex, Redis, Celery, or Docker.

**Characters:** each has a record with personality traits, an emotion state (decays over time, spikes on events), relationships (the character's own written beliefs about others), an ambition, current plan, and rank.

**Scheduler (brain slots):**

```mermaid
flowchart TD
    P[Power scores<br/>recalculated each Minecraft day<br/>and after any fall] --> R[Rank dynasties]
    R --> T{Top 6?}
    T -->|yes| S[Ruler holds a brain slot]
    T -->|no| Q[Queue: borrows a free<br/>auxiliary mind]
    Q --> A[Mind attached:<br/>thinks for the dynasty]
    A --> L[On leaving: writes a policy]
    L --> X[Dynasty runs on policy in code]
    X --> E{Policy older than<br/>1 Minecraft day?}
    E -->|yes| SAFE[Play safe:<br/>defend, gather, avoid war]
    E -->|no| X
    S --> C{Swap needed but<br/>dynasty in crisis?}
    C -->|yes| H[Hold slot until<br/>crisis settles]
```

- Council members: code routines by default; a mind attaches for their scene (war council, policy talk, private conversation) and detaches afterward. They are never despawned.
- Queue priority = `emergency × status + waiting_time`. Waiting time prevents starvation of small dynasties.
- The supervisor and conversation summaries share the same model.

**Fallback chain** when a call times out, fails validation twice, or a character has no mind attached:

1. Continue the current aim or mission if still valid.
2. Apply the character's written policy.
3. Repeat what worked in the closest past situation from the character's own memory.
4. Safe default: flee if in danger, eat if hungry, otherwise stay near home.

**Supervisor:** runs once per Minecraft day on a code-built digest of the day (counts of raids, alliances, relationship changes, power shifts). It labels and summarizes the day for the dashboard and runs the stagnation check:

```mermaid
flowchart TD
    D[End of Minecraft day] --> G[Code builds a compact digest]
    G --> S[Supervisor reads digest]
    S --> Q{Anything significant?}
    Q -->|yes| LOG[Summarize for dashboard]
    Q -->|no| N[Pick a nudge:<br/>small first, bigger after<br/>several quiet days,<br/>rotate targets]
    N --> K{Type}
    K --> EV[World event:<br/>famine, plague, raid, ore find]
    K --> PR[Provocateur character:<br/>spy, agitator, false messenger]
    EV --> TAG[Tag as supervisor-triggered]
    PR --> TAG
    TAG --> LOG
```

The supervisor never reads or edits characters' thoughts and never decides their actions.

## 17. The model

| Role | Model | RAM running (measured) | Notes |
|---|---|---|---|
| **Default** (routine decisions: gather, build, explore, recruit, population policy, supervisor, summaries) | **Ternary Bonsai 1.7B** (PrismML) | 0.70–0.75 GB | About 14 s per decision. Loaded by default |
| **Optional quality mode and high-stakes decisions** (war, heir, capture, execute, alliances) | **1-bit Bonsai 4B** (PrismML) | 1.35–1.45 GB, or 0.86–0.90 GB with `--no-repack` (about 25% slower) | About 33 s per decision. Picks noticeably better actions and speaks more in character |

**One model is loaded at a time.** Running both would need about 2.15 GB, which breaks the budget. Swapping costs about **2 s** (measured, 3 rounds: 1.7B median load 1.95 s, 4B 1.99 s; no leftover processes). Because a swap is cheap, the brain can run routine decisions in 1.7B windows and queue high-stakes decisions for short 4B windows, with one swap per cycle. Urgent fight and flee stay code reflexes in the mod and never wait for either model.

Runner: PrismML's llama.cpp fork (prebuilt Windows x64 CPU release, b12397, no build tools needed), exposing an OpenAI-compatible HTTP API on `localhost`. Measured on the target machine with realistic 880–1,000-token prompts: Ternary 1.7B generates about 21–22 tokens/s and Bonsai 4B about 11–14 tokens/s (dropping to 6–9 t/s mid-run when the CPU sat at its base clock or got hot). With a one-word prompt the two were nearly equal (about 30–33 t/s), so the 1.7B's advantage shows on long prompts. Final server settings (the M0 `threads4` variant): context 3,072, q8 KV cache, flash attention on, `--parallel 1`, 4 threads, `--cache-ram 256`, batch 512 and ubatch 256, thinking budget 0. The game must keep running at about 20 TPS, so the model uses at most 6 threads and normally 4.

**Constrained decoding is mandatory.** Every call uses `response_format` json_schema with the action enum inlined. In free mode both models break the schema (for example `action.type` written as a flat key); the 1.7B produced 0 valid schemas out of 18 in free mode, and 18 out of 18 when constrained. The 4B is also 18 out of 18 constrained. Caps: `thought` ≤ 400 characters (the prompt asks for under 250), `target` ≤ 60, `detail` ≤ 120, `line` ≤ 160. When a field is cut at its cap, the gateway trims back to the last whole word and drops stray non-ASCII characters that are not in the prompt (the 1.7B sometimes emits one at the cut).

**Known 1.7B weaknesses** (found in M0, handled by routing and prompts, not by hiding actions from the model): it sometimes picks a poor action for hard situations (for example `break_alliance` or `set_population_policy` for an heir decision), and its `line` often restates the action instead of speaking in character. It handles immediate threats correctly (3 of 3 chose to fight zombies). Prompts contain no worked example, because the 1.7B copied one verbatim.

**Speed governor** (gateway module, built in M1): it tracks model busy time against wall time over a sliding window and decides whether a new model call may start. It also watches `world_stats` (TPS) and free RAM, and slows or pauses calls when the game or the machine is struggling. **Proposed defaults, all configurable and open to change after playtests:** busy cap 50% of wall time, an optional "cool mode" cap of 30% for hot-laptop sessions, a routine/high-stakes split of about 60/40 of model time, and backoff when TPS drops below 18 or free RAM drops below 1.5 GB. At a 50% cap this gives roughly 24 routine decisions plus 7 high-stakes decisions per Minecraft day, so the rest of the time rulers continue their current aim or policy in code, and the fallback chain applies.

**The gateway is the single choke point** for all model calls. It routes by call type, enforces deadlines, validates every output against a JSON schema (retry once, then fallback chain), retries refusals once with a firmer in-character prompt, and logs tokens, latency, wait time, and outcome per call. The endpoint is a config value, so a cloud API can be swapped in later without code changes.

**Prompt rules:**

- Shared world rules and the Minecraft primer go first in every prompt, so the runner's prompt cache can reuse them across characters.
- Written as the character, never as an assistant. Wants, grudges, and fears first, then the situation, then "what do you do?"
- Explicit permission to lie, refuse, betray, attack, and hold grudges.
- Output: schema-constrained JSON with three fields: `thought` (the character's private reasoning, short), `action` (one choice from a fixed menu), and `line` (what they say aloud). `thought` is stored for the dashboard and **never shown to other characters**, so a ruler can say one thing and plan another. It costs about 50–100 extra tokens per decision (roughly 1–2 s on the target machine). It is a rationale the model writes, not a literal readout of its inner workings; the model's own thinking mode stays off because it is too slow.
- Hostile mobs appear as threats (`threat: 3 zombies north`), never as people to talk to.

## 18. Memory and retrieval

All memory lives in SQLite on disk. Only what a call needs is loaded.

```mermaid
flowchart LR
    EV[Game event] --> IMP[Code scores importance<br/>and tags: people, place,<br/>emotion, type]
    IMP --> DED{Duplicate of<br/>recent memory?}
    DED -->|yes| CNT[Increment count]
    DED -->|no| STORE[(Memory row)]
    CONV[Conversation ends] --> SUM[Summary record:<br/>outcome, mood, trust change,<br/>promises and threats verbatim]
    SUM --> STORE
    REF[Reflection] --> BEL[Belief rows:<br/>'Kade has raided us 3 times']
    BEL --> STORE
    STORE --> RET[Retrieval: filter by tags,<br/>FTS5 keyword match,<br/>score and take top N]
    RET --> PR[Prompt]
```

- **Retrieval:** filter by tags (person, place, type), keyword search with SQLite **FTS5**, then score by importance, recency, people involved, place, and emotion. Top **8** memories for routine calls, top **15** for big moments.
- **Embeddings** are not used at first. If tag and keyword retrieval misses too much, add a tiny model (about 90 MB, such as all-MiniLM-L6) with vectors stored in SQLite via `sqlite-vec`, embedding each memory once at write time.
- **Conversation summaries** replace transcripts in prompts. Promises, threats, secrets, and accusations are kept word for word. Raw transcripts go only to the event log for the dashboard. In prompts, summaries are rendered as one compact line each.
- **Stored plans** let rulers run multi-day schemes step by step: the plan is written once, and each later call only sees "step 2 of 3" plus the situation.
- **Reflections** periodically compress many small memories into beliefs; originals drop out of retrieval.
- **Knowledge is scoped:** a character only retrieves public records (treaties, decrees, war rules) they have actually encountered. Second-hand information keeps its source and a confidence level, so rumors can be wrong.
- **The supervisor** retrieves from the true event log, separate from characters' memories.

## 19. Bridge protocol

Local WebSocket between the mod and the brain, JSON in both directions. The full contract is in [`docs/bridge.md`](docs/bridge.md), and the schemas live in `shared/`. The brain is the WebSocket server (`ws://127.0.0.1:8765/bridge`); the mod connects and auto-reconnects.

```
Mod -> Brain
  event         { id, type, actors, target, pos, data, witnesses, tick }
  interrupt     { character, reason, snapshot }        # aim done/failed, attacked, spoken to
  state_update  { character, hp, food, pos, inventory } # throttled
  world_stats   { tps, entities, chunks, dynasties }    # throttled, for the dashboard
  death         { character, cause, killer }

Brain -> Mod
  set_aim       { characters[], aim }                   # workers, soldiers, council routines
  ruler_action  { character, steps[] }                  # fixed-format steps for a fake-player ruler
  say           { character, text, radius }
  body_swap     { character, to: "player" | "npc" }
  world_action  { type, data }                          # random event, provocateur, ceremony, tick freeze
```

Additions beyond the list above (defined in `docs/bridge.md`): `hello` / `hello_ack` handshake, `ping` / `pong`, `error` (both ways), `order_result` (the mod's answer to every order), a `speech_heard` event (so the brain can record who heard a `say`), a `camera_focus` world action (the dashboard's watch button), and the dashboard API endpoint list.

**Ruler steps** use a small fixed format (actions from a fixed list, plus counted `repeat` and `if`), never arbitrary code. The mod saves progress after each step so an interrupted plan can be resumed, changed, or dropped.

## 20. Data model

Brain side (SQLite), simplified:

```
character   (id, name, dynasty_id, rank, body_type, traits, emotions, ambition, plan, alive)
dynasty     (id, name, color, banner_pattern, founder_id, ruler_id, heir_id, power, fallen)
relationship(character_id, other_id, belief_text, trust, updated_tick)
memory      (id, character_id, tick, type, people, place, importance, emotion, summary, count)
public_record(id, type, text, author_id, status, superseded_by)      # treaties, decrees, war rules
knows       (character_id, record_id, source_id, confidence)
event       (id, tick, type, actors, pos, data, witnesses, supervisor_tagged)
call_log    (id, character_id, call_type, slot, wait_ms, tokens_in, tokens_out, latency_ms, outcome,
             prompt, thought, action, line)                          # thought is dashboard-only
slot_log    (tick, character_id, change, reason)
trade_deal  (id, from_dynasty, to_dynasty, goods_out, goods_in, type, schedule, status, tick)
caravan     (id, deal_id, carrier_ids, cargo, route, status)                  # status: moving, delivered, raided
debt        (id, debtor, creditor, amount, due_tick, status)
```

Mod side (world saved data): dynasties, color and banner registries, region ownership and history, stockpiles, army records, villager records (id, home, job, trust per dynasty, loyal_to), jail and exile state.

## 21. Tuning values

Starting values, adjusted after playtests. Keep them in config files, not code.

```yaml
trust:
  range: [-100, 100]
  start: 0
  gains: { protect_villager: 12, help_build_or_defend: 10, food_gift: 6, trade: 4 }
  losses: { theft: -6, destroy_property: -8, hit_villager: -10,
            kill_villager_witness: -25, kill_villager_village: -10 }
  repeat_offense_multiplier: 2.0      # same offense again within 3 Minecraft days
  daily_drift_toward_zero: 2
  thresholds: { follower: 30, loyal: 60, unhappy: -25, revolt_region_avg: -50 }

power:                                # uncapped, compared relatively
  weights: { military: 0.30, wealth: 0.25, territory: 0.20, population: 0.10,
             fortifications: 0.05, alliances: 0.05, loyalty: 0.05 }
  gear_tier: { netherite: 4, diamond: 3, iron: 2, chainmail: 1, none: 0.5 }
  recalc: [every_minecraft_day, after_fall, after_major_battle]

brains:
  ruler_slots: 6                      # 5 founders + 1 buffer
  policy_expiry_minecraft_days: 1
  no_swap_during_crisis: true

conversation:
  max_turns: 6

emotion:
  anger_decision_threshold: 70        # of 100

model:
  default: ternary-bonsai-1.7b        # measured ~14 s/decision, ~0.75 GB
  quality: bonsai-4b-1bit             # ~33 s/decision, 1.4 GB (0.9 GB with no_repack)
  one_model_at_a_time: true           # swap cost ~2 s
  routing: { routine: default, high_stakes: quality }   # war, heir, capture, execute, alliances
  constrained_decoding: required      # json_schema with the action enum inlined
  field_caps: { thought: 400, target: 60, detail: 120, line: 160 }
  thought_field: true                 # private reasoning, dashboard only
  thinking_mode: off                  # model's own thinking mode stays off
  context_tokens: 3072
  threads: 4                          # hard maximum 6

governor:                             # proposed defaults, adjust after playtests
  busy_cap: 0.50                      # share of wall time the model may be busy
  cool_mode: false
  cool_mode_cap: 0.30
  routine_high_stakes_split: [0.6, 0.4]
  min_tps: 18
  min_free_ram_mb: 1500
  window_seconds: 600                 # assumed; tune in M1
  memories_retrieved: { routine: 8, important: 15 }
  prompt_budget_tokens: { routine: 1000, important: 2000 }

world:
  random_tick_speed: 6                # vanilla is 3; faster crops
  founder_spawn: { shape: pentagon, spacing_blocks: 200, jitter_blocks: 30, center: random, rotation: random, safe_land: true }
  peace_rule: none                    # distance and judgment instead
  dimensions: [overworld, nether]     # no End
  hostile_mobs: normal
  autosave: vanilla
  global_tick_rate: 20                # never raised; see Off-screen work

workers:                              # one speed, on and off screen, no multipliers
  block_interval_seconds: 2
  inventory_slots: 36                 # player-sized, not the vanilla villager's 8
  mine_chest: large_storage_block     # one per mine
  walk_back: dynamic                  # distance, fullness, hauler wait time
  build_site_chests: follow_active_section
  transport_tiers: [foot, animals, rails, powered_rails, multi_lane]
  loadout: [food, tools, torches, sealing_blocks, armor_if_available]
  sync_interval_minutes: 3
  max_block_changes_per_tick: 300
  recheck_block_before_mining: true
  offscreen_credit: provisional_until_sync

population:
  needs: [free_bed, food_surplus, room]
  boost_when: lacks_workers_for_planned_jobs   # jobs set speed; needs are hard gates
  boosted_birth_interval_minutes_per_couple: 5   # compounding
  child_maturation_minutes: 20
  boost_min_avg_trust: 40
  normal_birth_interval_minutes_per_couple: 60
  ruler_policy: [grow, stable, limit]
  neglect_trust_per_day: -1           # food deficit or no bed; never triggers revolt alone
  crowded_overflow: new_hamlet

stages:                               # typical pacing hints only; never enforced, no upper end
  founding:   { castle_blocks: [2000, 5000],     castle_area: 20,  settlement_blocks: [5000, 10000],      settlement_area: 50 }
  early:      { castle_blocks: [25000, 60000],     castle_area: 60,  settlement_blocks: [100000, 250000],    settlement_area: 200 }
  middle:     { castle_blocks: [150000, 400000],   castle_area: 100, settlement_blocks: [500000, 1500000],   settlement_area: 400 }
  late:       { castle_blocks: [500000, 1500000],  castle_area: 150, settlement_blocks: [2000000, 5000000],  settlement_area: 800 }
  renovation: { castle_blocks_added: [300000, 1000000], castle_area: 200, settlement_blocks: [8000000, 20000000], settlement_area: 1500 }

trade:
  prices: emergent                    # no coded prices
  caravans_raidable: true
  agreement_types: [one_off, recurring, tribute, loan]
  value_table: internal_power_score_only

design:
  quality_pass: true                  # reject and regenerate plain designs
  wall_material_blend: [2, 4]         # blocks per wall texture
  style_mutation_chance_per_build: 0.1
  growth: add_ons_plus_one_grand_renovation
  size_caps: none                     # no upper limit at any stage, 100M+ allowed
  floors: per_building_type           # minimum footprint, height, features; sizes set in M3 with the owner
  floors_enforced_by: quality_pass
  seed_culture_families: [desert, east_asian, nordic, dwarven, elven, mediterranean, nether]
  new_styles: invented_by_borrowing   # seeds only, never a cap
```

## 22. Game and client settings

| Setting | Value | Why |
|---|---|---|
| Minecraft version | **26.3** | Newest release. 26.x is unobfuscated, so game code uses readable names. Needs **JDK 25** to build the mod |
| Mode | Singleplayer world | No separate server process; the world runs only while the game is open and saves like a normal game. **Open to LAN is not needed** (fake-player rulers live inside the game); leave it off, especially on public Wi-Fi |
| Loader | **Fabric** | Hosts our mod and the performance mods |
| Mod jars (exactly five) | **Fabric API**, **Sodium**, **FerriteCore**, **ModernFix-mVUS**, **Throne of Blocks** | Fabric API: official library our mod depends on (events, networking), no gameplay. Sodium: rendering and CPU. FerriteCore and ModernFix-mVUS: RAM. The original ModernFix has no 26.3 build, so we use the community fork ModernFix-mVUS (Fabric 26.3, Modrinth); switch back if the original adds 26.3. Never install both. Download only from Modrinth or the official GitHub |
| Launcher | TLauncher, version **Fabric 26.3**, offline nickname | Memory slider **must be typed to 2560 MB**: it defaulted to ~10.7 GB, which pushed system RAM to 15 GB. Always launch Fabric 26.3, never plain Release 26.3 (mods only load on Fabric) |
| Mod install (option A) | One shared `%AppData%\.minecraft`. Our mod jar is **only in `mods` while the project runs** | The owner plays normal Minecraft in the same folder (villagers must stay vanilla, no trust scores). `scripts/run-project` copies the jar in, starts the model runner, brain and dashboard, and **removes the jar again on exit**. On startup it also deletes any jar left by a crash and prints MOD ON or MOD OFF. The mod itself stays **inert outside the project world** as a second safety net. Sodium, FerriteCore, ModernFix-mVUS, and Fabric API stay shared. Never open the project world without the mod, or another world with it |
| One game at a time | The project world only runs while its Minecraft window is open | Closing it saves and pauses the world; reopening resumes. A second Minecraft would add 2.5–3 GB RAM and compete for CPU and the bridge, so it is not supported. For development, `gradlew runClient` starts an isolated test copy inside `mod/` |
| Game memory | `-Xmx2560M`, G1GC (the game uses the launcher's Java; JDK 25 is for building our mod) | Fits the 2.8 GB cap |
| View distance | **29** (owner's choice) | Wide views for big cities. If it stutters or runs out of memory, lower it first (to about 20, then 16) |
| Simulation distance | **12** for now | Everything inside it keeps ticking. If workers and the model compete for CPU, lower it to about 8 |
| Max FPS | 240 (owner's choice) | 60 would run cooler on integrated graphics |
| Graphics | Fast, clouds off, no shaders, mipmaps 0–1 | Integrated GPU uses system RAM |
| Resource pack | Default only | Saves shared GPU memory |
| Optional | Pre-generate the spawn region | Smooths early exploration; does not save RAM |

## 23. Repository layout

```
throne-of-blocks/
├── mod/                    # Java, Fabric mod (Gradle)
│   └── src/main/java/.../
│       ├── bridge/         # WebSocket client/server, message queue
│       ├── characters/     # fake players, NPC entities, body swap
│       ├── villagers/      # trust, followers, worker goals, record loading
│       ├── building/       # style grammar, modules, city planner, quality pass,
│       │                   # material bills, placement, off-screen work and sync
│       ├── economy/        # stockpiles, armory
│       ├── war/            # armies, battle formula, capture, jail, exile
│       ├── dynasty/        # colors, banners, territory
│       ├── events/         # random events, provocateurs, ceremonies
│       └── world/          # cleanup, tick tweaks, saved data
├── brain/                  # Python, one async process
│   ├── gateway/            # all model calls, schemas, fallbacks
│   ├── scheduler/          # brain slots, queue, policies
│   ├── characters/         # traits, emotions, relationships, plans
│   ├── memory/             # SQLite store, FTS5 retrieval, summaries, reflection
│   ├── supervisor/         # daily digest, stagnation check
│   ├── prompts/            # character prompts, primer, action menus
│   ├── api/                # FastAPI for the dashboard
│   └── db/                 # schema, migrations
├── dashboard/              # lightweight HTML + small chart library
├── shared/                 # JSON Schemas: bridge messages, ruler steps, actions
├── config/                 # tuning YAML files
├── bench/                  # model benchmark scripts; results/final/ holds the M0 results
├── scripts/                # run-project (enable mod, start everything, disable mod), fetch-models
├── models/                 # .gguf model files (local only, not on GitHub)
├── tools/llama/            # PrismML llama.cpp prebuilt (local only, not on GitHub)
├── requirements.txt        # Python packages
└── docs/                   # bridge.md (the contract), setup guide, inspiration pictures
```

**Where things live.** Only code and docs go to GitHub. `models/`, `tools/`, `.venv/`, `mod/build/`, `mod/.gradle/`, `mod/run/`, and `*.gguf` are in `.gitignore`. Minecraft itself stays in the owner's normal `%AppData%\.minecraft` and Gradle's cache stays in `~/.gradle`, both outside the repo. `mod/` started from the Fabric example mod template (its own Git history removed). A fresh clone is set up by following the setup guide and running `scripts/fetch-models`; the built mod jar can be published on GitHub Releases. The project has no license yet (all rights reserved by default); a license such as MIT or Apache-2.0 would be needed for outside contributions.

## 24. Roadmap

```mermaid
flowchart LR
    M0[M0 Benchmark] --> M1[M1 Scaffold + bridge]
    M1 --> M2[M2 One ruler,<br/>one village, trust]
    M2 --> M3[M3 Workers,<br/>stockpiles, building]
    M3 --> M4[M4 Several rulers,<br/>diplomacy, battles]
    M4 --> M5[M5 Succession, revolts,<br/>capture, claimants]
    M5 --> M6[M6 Supervisor, events,<br/>dashboard]
```

| # | Milestone | Done when |
|---|---|---|
| M0 | Benchmark (**done**) | Both models timed on the target machine with realistic prompts; RAM, model swap time and schema validity measured; hostile-scenario ("tea-talk") test passed. Results in `bench/results/final/` |
| M1 | Scaffold + bridge | Mod loads alongside Sodium, FerriteCore, ModernFix-mVUS; brain connects over WebSocket (contract in `docs/bridge.md`); the gateway runs constrained calls and swaps between the two models; the speed governor skeleton exists; a hardcoded order moves a fake player |
| M2 | First ruler | One ruler with a mind explores, finds a village, changes trust through actions, and gains followers |
| M3 | Workers and building | Followers take loadouts, mine at 1 block / 2 s with survival skills, and haulers fill the stockpile; furnaces and population growth; the design generator builds a styled structure by add-ons; off-screen work with per-block re-check and sync; earned gear |
| M4 | Rival rulers | Several rulers, colors and banners, territory, diplomacy, grudges, trade deals and raidable caravans, a battle resolved by tactics |
| M5 | Thrones | Succession, power vacuums, revolts, capture, jail, exile, slavery and slave revolts, claimants, body swaps, council minds |
| M6 | Supervisor and dashboard | Daily check, random events, provocateurs, all five dashboard tabs |

Each milestone is demoable on its own. M2 is already a showable demo.

## 25. To verify on the target machine

- Model speed with Minecraft open (M0 measured the models with the game closed; a 4B run with the game open showed about 2 GB of free RAM and CPU at its base clock). Re-measure with the governor on.
- Heat and fan noise on the laptop during long runs; whether cool mode is needed.
- Whether the 1.7B's weak action choices matter in real play, and whether routing high-stakes decisions to the 4B fixes them.
- Hostile-scenario behavior of both models (M0: both pass, 3 of 3 each).
- Fake-player rulers working in a singleplayer + LAN world.
- Fabric API, Sodium, FerriteCore, ModernFix-mVUS, and our mod running together on 26.3.
- Background sync staying lag-free at the configured batch size.
- VS Code's Java language helper adds about 0.5–1 GB while mod files are open; run the world with only Python files open when RAM is tight.
- The game launcher starting with the network off after the first download.
- Real shared GPU memory use with the chosen settings.

## 26. Rejected options

| Option | Why rejected |
|---|---|
| Separate Paper server | An extra Java process; the integrated singleplayer server with Open to LAN saves RAM |
| Mineflayer bots | An extra Node process and network connections; fake players inside our mod give real player abilities with less RAM |
| Free cloud hosting (Render, Vercel, Hugging Face Spaces) | Render's free tier sleeps and wipes local SQLite; Vercel cannot run long-lived processes; Hugging Face only offers free static Spaces |
| Bonsai 27B and 8B | Too slow or too heavy for the laptop alongside everything else |
| Inkling 2 Mini | All 26.4B parameters must stay in RAM; needs a 32 GB machine |
| Models under 1.7B | Too weak to play a ruler coherently |
| Two models loaded at once, or draft-with-small and correct-with-large | About 2.15 GB of runner RAM and two calls per decision; breaks the budget. One model at a time with a 2 s swap is used instead |
| Bonsai 4B as the default for everything | 33 s per decision is about 138% of a Minecraft day, and 1.4 GB breaks the 1.3 GB cap unless `--no-repack` is used |
| Entity caps on villagers or soldiers | Would break the simulation; nearby-only loading is used instead |
| Turning on the model's own thinking mode for rulers | Far too slow on the target machine; a short `thought` field in the JSON answer is used instead |
| Raising the global tick rate | Doubles CPU load and halves rulers' thinking time per Minecraft day; more workers are used instead |
| Speed multipliers (10–15x construction) | Looked fake and let paper work drift from the world; one honest speed with hundreds of workers is enough |
| Downloaded schematics as building templates | Licensing varies, and dynasties should have their own styles; all buildings are generated |
| Fixed style presets | Every dynasty would look alike; a per-dynasty style grammar is used instead |
| Off-screen progress without world changes | Stockpile and world would disagree; all off-screen work is bound to real regions and synced |
| Low view distance | Owner wants big views (render 29); simulation distance is the knob to lower if CPU is tight |

## 27. Notes for future development sessions

- **The [hard budgets](#13-hard-resource-budgets) are the first constraint on every design decision.** Do not add a library, process, model, or feature that breaks them.
- **The owner's baseline is not negotiable.** Chrome, WhatsApp, VS Code, and the Minecraft client stay open. Never propose closing them as a fix.
- **Budget is ₹0 and the system runs locally.** Cloud services may only be optional, behind a config switch.
- **One model is loaded at a time**, constrained decoding is always on, and the speed governor decides whether a model call may start. Do not run both models together.
- **Mod jars are kept to exactly five** (Fabric API, Sodium, FerriteCore, ModernFix-mVUS, Throne of Blocks). New game-side features go into the Throne of Blocks mod, not new third-party mods.
- **The stockpile and the world must always agree.** Off-screen work only uses real blocks from real regions and is synced to the world.
- **Buildings must meet the quality bar.** No boxes; every design passes the quality pass. The owner's inspiration builds set the standard.
- **One uniform worker speed** (1 block / 2 s), on and off screen; tick rate stays at 20.
- **No upper size limits, ever.** Only floors per building type; stage counts are typical hints, never enforced. Never add a cap, a size check, or a slowdown for being too big.
- **Survival basics live in code** for every character; the model never has to remember to place a torch.
- **Stockpile and world always agree:** real drops, per-block re-check, provisional off-screen credit, nothing mined is wasted.
- **The economy is emergent:** no coded prices; the value table is for the power score only.
- **The owner's normal Minecraft stays untouched.** The mod jar exists in `mods` only while the project runs (see the Mod install row in section 22); never write code that leaves it installed or acts outside the project world.
- **If the brain or model crashes,** the game keeps running on code policies and resyncs on reconnect.
- **The owner only watches** (spectator + dashboard); there is no player dynasty.
- **The bridge listens on localhost only.**
- **The LLM drafts; code executes.** Anything that must happen within a second (combat, fleeing, eating, pathing) is code.
- **Identity lives in the brain; bodies are swappable.** Never store memories or personality only in an entity.
- **Characters never vanish.** Losing thinking time changes how often a character decides, never whether they exist.
- **Rulers only know what they saw, heard, or read.** Never give characters the true event log or the power scores.
- **Everything the supervisor does is tagged.**
- **No hardcoded outcomes.** Prompts never say "declare war" or "form an alliance"; conflict comes from traits, emotions, scarcity, and ambition.
- **Content line:** the AI minds are unrestricted in plans and actions (any extreme the mechanics allow); only sexual violence is excluded. The gateway still retries a refusal once with a firmer in-character prompt.
- **This project has no license.** It is a portfolio project.
