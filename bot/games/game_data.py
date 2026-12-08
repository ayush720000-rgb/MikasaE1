"""Curated, local-only content for Mikasa games (no AI calls).

Plain data only: safe to import anywhere. Words are lowercase ASCII letters.
"""

# ── Word Scramble: category -> (emoji, hint phrases, words) ──────────────────
SCRAMBLE_CATEGORIES = {
    "animals": (
        "🐾",
        ["It is an animal.", "A member of the animal kingdom", "Often seen in a zoo or the wild"],
        "tiger zebra monkey rabbit donkey camel turtle parrot dolphin giraffe panda eagle falcon spider beetle lizard salmon pigeon sparrow buffalo leopard gorilla penguin octopus peacock squirrel hedgehog crocodile kangaroo alligator chameleon rhinoceros jaguar badger otter walrus lobster oyster",
    ),
    "food": (
        "🍽️",
        ["Something you can eat.", "Something that satisfies hunger", "Found in a kitchen or on a plate"],
        "pizza burger noodle butter cheese bread mango banana orange cherry peach grapes lemon potato tomato carrot onion spinach cabbage pepper garlic ginger biscuit chocolate pancake sandwich pudding omelette coconut pineapple strawberry watermelon popcorn cookie waffle yogurt almond walnut cashew pickle",
    ),
    "body": (
        "🫀",
        ["A part of the body.", "Part of the human body", "A doctor may examine it"],
        "elbow finger thumb ankle shoulder stomach forehead eyebrow knuckle throat tongue muscle skeleton eyelash wrist heel palm chest spine",
    ),
    "clothing": (
        "👕",
        ["Something you wear", "Often kept in a wardrobe", "Worn on the body"],
        "jacket sweater scarf gloves socks shirt trousers sandals sneakers hoodie pajamas necklace bracelet umbrella uniform blazer slippers helmet",
    ),
    "home": (
        "🏠",
        ["Something found at home", "Used around the house every day", "An item for a room or kitchen"],
        "pillow blanket curtain mirror ladder bucket candle kettle spoon fork plate blender carpet cushion drawer window doorbell cupboard bedroom bathroom kitchen towel basket broom lantern balcony",
    ),
    "nature": (
        "🌿",
        ["A part of nature", "Found in the natural world", "Something you may see outdoors"],
        "river forest island desert valley meadow volcano glacier waterfall mountain rainbow thunder sunrise sunset breeze canyon lagoon prairie jungle ocean pebble blossom",
    ),
    "sports": (
        "⚽",
        ["Related to sports", "Used in a match or game", "A sport or sports-related term"],
        "cricket soccer tennis hockey boxing cycling rowing archery surfing karate wrestling swimming football baseball badminton gymnastics marathon stadium referee trophy goalkeeper",
    ),
    "vehicles": (
        "🚗",
        ["A means of transport", "Used for travelling", "Travels on roads, through the air or on water"],
        "bicycle scooter tractor rocket subway trolley ferry canoe truck helicopter airplane ambulance submarine motorcycle bulldozer sailboat",
    ),
    "jobs": (
        "💼",
        ["A person who does a job", "A profession", "A job or occupation"],
        "doctor teacher farmer pilot nurse driver tailor baker barber painter plumber sailor soldier lawyer dentist engineer cashier firefighter scientist architect electrician journalist gardener mechanic",
    ),
    "school": (
        "📚",
        ["Related to school", "Something used for studying", "Found in a classroom or library"],
        "pencil eraser ruler notebook lesson homework library student science history algebra grammar chapter diploma textbook classroom blackboard",
    ),
    "feelings": (
        "😊",
        ["An emotion or feeling", "Describes how someone feels", "The name of an emotion"],
        "happy angry proud lonely nervous joyful jealous curious excited anxious grateful confused cheerful peaceful sleepy brave gentle",
    ),
    "music-art": (
        "🎵",
        ["Related to music or art", "Used by an artist", "Related to sound, colour or art"],
        "guitar piano violin drums flute trumpet melody rhythm chorus painting sculpture canvas portrait orchestra harmony ballet sketch",
    ),
    "space": (
        "🚀",
        ["Related to outer space", "Found beyond Earth’s atmosphere", "A term used in astronomy"],
        "planet galaxy comet meteor orbit saturn jupiter asteroid eclipse telescope universe satellite astronaut nebula",
    ),
    "tech": (
        "💻",
        ["Related to technology", "Related to a computer or phone", "Part of the digital world"],
        "laptop keyboard monitor router battery charger server browser website software internet password pixel cursor camera speaker",
    ),
    "weather": (
        "⛅",
        ["Related to weather~", "Describes the conditions in the sky", "Mentioned in a weather report"],
        "cloud storm drizzle breeze monsoon blizzard tornado hurricane humid sunny foggy shower frost lightning",
    ),
    "travel": (
        "🧳",
        ["Related to travel~", "Useful on a trip", "A travel item"],
        "passport ticket luggage airport station tourist journey compass harbor hotel museum backpack souvenir",
    ),
    "tools": (
        "🔧",
        ["A useful tool~", "Found in a toolbox", "A craftsperson uses it"],
        "hammer wrench screwdriver pliers drill shovel chisel magnet ladder nails scissors needle",
    ),
    "colors-shapes": (
        "🎨",
        ["A colour or shape~", "It has a distinctive appearance", "A term used in geometry or painting"],
        "purple orange yellow silver golden crimson circle square triangle diamond hexagon pentagon oval scarlet violet",
    ),
    "celebration": (
        "🎉",
        ["A word related to a party~", "Seen during a happy occasion", "Related to a festival or celebration"],
        "diwali holiday festival costume parade carnival balloon fireworks celebration birthday dessert guests",
    ),
    "places": (
        "🏙️",
        ["A place~", "Found in a city or village", "People go there"],
        "market temple garden bakery pharmacy village theater cinema school hospital library factory airport",
    ),
    "household-science": (
        "🔬",
        ["Related to science~", "Heard in a lab or classroom", "A basic scientific term"],
        "energy gravity oxygen carbon atom magnet crystal friction vapor solid liquid pressure voltage",
    ),
}

# ── WordSeek: common five-letter answers (filtered against the dictionary at runtime) ──
WORDSEEK_ANSWERS = """
about above actor adult after again agree alarm album alert alive allow alone along angry apple arena argue arise armor aroma array arrow aside asset avoid awake award aware
badge bagel baker basic beach beard beast begin being below bench berry bible birth black blade blame blank blast blaze bleak blend bless blind block blood bloom board boast boost booth bound brain brand brave bread break brick bride brief bring broad brown brush build bunch burst buyer
cabin cable candy carry catch cause chain chair chalk charm chart chase cheap check cheek cheer chess chest chief child chill choir chose civic claim class clean clear clerk click cliff climb clock close cloth cloud coach coast cobra color comet comic coral couch could count court cover crack craft crane crash crawl crazy cream creek crest crime crisp cross crowd crown crush curve cycle
daily dairy dance dealt death debut delay delta dense depth diary dirty dizzy donor doubt dough draft drain drama drank dream dress dried drift drill drink drive drown dryer eager eagle early earth easel eight elbow elder elect elite empty enemy enjoy enter equal error essay event every exact exist extra
fable faith false fancy fault feast fence fever fiber field fifty fight final first flame flash fleet flesh float flock flood floor flour fluid focus force forge forth forty forum found frame fresh front frost fruit funny
giant given glass globe glory glove grace grade grain grand grant grape graph grasp grass grave great green greet grill grind groom group grown guard guess guest guide guilt habit happy harsh heart heavy hedge hello hence honey honor horse hotel house human humor hurry
ideal image index inner input irony issue ivory jelly jewel joint judge juice jumbo karma kayak knife knock known label labor large laser later laugh layer learn lease least leave legal lemon level light limit linen liver lobby local logic loose lover lower loyal lucky lunar lunch magic major maker maple march marry match mayor meant medal media mercy merge merit metal meter might minor minus mixed model money month moral motor mount mouse mouth movie music
naive nasty naval nerve never newly night noble noise north novel nurse ocean offer often olive onion opera orbit order organ other ought outer owner oxide ozone paint panel paper party pasta patch pause peace peach pearl pedal penny phase phone photo piano piece pilot pitch pizza place plain plane plant plate plaza point polar porch pound power press price pride prime print prior prize proof proud prove pulse punch pupil puppy purse queen query quest quick quiet quilt quite quota quote
radar radio raise rally ranch range rapid ratio reach react ready realm rebel refer reign relax reply rider ridge rifle right rigid risky rival river roast robin robot rocky rough round route royal rugby ruler rural sadly saint salad sauce scale scare scarf scene scent scope score scout screw sense serve seven shade shake shall shape share shark sharp sheep sheet shelf shell shift shine shirt shock shoot shore short shout shown sight silly since sixty skill skirt skull slate sleep slice slide slope small smart smell smile smoke snack snake solar solid solve sound south space spare spark speak speed spell spend spice spike spine spoon sport spray squad stack staff stage stair stake stamp stand stare start state steak steam steel steep steer stick still stock stone stood store storm story stove straw strip study stuff style sugar suite sunny super sweet swept swift swing sword table taste teach teeth tempo thank theme there thick thing think third those three throw thumb tiger tight timer title toast today token tooth topic total touch tough towel tower toxic trace track trade trail train trait trash treat trend trial tribe trick troop truck truly trunk trust truth tulip twice twist uncle under union unite unity until upper upset urban usage usual valid value vapor vault venue verse video virus visit vital vivid vocal voice voter wagon waist waste watch water weary weave wedge weigh weird whale wheat wheel where which while white whole whose widen widow width witch woman world worry worth would wound wrist write wrong yacht yield young youth zebra
"""

# ── Word Describer: familiar guessable words/concepts, by theme ───────────────
DESCRIBER_THEMES = {
    "objects": "umbrella mirror candle suitcase backpack scissors wallet bicycle toothbrush pillow headphones lantern calendar flashlight remote-control keyboard sunglasses stapler envelope balloon ladder kettle blanket compass thermos telescope hammock",
    "food": "pizza sandwich noodles pancake popcorn ice-cream chocolate samosa biryani sushi burger omelette cupcake lemonade watermelon mango pineapple cheesecake donut popsicle spaghetti",
    "animals": "elephant penguin kangaroo giraffe dolphin butterfly octopus peacock tortoise hedgehog flamingo squirrel crocodile gorilla panda hummingbird jellyfish chameleon camel owl",
    "places": "airport library hospital lighthouse museum stadium aquarium bakery playground waterfall volcano desert island castle pyramid cinema farm harbor skyscraper temple",
    "jobs": "astronaut firefighter detective magician chef pilot farmer photographer plumber teacher barber librarian lifeguard electrician dentist carpenter tailor referee",
    "activities": "swimming dancing camping fishing painting cooking skateboarding gardening karaoke shopping sleepwalking babysitting jogging yoga cycling bowling surfing hiking",
    "ideas": "birthday friendship rainbow traffic vacation homework weekend holiday secret treasure shadow echo dream gravity silence memory adventure surprise festival",
    "fun-things": "robot dragon pirate superhero mermaid ghost wizard alien zombie ninja unicorn vampire detective cowboy knight princess genie",
    "tech": "smartphone selfie charger wifi emoji password laptop drone camera satellite microphone headphones robot video-game keyboard hashtag screenshot",
    "nature-science": "thunderstorm earthquake rainbow sunrise moonlight volcano glacier tornado snowman magnet rocket planet comet eclipse waterfall fossil",
}

# Used to avoid describer words too similar to each other in one session.
DESCRIBER_MIN_LEN = 3
